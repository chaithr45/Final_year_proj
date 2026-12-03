"""Gate-level netlist model and a 64-lane fault simulator for SKY130 HD netlists (decision P30).

The netlist is read through Yosys (`write_json`, cells as liberty blackboxes) and flattened; every standard cell is
modelled by the boolean function in the liberty file (`function` of its output pins; `dfxtp` as a D flip-flop).
The simulator is C code compiled at run time and called through ctypes. Every net holds a 64-bit word: in the
sequential mode each bit (lane) is one machine, lane 0 fault-free and lanes 1..63 each with one injected stuck-at
fault; in the pattern mode each bit is one input pattern of the same fault-free machine.

Fault sites are cell pins (clock pins excluded):
  kind 0  input pin of a combinational cell (a branch of its net)
  kind 1  output pin of a combinational cell (the stem: every reader sees it)
  kind 2  D pin of a flip-flop
  kind 3  Q pin of a flip-flop (stem)
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
SKY = REPO / "hw" / "asic" / "sky130"
LIB = SKY / "pdk" / "sky130_fd_sc_hd__tt_025C_1v80.lib"
FLOPS = {"sky130_fd_sc_hd__dfxtp_1": ("D", "Q")}
CLOCK_PINS = {"CLK"}


# ---------------------------------------------------------------------------------------------------- liberty
def _tokens(expr: str):
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[01]|[()!&*|+^']", expr)


def _parse(expr: str):
    """Liberty boolean expression -> nested tuples ('var', n) | ('const', b) | ('not', e) | ('and'|'or'|'xor', a, b)."""
    toks = _tokens(expr)
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def take():
        t = toks[pos[0]]
        pos[0] += 1
        return t

    def primary():
        t = take()
        if t == "(":
            e = orx()
            assert take() == ")"
        elif t == "!":
            e = ("not", primary())
        elif t in ("0", "1"):
            e = ("const", int(t))
        else:
            e = ("var", t)
        while peek() == "'":
            take()
            e = ("not", e)
        return e

    def andx():
        e = primary()
        while True:
            t = peek()
            if t in ("&", "*"):
                take()
                e = ("and", e, primary())
            elif t is not None and t not in (")", "|", "+", "^"):
                e = ("and", e, primary())          # juxtaposition
            else:
                return e

    def xorx():
        e = andx()
        while peek() == "^":
            take()
            e = ("xor", e, andx())
        return e

    def orx():
        e = xorx()
        while peek() in ("|", "+"):
            take()
            e = ("or", e, xorx())
        return e

    e = orx()
    assert pos[0] == len(toks), expr
    return e


def _eval(e, env):
    k = e[0]
    if k == "var":
        return env[e[1]]
    if k == "const":
        return e[1]
    if k == "not":
        return 1 - _eval(e[1], env)
    a, b = _eval(e[1], env), _eval(e[2], env)
    return a & b if k == "and" else (a | b if k == "or" else a ^ b)


def _block(s: str, i: int) -> str:
    """Text of the brace block starting at the first '{' after index i."""
    j = s.index("{", i)
    depth = 0
    for k in range(j, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                return s[j:k + 1]
    raise ValueError("unbalanced liberty block")


def liberty_cells(names, lib: Path = LIB) -> dict:
    """{cell: {"inputs": [...], "outputs": {pin: truth table int}}} for combinational cells; flops from FLOPS."""
    s = lib.read_text()
    out = {}
    for name in sorted(names):
        if name in FLOPS:
            continue
        i = s.index(f'cell ("{name}")')
        blk = _block(s, i)
        pins = []
        for m in re.finditer(r'\n\s*pin \("(\w+)"\)', blk):
            pb = _block(blk, m.end())
            d = re.search(r'\bdirection : "(\w+)"', pb).group(1)
            f = re.search(r'(?<![\w])function : "([^"]*)"', pb)
            pins.append((m.group(1), d, f.group(1) if f else None))
        ins = [p for p, d, _ in pins if d == "input" and p not in ("VGND", "VNB", "VPB", "VPWR")]
        outs = {}
        for p, d, f in pins:
            if d != "output" or f is None:
                continue
            e = _parse(f)
            tt = 0
            for a in range(1 << len(ins)):
                env = {n: (a >> k) & 1 for k, n in enumerate(ins)}
                tt |= _eval(e, env) << a
            outs[p] = tt
        out[name] = {"inputs": ins, "outputs": outs}
    return out


# ---------------------------------------------------------------------------------------------------- netlist
def yosys_json(verilog: Path, top: str, out: Path) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    rel = lambda p: Path(p).resolve().relative_to(REPO)          # yowasp-yosys sees only the working directory
    subprocess.run(["yowasp-yosys", "-q", "-p", f"read_liberty -lib {rel(LIB)}; read_verilog {rel(verilog)}; "
                    f"hierarchy -top {top}; write_json {rel(out)}"], check=True, cwd=REPO)
    return json.loads(out.read_text())


class Netlist:
    """Flat netlist. Net 0 = constant 0, net 1 = constant 1. Gates are single-output (one per output pin)."""

    def __init__(self, J: dict, top: str, mark: str, replace: dict | None = None):
        mods = dict(J["modules"])
        if replace:
            mods.update(replace)
        self.n = 2
        self.cells = []        # dicts: inst, type, pins {pin: net}, marked
        self.ports = {}
        parent = {}            # union-find over global nets: submodule ports tied to constants or to each other

        def find(x):
            while parent.get(x, x) != x:
                parent[x] = parent.get(parent[x], parent[x])
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                if rb in (0, 1):
                    ra, rb = rb, ra
                assert not (ra in (0, 1) and rb in (0, 1)), "port tied to both constants"
                parent[rb] = ra

        def blackbox(t):
            return t not in mods or mods[t].get("attributes", {}).get("blackbox") not in (None, 0, "0", "00000000000000000000000000000000")

        def walk(mname, prefix, portmap, marked):
            m = mods[mname]
            local = {}

            def gid(b):
                if b in ("0", "x", "z"):
                    return 0
                if b == "1":
                    return 1
                if b not in local:
                    local[b] = self.n
                    self.n += 1
                return local[b]

            for pname, p in m["ports"].items():
                for k, b in enumerate(p["bits"]):
                    if portmap is not None:
                        outer = portmap[pname][k]
                        if not isinstance(b, int):
                            union(outer, 1 if b == "1" else 0)
                        elif b in local:
                            union(local[b], outer)
                        else:
                            local[b] = outer
                    else:
                        gid(b)
                if portmap is None:
                    self.ports[pname] = (p["direction"], [gid(b) for b in p["bits"]])
            for cname, c in m["cells"].items():
                t = c["type"]
                if not blackbox(t):
                    pm = {pn: [gid(b) for b in bits] for pn, bits in c["connections"].items()}
                    walk(t, prefix + cname + ".", pm, marked or t == mark)
                else:
                    pins = {pn: gid(bits[0]) for pn, bits in c["connections"].items() if len(bits) == 1}
                    self.cells.append({"inst": prefix + cname, "type": t, "pins": pins,
                                       "dirs": c["port_directions"], "marked": marked})

        walk(top, "", None, False)
        for c in self.cells:
            c["pins"] = {p: find(n) for p, n in c["pins"].items()}
        self.ports = {k: (d, [find(n) for n in bits]) for k, (d, bits) in self.ports.items()}
        self.lib = liberty_cells({c["type"] for c in self.cells})
        self._build()

    def _build(self):
        gates, flops = [], []
        driver = {0: ("const",), 1: ("const",)}
        for d, bits in self.ports.values():
            if d == "input":
                for b in bits:
                    driver[b] = ("pi",)
        for ci, c in enumerate(self.cells):
            if c["type"] in FLOPS:
                dp, qp = FLOPS[c["type"]]
                flops.append({"cell": ci, "d": c["pins"][dp], "q": c["pins"][qp]})
                assert c["pins"][qp] not in driver, c
                driver[c["pins"][qp]] = ("flop", len(flops) - 1)
                continue
            L = self.lib[c["type"]]
            ins = [c["pins"][p] for p in L["inputs"]]
            for op, tt in L["outputs"].items():
                if op not in c["pins"]:
                    continue
                o = c["pins"][op]
                assert o not in driver, (c, o)
                gates.append({"cell": ci, "type": c["type"], "outpin": op, "tt": tt, "ins": ins,
                              "inpins": list(L["inputs"]), "out": o})
                driver[o] = ("gate", len(gates) - 1)
        self.driver = driver
        # topological order of the combinational gates
        by_out = {g["out"]: k for k, g in enumerate(gates)}
        state = [0] * len(gates)
        order = []
        for k0 in range(len(gates)):
            if state[k0]:
                continue
            stack = [(k0, 0)]
            while stack:
                k, i = stack.pop()
                if i == 0:
                    if state[k] == 2:
                        continue
                    assert state[k] != 1, "combinational loop"
                    state[k] = 1
                ins = gates[k]["ins"]
                while i < len(ins) and not (ins[i] in by_out and state[by_out[ins[i]]] != 2):
                    i += 1
                if i < len(ins):
                    stack.append((k, i + 1))
                    stack.append((by_out[ins[i]], 0))
                else:
                    state[k] = 2
                    order.append(k)
        self.gates = [gates[k] for k in order]
        self.flops = flops
        self.types = sorted({g["type"] + ":" + g["outpin"] for g in self.gates})

    def port(self, name):
        return self.ports[name][1]


# ---------------------------------------------------------------------------------------------------- C engine
C_TEMPLATE = r"""
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t u64;
#define ALL (~(u64)0)
static int NN, NG, NF, NP;
static const int *GT, *GNIN, *GOFF, *GOUT, *PNET, *FD, *FQ;
static u64 *V, *S, *PA, *PO, *OA, *OO, *QA, *QO;
static uint8_t *GF, *FF;

static inline u64 cell(int t, const u64 *a) {
    switch (t) {
@CASES@
    }
    return 0;
}

void setup(int nn, int ng, const int *gt, const int *gnin, const int *goff, const int *gout, int np, const int *pnet,
           int nf, const int *fd, const int *fq) {
    NN = nn; NG = ng; GT = gt; GNIN = gnin; GOFF = goff; GOUT = gout; NP = np; PNET = pnet; NF = nf; FD = fd; FQ = fq;
    free(V); free(S); free(PA); free(PO); free(OA); free(OO); free(QA); free(QO); free(GF); free(FF);
    V = calloc(nn, 8); S = calloc(nf ? nf : 1, 8);
    PA = malloc(np * 8); PO = calloc(np, 8); OA = malloc(nn * 8); OO = calloc(nn, 8);
    QA = malloc((nf ? nf : 1) * 8); QO = calloc(nf ? nf : 1, 8);
    GF = calloc(ng ? ng : 1, 1); FF = calloc(nf ? nf : 1, 1);
    for (int i = 0; i < np; i++) PA[i] = ALL;
    for (int i = 0; i < nn; i++) OA[i] = ALL;
    for (int i = 0; i < nf; i++) QA[i] = ALL;
    V[1] = ALL;
}

void clear_faults(void) {
    for (int i = 0; i < NP; i++) { PA[i] = ALL; PO[i] = 0; }
    for (int i = 0; i < NN; i++) { OA[i] = ALL; OO[i] = 0; }
    for (int i = 0; i < NF; i++) { QA[i] = ALL; QO[i] = 0; FF[i] = 0; }
    memset(GF, 0, NG ? NG : 1);
}

/* kind 0: gate input pin (pin index, gate index g); 1: gate output (gate g); 2: flop D pin (pin index, flop f);
   3: flop Q (flop f) */
void add_fault(int kind, int pin, int g, int f, int lane, int val) {
    u64 b = (u64)1 << lane;
    if (kind == 0 || kind == 2) { if (val) PO[pin] |= b; else PA[pin] &= ~b; if (kind == 0) GF[g] = 1; else FF[f] = 1; }
    if (kind == 1) { int o = GOUT[g]; if (val) OO[o] |= b; else OA[o] &= ~b; GF[g] = 1; }
    if (kind == 3) { if (val) QO[f] |= b; else QA[f] &= ~b; FF[f] = 1; }
}

static inline void eval_gates(void) {
    u64 a[8];
    for (int g = 0; g < NG; g++) {
        int o = GOFF[g], n = GNIN[g];
        if (GF[g]) {
            for (int k = 0; k < n; k++) a[k] = (V[PNET[o + k]] & PA[o + k]) | PO[o + k];
            V[GOUT[g]] = (cell(GT[g], a) & OA[GOUT[g]]) | OO[GOUT[g]];
        } else {
            for (int k = 0; k < n; k++) a[k] = V[PNET[o + k]];
            V[GOUT[g]] = cell(GT[g], a);
        }
    }
}

static inline void load_q(void) {
    for (int f = 0; f < NF; f++) V[FQ[f]] = FF[f] ? ((S[f] & QA[f]) | QO[f]) : S[f];
}

static inline void clock_edge(void) {
    for (int f = 0; f < NF; f++) {
        int p = FD[f];
        S[f] = FF[f] ? ((V[PNET[p]] & PA[p]) | PO[p]) : V[PNET[p]];
    }
}

void reset_state(void) { memset(V, 0, NN * 8); V[1] = ALL; memset(S, 0, (NF ? NF : 1) * 8); }
void set_state_words(const u64 *s) { memcpy(S, s, NF * 8); }
void get_state_words(u64 *s) { memcpy(s, S, NF * 8); }

/* Sequential run of ncyc cycles. stim: ncyc x npi bytes (0/1, broadcast to all lanes; or raw words if words != 0:
   ncyc x npi u64). Observation groups: obs_net[k] belongs to group obs_grp[k]; a lane mismatches group k when its
   value differs from lane 0 in a cycle where lane 0 of gate_net is 1 (gate_net < 0: every cycle).
   acc[grp] |= mismatching lanes. If stop_net >= 0 the run stops after the first cycle in which lane 0 of stop_net is
   1; the values of the observation nets in that cycle go to last[k]. Returns the number of cycles run. */
long seq_run(long ncyc, int npi, const int *pi, const uint8_t *stim, const u64 *wstim, int nobs, const int *obs,
             const int *grp, int gate_net, u64 *acc, int stop_net, u64 *last, u64 *rec, const uint8_t *always) {
    for (long c = 0; c < ncyc; c++) {
        if (wstim) { const u64 *r = wstim + c * npi; for (int i = 0; i < npi; i++) V[pi[i]] = r[i]; }
        else { const uint8_t *r = stim + c * npi; for (int i = 0; i < npi; i++) V[pi[i]] = r[i] ? ALL : 0; }
        load_q();
        eval_gates();
        if (rec) for (int k = 0; k < nobs; k++) rec[c * nobs + k] = V[obs[k]];
        int gon = gate_net < 0 || (V[gate_net] & 1);
        for (int k = 0; k < nobs; k++) {
            if (!gon && !(always && always[k])) continue;
            u64 v = V[obs[k]]; u64 ref = (v & 1) ? ALL : 0; acc[grp[k]] |= v ^ ref;
        }
        if (stop_net >= 0 && (V[stop_net] & 1)) {
            for (int k = 0; k < nobs; k++) last[k] = V[obs[k]];
            return c + 1;
        }
        clock_edge();
    }
    return ncyc;
}

/* ---- pattern-parallel single-fault propagation: each bit is one input pattern of one machine ---- */
static u64 *GV = 0; static long GVN = 0; static int GW = 0;
#define GVAL(net, w) GV[(long)(net) * GW + (w)]
/* Fault-free values for W words. seq: gate positions (>= 0) in order, or -(f+1): copy flop f's D net to its Q net. */
void pp_good(int W, int npi, const int *pi, const u64 *piw, int nseq, const int *seq) {
    long need = (long)NN * W;
    if (need > GVN) { free(GV); GV = malloc(need * 8); GVN = need; }
    GW = W;
    for (int w = 0; w < W; w++) { GVAL(0, w) = 0; GVAL(1, w) = ALL; }
    for (int i = 0; i < npi; i++) memcpy(GV + (long)pi[i] * W, piw + (long)i * W, W * 8);
    u64 a[8];
    for (int q = 0; q < nseq; q++) {
        int g = seq[q];
        if (g >= 0) {
            int o = GOFF[g], n = GNIN[g], out = GOUT[g];
            for (int w = 0; w < W; w++) {
                for (int k = 0; k < n; k++) a[k] = GVAL(PNET[o + k], w);
                GVAL(out, w) = cell(GT[g], a);
            }
        } else {
            int f = -g - 1;
            memcpy(GV + (long)FQ[f] * W, GV + (long)PNET[FD[f]] * W, W * 8);
        }
    }
}
void pp_get(int net, u64 *dst) { memcpy(dst, GV + (long)net * GW, GW * 8); }

static inline u64 ref_val(int r, const u64 *L, int w) {
    if (r >= 0) return L[r];
    if (r == -1) return 0;
    if (r == -2) return ALL;
    return GVAL(-r - 3, w);
}
/* Faulty cones. prog ops: t, out, nin, refs...; t >= 0 cell type, -1 buffer, -2 const 0, -3 const 1.
   refs: >= 0 local value, -1 const 0, -2 const 1, <= -3 good value of net (-ref - 3).
   ends (per fault): pairs (j, ref): flop j of the LUT-output register gets value ref; good value is net h0net[j].
   coef[j]: score weight of register bit j (+1/-1, sign of the class, negated if the register holds the inverse).
   score: good score per window (n), dgood/agood: good decision and alarm bits (W words).
   cnt[f*3 + 0..2] += windows with a changed score, decision, alarm. */
void pp_faults(int W, int n, int nf, const int *po, const int *prog, const int *eo, const int *ends,
               const int *h0net, const int *coef, const int8_t *score, const u64 *dgood, const u64 *agood,
               int thr, int alarm_n, long *cnt) {
    static u64 L[65536]; u64 a[8];
    u64 *chg = calloc(W + 1, 8), *dn = calloc(W + 1, 8);
    u64 lastmask = (n % 64) ? (((u64)1 << (n % 64)) - 1) : ALL;
    for (int f = 0; f < nf; f++) {
        long sc = 0, dc = 0, ac = 0; int any = 0;
        int ne = (eo[f + 1] - eo[f]) / 2; const int *E = ends + eo[f];
        for (int w = 0; w < W; w++) {
            for (int q = po[f]; q < po[f + 1];) {
                int t = prog[q], out = prog[q + 1], nin = prog[q + 2];
                const int *r = prog + q + 3;
                u64 v;
                if (t >= 0) { for (int k = 0; k < nin; k++) a[k] = ref_val(r[k], L, w); v = cell(t, a); }
                else if (t == -1) v = ref_val(r[0], L, w);
                else v = (t == -3) ? ALL : 0;
                L[out] = v;
                q += 3 + nin;
            }
            u64 diff = 0, fv[64], gv[64];
            for (int e = 0; e < ne; e++) {
                fv[e] = ref_val(E[2 * e + 1], L, w); gv[e] = GVAL(h0net[E[2 * e]], w); diff |= fv[e] ^ gv[e];
            }
            if (w == W - 1) diff &= lastmask;
            chg[w] = 0;
            while (diff) {
                int b = __builtin_ctzll(diff); diff &= diff - 1;
                int delta = 0;
                for (int e = 0; e < ne; e++)
                    delta += coef[E[2 * e]] * ((int)((fv[e] >> b) & 1) - (int)((gv[e] >> b) & 1));
                if (delta) {
                    sc++;
                    int s = score[w * 64 + b];
                    if ((s + delta >= thr) != (s >= thr)) { dc++; chg[w] |= (u64)1 << b; any = 1; }
                }
            }
        }
        if (any) {
            for (int w = 0; w < W; w++) dn[w] = dgood[w] ^ chg[w];
            for (int w = 0; w < W; w++) {
                u64 A = ALL;
                for (int k = 0; k < alarm_n; k++) {
                    u64 sh = k ? ((dn[w] << k) | (w ? dn[w - 1] >> (64 - k) : 0)) : dn[w];
                    A &= sh;
                }
                if (w == 0) A &= ~(((u64)1 << (alarm_n - 1)) - 1);   /* the first alarm_n - 1 windows: no alarm */
                u64 m = (w == W - 1) ? lastmask : ALL;
                ac += __builtin_popcountll((A ^ agood[w]) & m);
            }
        }
        cnt[f * 3] += sc; cnt[f * 3 + 1] += dc; cnt[f * 3 + 2] += ac;
    }
    free(chg); free(dn);
}

/* Per-window detection of stage-A faults (same programs as pp_faults): out[f * W + w] has bit b set when fault f
   changes the score of window 64 w + b (the sum of coef over the LUT-output register bits it flips is not zero). */
void pp_detect(int W, int n, int nf, const int *po, const int *prog, const int *eo, const int *ends,
               const int *h0net, const int *coef, u64 *out) {
    static u64 L[65536]; u64 a[8];
    u64 lastmask = (n % 64) ? (((u64)1 << (n % 64)) - 1) : ALL;
    for (int f = 0; f < nf; f++) {
        int ne = (eo[f + 1] - eo[f]) / 2; const int *E = ends + eo[f];
        for (int w = 0; w < W; w++) {
            for (int q = po[f]; q < po[f + 1];) {
                int t = prog[q], o = prog[q + 1], nin = prog[q + 2];
                const int *r = prog + q + 3;
                u64 v;
                if (t >= 0) { for (int k = 0; k < nin; k++) a[k] = ref_val(r[k], L, w); v = cell(t, a); }
                else if (t == -1) v = ref_val(r[0], L, w);
                else v = (t == -3) ? ALL : 0;
                L[o] = v;
                q += 3 + nin;
            }
            u64 diff = 0, fv[64], gv[64], m = 0;
            for (int e = 0; e < ne; e++) {
                fv[e] = ref_val(E[2 * e + 1], L, w); gv[e] = GVAL(h0net[E[2 * e]], w); diff |= fv[e] ^ gv[e];
            }
            if (w == W - 1) diff &= lastmask;
            while (diff) {
                int b = __builtin_ctzll(diff); diff &= diff - 1;
                int delta = 0;
                for (int e = 0; e < ne; e++)
                    delta += coef[E[2 * e]] * ((int)((fv[e] >> b) & 1) - (int)((gv[e] >> b) & 1));
                if (delta) m |= (u64)1 << b;
            }
            out[(long)f * W + w] = m;
        }
    }
}

/* One evaluation with explicit words on the inputs and on the flop outputs (full-scan view): pi words, q words
   (state, one word per flop), then out[k] = value of obs net k and nxt[f] = value captured by flop f. */
void comb_eval(int npi, const int *pi, const u64 *piw, const u64 *qw, int nobs, const int *obs, u64 *out, u64 *nxt) {
    for (int i = 0; i < npi; i++) V[pi[i]] = piw[i];
    memcpy(S, qw, NF * 8);
    load_q();
    eval_gates();
    for (int k = 0; k < nobs; k++) out[k] = V[obs[k]];
    for (int f = 0; f < NF; f++) { int p = FD[f]; nxt[f] = FF[f] ? ((V[PNET[p]] & PA[p]) | PO[p]) : V[PNET[p]]; }
}
"""


def _cexpr(tt: int, n: int) -> str:
    """Sum of products from a truth table (used only for cells without a parsed expression)."""
    terms = []
    for a in range(1 << n):
        if (tt >> a) & 1:
            terms.append("(" + "&".join(f"a[{k}]" if (a >> k) & 1 else f"~a[{k}]" for k in range(n)) + ")")
    return "|".join(terms) if terms else "0"


def _c_from_ast(e, names) -> str:
    k = e[0]
    if k == "var":
        return f"a[{names.index(e[1])}]"
    if k == "const":
        return "ALL" if e[1] else "0"
    if k == "not":
        return f"(~{_c_from_ast(e[1], names)})"
    op = {"and": "&", "or": "|", "xor": "^"}[k]
    return f"({_c_from_ast(e[1], names)}{op}{_c_from_ast(e[2], names)})"


class Engine:
    """Compiled simulator for one Netlist (combinational gates in topological order + D flip-flops)."""
    _count = 0

    def __init__(self, nl: Netlist, work: Path, gate_subset=None, flop_subset=None):
        self.nl = nl
        work.mkdir(parents=True, exist_ok=True)
        types = nl.types
        self.tid = {t: i for i, t in enumerate(types)}
        cases = []
        s = LIB.read_text()
        for i, t in enumerate(types):
            cname, op = t.split(":")
            ins = nl.lib[cname]["inputs"]
            blk = _block(s, s.index(f'cell ("{cname}")'))
            m = re.search(r'\n\s*pin \("' + op + r'"\)', blk)
            f = re.search(r'(?<![\w])function : "([^"]*)"', _block(blk, m.end())).group(1)
            expr = _c_from_ast(_parse(f), ins)
            cases.append(f"    case {i}: return {expr};")
        src = C_TEMPLATE.replace("@CASES@", "\n".join(cases))
        key = hashlib.sha256(src.encode()).hexdigest()[:12]
        cfile, so = work / f"gatesim_{key}.c", work / f"gatesim_{key}.so"
        if not so.exists():
            cfile.write_text(src)
            subprocess.run(["gcc", "-O2", "-march=native", "-shared", "-fPIC", "-o", str(so), str(cfile)], check=True)
        # each engine loads its own copy: the C state is global, and two engines must not share it
        Engine._count += 1
        inst = work / f"gatesim_{key}_{os.getpid()}_{Engine._count}.so"
        shutil.copyfile(so, inst)
        self.lib = ctypes.CDLL(str(inst))
        inst.unlink()
        gsel = list(range(len(nl.gates))) if gate_subset is None else list(gate_subset)
        self.gpos = {k: i for i, k in enumerate(gsel)}
        gates = [nl.gates[k] for k in gsel]
        self.gates = gates
        pnet, goff, gnin, gt, gout = [], [], [], [], []
        self.gpin0 = []
        for g in gates:
            goff.append(len(pnet))
            self.gpin0.append(len(pnet))
            gnin.append(len(g["ins"]))
            pnet.extend(g["ins"])
            gt.append(self.tid[g["type"] + ":" + g["outpin"]])
            gout.append(g["out"])
        fd, fq = [], []
        self.flop_list = list(range(len(nl.flops))) if flop_subset is None else list(flop_subset)
        self.fpos = {k: i for i, k in enumerate(self.flop_list)}
        for f in (nl.flops[i] for i in self.flop_list):
            fd.append(len(pnet))
            pnet.append(f["d"])
            fq.append(f["q"])
        self._arr = [np.ascontiguousarray(np.array(x, dtype=np.int32)) for x in (gt, gnin, goff, gout, pnet, fd, fq)]
        P = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
        gt_, gnin_, goff_, gout_, pnet_, fd_, fq_ = self._arr
        self.lib.setup(nl.n, len(gates), P(gt_), P(gnin_), P(goff_), P(gout_), len(pnet), P(pnet_),
                       len(self.flop_list), P(fd_), P(fq_))
        self.lib.seq_run.restype = ctypes.c_long
        self.nflop = len(self.flop_list)

    # fault injection ------------------------------------------------------------------------------------
    def clear(self):
        self.lib.clear_faults()

    def inject(self, site, lane: int, val: int):
        """site = ("gin", gate, k) | ("gout", gate) | ("fd", flop) | ("fq", flop), indices of the Netlist."""
        k = site[0]
        site = (k, self.fpos[site[1]]) + tuple(site[2:]) if k in ("fd", "fq") else \
            (k, self.gpos[site[1]]) + tuple(site[2:])
        if k == "gin":
            self.lib.add_fault(0, self.gpin0[site[1]] + site[2], site[1], 0, lane, val)
        elif k == "gout":
            self.lib.add_fault(1, 0, site[1], 0, lane, val)
        elif k == "fd":
            self.lib.add_fault(2, int(self._arr[5][site[1]]), 0, site[1], lane, val)
        elif k == "fq":
            self.lib.add_fault(3, 0, 0, site[1], lane, val)

    def reset(self):
        self.lib.reset_state()

    def run(self, pi, stim, obs, grp, ngrp, gate_net=-1, stop_net=-1, words=False, record=False, always=None):
        pi = np.ascontiguousarray(np.array(pi, dtype=np.int32))
        obs = np.ascontiguousarray(np.array(obs, dtype=np.int32))
        grp = np.ascontiguousarray(np.array(grp, dtype=np.int32))
        acc = np.zeros(max(ngrp, 1), dtype=np.uint64)
        last = np.zeros(max(len(obs), 1), dtype=np.uint64)
        stim = np.ascontiguousarray(stim)
        ncyc = stim.shape[0]
        Pi = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
        if words:
            sp, wp = None, stim.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64))
        else:
            sp, wp = stim.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), None
        rec = np.zeros((ncyc, len(obs)), dtype=np.uint64) if record else None
        always_ = np.ascontiguousarray(np.array(always, dtype=np.uint8)) if always is not None else None
        n = self.lib.seq_run(ctypes.c_long(ncyc), len(pi), Pi(pi), sp, wp, len(obs), Pi(obs), Pi(grp),
                             int(gate_net), acc.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)), int(stop_net),
                             last.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
                             rec.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)) if record else None,
                             always_.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)) if always is not None else None)
        return (n, acc, last, rec) if record else (n, acc, last)

    def comb(self, pi, piw, qw, obs):
        pi = np.ascontiguousarray(np.array(pi, dtype=np.int32))
        obs = np.ascontiguousarray(np.array(obs, dtype=np.int32))
        piw = np.ascontiguousarray(piw, dtype=np.uint64)
        qw = np.ascontiguousarray(qw, dtype=np.uint64)
        out = np.zeros(max(len(obs), 1), dtype=np.uint64)
        nxt = np.zeros(max(self.nflop, 1), dtype=np.uint64)
        Pi = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
        Pu = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64))
        self.lib.comb_eval(len(pi), Pi(pi), Pu(piw), Pu(qw), len(obs), Pi(obs), Pu(out), Pu(nxt))
        return out, nxt
