#!/usr/bin/env python3
"""Gate-level single stuck-at faults of the synthesised SKY130 classifier and what each self-test detects (P30).

In SKY130 the truth tables are synthesised into standard cells, so a flipped truth-table bit is not a physical fault
there. This script takes the classifier netlist as synthesised (module `lutnet_classifier_plain` of
results/asic/seizelut_asic_top_sky130.v, 2,243 cells) and:

  1. lists every single stuck-at fault on a cell pin (both values; clock pins excluded) and collapses equivalent
     faults: faults on the pins of one cell that give the same faulty cell function, and the two ends of a net with a
     single reader that is not an output of the classifier (local equivalence; no dominance collapsing);
  2. simulates each self-test cycle by cycle on the gate-level netlist of the whole design (classifier plus its
     self-test logic and ROM or generator), faults injected only into the classifier, 63 faults per run; a fault is
     detected when the design does not report `bist_done` and `bist_pass` at the cycle the fault-free design does.
     The logic-BIST designs are simulated with the reference classifier netlist (the ROM design's, so all four tests
     see the same fault list) and, as a check, with their own;
  3. proves faults untestable with a SAT solver on the full-scan view of the classifier (flip-flops cut into inputs
     and outputs): a fault no input and no state can make visible is redundant;
  4. generates full-scan test patterns (SAT-based ATPG with fault dropping and reverse-order compaction) for the
     pattern count of a conventional scan test, for comparison with the functional windows.

Outputs: results/asic/gate_faults.json. Needs yowasp-yosys, gcc, python-sat, the LBIST netlists from run_lbist.py.
Usage: python scripts/asic/gate_faults.py [--no-sat] [--no-atpg]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatesim as G  # noqa: E402

REPO = G.REPO
WORK = G.SKY / "out" / "gate_faults"
OUT = REPO / "results" / "asic" / "gate_faults.json"
CLS = "lutnet_classifier_plain"
ROM_NETLIST = REPO / "results" / "asic" / "seizelut_asic_top_sky130.v"
LBIST = {"lbist_4k": "lbist_g2_4096_topup", "lbist_16k": "lbist_g2_16384_topup", "lbist_32k": "lbist_g2_32768"}
LANES = 63


# ---------------------------------------------------------------------------------------------------- faults
def fault_list(cl: G.Netlist):
    """Uncollapsed faults of a standalone classifier netlist and their equivalence classes.
    A fault is (instance, pin, value). Returns (faults, cls_of) with cls_of[i] = index of the class representative."""
    faults, idx = [], {}

    def add(inst, pin, v):
        idx[(inst, pin, v)] = len(faults)
        faults.append((inst, pin, v))

    parent = list(range(0))

    for g in cl.gates:
        inst = cl.cells[g["cell"]]["inst"]
        for p in g["inpins"]:
            for v in (0, 1):
                add(inst, p, v)
        for v in (0, 1):
            add(inst, g["outpin"], v)
    for f in cl.flops:
        inst = cl.cells[f["cell"]]["inst"]
        for p in ("D", "Q"):
            for v in (0, 1):
                add(inst, p, v)
    parent = list(range(len(faults)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    # (1) faults of one cell with the same faulty function
    for g in cl.gates:
        inst = cl.cells[g["cell"]]["inst"]
        n, tt = len(g["ins"]), g["tt"]
        full = (1 << (1 << n)) - 1
        groups = defaultdict(list)
        for k, p in enumerate(g["inpins"]):
            for v in (0, 1):
                ft = 0
                for a in range(1 << n):
                    a2 = (a | (1 << k)) if v else (a & ~(1 << k))
                    ft |= ((tt >> a2) & 1) << a
                groups[ft].append(idx[(inst, p, v)])
        for v in (0, 1):
            groups[full if v else 0].append(idx[(inst, g["outpin"], v)])
        for members in groups.values():
            for m in members[1:]:
                union(members[0], m)
    # (2) a net with one reader that is not an output of the classifier: driver fault == reader fault
    readers = defaultdict(list)
    for g in cl.gates:
        inst = cl.cells[g["cell"]]["inst"]
        for p, net in zip(g["inpins"], g["ins"]):
            readers[net].append((inst, p))
    for f in cl.flops:
        readers[f["d"]].append((cl.cells[f["cell"]]["inst"], "D"))
    outputs = {b for d, bits in cl.ports.values() if d == "output" for b in bits}
    drivers = {}
    for g in cl.gates:
        drivers[g["out"]] = (cl.cells[g["cell"]]["inst"], g["outpin"])
    for f in cl.flops:
        drivers[f["q"]] = (cl.cells[f["cell"]]["inst"], "Q")
    for net, (inst, pin) in drivers.items():
        r = readers.get(net, [])
        if len(r) == 1 and net not in outputs:
            for v in (0, 1):
                union(idx[(inst, pin, v)], idx[r[0] + (v,)])
    cls_of = [find(i) for i in range(len(faults))]
    return faults, cls_of


def sites(nl: G.Netlist, prefix: str):
    """(instance without prefix, pin) -> engine fault site, for the classifier cells of a design netlist."""
    s = {}
    for gi, g in enumerate(nl.gates):
        inst = nl.cells[g["cell"]]["inst"]
        if not inst.startswith(prefix):
            continue
        inst = inst[len(prefix):]
        for k, p in enumerate(g["inpins"]):
            s[(inst, p)] = ("gin", gi, k)
        s[(inst, g["outpin"])] = ("gout", gi)
    for fi, f in enumerate(nl.flops):
        inst = nl.cells[f["cell"]]["inst"]
        if inst.startswith(prefix):
            s[(inst[len(prefix):], "D")] = ("fd", fi)
            s[(inst[len(prefix):], "Q")] = ("fq", fi)
    return s


def self_test(nl: G.Netlist, reps, faults, max_cycles: int, sig_port: str):
    """Detected flag per representative fault for the design's own self-test."""
    E = G.Engine(nl, WORK)
    P = nl.ports
    st = sites(nl, "u_cls.")
    pi = [P["rst"][1][0], P["bist_start"][1][0]]
    stim = np.zeros((max_cycles, 2), np.uint8)
    stim[:3, 0] = 1
    stim[3, 1] = 1
    done, ok = P["bist_done"][1][0], P["bist_pass"][1][0]
    E.reset()
    E.clear()
    n_good, _, last = E.run(pi, stim, [done, ok], [0, 0], 1, stop_net=done)
    assert (int(last[0]) & 1) and (int(last[1]) & 1), "fault-free self-test does not pass"
    det = np.zeros(len(reps), bool)
    for b0 in range(0, len(reps), LANES):
        batch = reps[b0:b0 + LANES]
        E.clear()
        for lane, r in enumerate(batch, start=1):
            inst, pin, v = faults[r]
            E.inject(st[(inst, pin)], lane, v)
        E.reset()
        _, _, last = E.run(pi, stim[:n_good], [done, ok], [0, 0], 1, stop_net=done)
        passed = int(last[0]) & int(last[1])
        for lane in range(1, len(batch) + 1):
            det[b0 + lane - 1] = not ((passed >> lane) & 1)
    return det, n_good


class ScanSAT:
    """Full-scan view of a standalone classifier netlist for SAT: inputs = primary inputs and flip-flop outputs,
    observation points = flip-flop D pins and primary outputs. One incremental solver; each fault's faulty cone is
    added under its own activation literal."""

    def __init__(self, cl: G.Netlist):
        from pysat.solvers import Cadical153
        self.cl = cl
        self.s = Cadical153()
        self.nv = cl.n                      # net n -> variable n + 1
        self.s.add_clause([-1])             # net 0 = 0
        self.s.add_clause([2])              # net 1 = 1
        self.fanout = defaultdict(list)     # net -> gate positions reading it
        for gi, g in enumerate(cl.gates):
            for net in set(g["ins"]):
                self.fanout[net].append(gi)
            self._gate(g["tt"], [n + 1 for n in g["ins"]], g["out"] + 1, None)
        self.pos = {id(g): gi for gi, g in enumerate(cl.gates)}
        self.dpins = defaultdict(list)      # net -> flops whose D pin reads it
        for fi, f in enumerate(cl.flops):
            self.dpins[f["d"]].append(fi)
        self.outputs = {b for d, bits in cl.ports.values() if d == "output" for b in bits}
        self.inputs = [b for d, bits in cl.ports.values() if d == "input" for b in bits]

    def new(self):
        self.nv += 1
        return self.nv

    def _gate(self, tt, ins, out, act):
        n = len(ins)
        for a in range(1 << n):
            cl, seen, taut = [], {}, False
            for k, v in enumerate(ins):
                lit = -v if (a >> k) & 1 else v
                if seen.get(v, lit) != lit:
                    taut = True
                    break
                seen[v] = lit
                if lit not in cl:
                    cl.append(lit)
            if taut:
                continue
            cl.append(out if (tt >> a) & 1 else -out)
            if act is not None:
                cl.append(-act)
            self.s.add_clause(cl)

    def check(self, site, v, want_model=False):
        """site: ("gin", gate, k) | ("gout", gate) | ("fd", flop) | ("fq", flop). True if testable (full scan)."""
        cl, act = self.cl, self.new()
        faulty = {}                          # net -> faulty variable
        diffs = []
        if site[0] == "fd":
            d = cl.flops[site[1]]["d"] + 1
            ok = self.s.solve(assumptions=[act, -d if v else d])
            m = self.s.get_model() if (ok and want_model) else None
            self.s.add_clause([-act])
            return ok, m
        start = []
        if site[0] == "gout":
            g = cl.gates[site[1]]
            fv = self.new()
            self.s.add_clause([fv if v else -fv, -act])
            faulty[g["out"]] = fv
            start = [g["out"]]
        elif site[0] == "gin":
            g = cl.gates[site[1]]
            k = site[2]
            n = len(g["ins"])
            tt2 = 0
            for a in range(1 << n):
                a2 = (a | (1 << k)) if v else (a & ~(1 << k))
                tt2 |= ((g["tt"] >> a2) & 1) << a
            fv = self.new()
            self._gate(tt2, [x + 1 for x in g["ins"]], fv, act)
            faulty[g["out"]] = fv
            start = [g["out"]]
        elif site[0] == "fq":
            q = cl.flops[site[1]]["q"]
            fv = self.new()
            self.s.add_clause([fv if v else -fv, -act])
            faulty[q] = fv
            start = [q]
        # propagate through the fanout cone in topological order
        order = sorted({gi for n0 in start for gi in self._cone(n0)})
        for gi in order:
            g = cl.gates[gi]
            if g["out"] in faulty:
                continue
            ins = [faulty.get(x, x + 1) for x in g["ins"]]
            fv = self.new()
            self._gate(g["tt"], ins, fv, act)
            faulty[g["out"]] = fv
        for net, fv in faulty.items():
            if self.dpins.get(net) or net in self.outputs:
                dv = self.new()
                gv = net + 1
                # dv -> (gv xor fv)
                self.s.add_clause([-dv, gv, fv, -act])
                self.s.add_clause([-dv, -gv, -fv, -act])
                diffs.append(dv)
        if not diffs:
            self.s.add_clause([-act])
            return False, None
        self.s.add_clause(diffs + [-act])
        ok = self.s.solve(assumptions=[act])
        m = self.s.get_model() if (ok and want_model) else None
        self.s.add_clause([-act])
        return ok, m

    def _cone(self, net):
        seen, stack, out = set(), [net], []
        while stack:
            n = stack.pop()
            for gi in self.fanout.get(n, []):
                if gi not in seen:
                    seen.add(gi)
                    out.append(gi)
                    stack.append(self.cl.gates[gi]["out"])
        return out


# ---------------------------------------------------------------------------------------------------- real data
THR, ALARM_N = 9, 10


class Stages:
    """Pipeline stages of the classifier netlist. Stage A: the input register (f_r) and every gate whose outputs reach
    only the D pins of f_r or of the LUT-output register (h0); per window it is a pure function of the features.
    Stage B: everything else (popcount, decision, alarm history, valid chain, output registers, and h0 itself)."""

    def __init__(self, cl: G.Netlist):
        self.cl = cl
        P = cl.ports
        feat = set(P["features"][1])
        qn = {f["q"]: i for i, f in enumerate(cl.flops)}
        sup = {}
        for g in cl.gates:
            s_ = set()
            for x in g["ins"]:
                if x in sup:
                    s_ |= sup[x]
                elif x in qn:
                    s_.add(("q", qn[x]))
                elif x in feat:
                    s_.add("feat")
                elif x not in (0, 1):
                    s_.add(("pi", x))
            sup[g["out"]] = frozenset(s_)
        rst = P["rst"][1][0]

        def dsup(f):
            d = cl.flops[f]["d"]
            return sup.get(d, frozenset(["feat"] if d in feat else [("q", qn[d])] if d in qn else []))

        self.fr = [f for f in range(len(cl.flops)) if all(x == "feat" or x == ("pi", rst) for x in dsup(f))]
        frs = set(self.fr)
        self.h0 = [f for f in range(len(cl.flops)) if f not in frs and any(isinstance(x, tuple) and x[0] == "q"
                                                                            and x[1] in frs for x in dsup(f))]
        self.other = [f for f in range(len(cl.flops)) if f not in frs and f not in set(self.h0)]
        readers = defaultdict(list)
        for i, g in enumerate(cl.gates):
            for x in set(g["ins"]):
                readers[x].append(i)
        dread = defaultdict(list)
        for fi, f in enumerate(cl.flops):
            dread[f["d"]].append(fi)
        outs = {b for d, bits in P.values() if d == "output" for b in bits}
        endp = {}
        for i in reversed(range(len(cl.gates))):
            g = cl.gates[i]
            e = set(dread.get(g["out"], []))
            if g["out"] in outs:
                e.add(-1)
            for r in readers.get(g["out"], []):
                e |= endp[r]
            endp[i] = frozenset(e)
        h0s = set(self.h0)
        self.A1 = [i for i in range(len(cl.gates)) if endp[i] and endp[i] <= frs]
        self.A2 = [i for i in range(len(cl.gates)) if endp[i] and endp[i] <= h0s]
        a = set(self.A1) | set(self.A2)
        self.B = [i for i in range(len(cl.gates)) if i not in a]
        assert all(endp[i] for i in range(len(cl.gates))), "gate without a reader"
        assert not any((endp[i] & (frs | h0s)) and not (endp[i] <= frs or endp[i] <= h0s) for i in range(len(cl.gates)))
        frq = {cl.flops[f]["q"] for f in self.fr}
        assert not any(x in frq for i in self.B for x in cl.gates[i]["ins"]), "stage B reads the input register"
        self.seq = self.A1 + [-(f + 1) for f in self.fr] + self.A2          # evaluation order for pp_good
        self.h0d = [cl.flops[f]["d"] for f in self.h0]

    def stage_of_site(self, site):
        k = site[0]
        if k in ("gin", "gout"):
            return "A" if (site[1] in set(self.A1) or site[1] in set(self.A2)) else "B"
        if site[1] in set(self.fr):
            return "A"
        if k == "fd" and site[1] in set(self.h0):
            return "A"
        return "B"

    def program(self, site, v, E: G.Engine):
        """Faulty-cone program of a stage-A fault for pp_faults: (ops, ends)."""
        cl = self.cl
        pos = {}
        for q, g in enumerate(self.seq):
            pos[("g", g) if g >= 0 else ("f", -g - 1)] = q
        reads = defaultdict(list)                       # net -> seq positions reading it
        for q, g in enumerate(self.seq):
            if g >= 0:
                for x in set(cl.gates[g]["ins"]):
                    reads[x].append(q)
            else:
                reads[cl.flops[-g - 1]["d"]].append(q)
        h0_of = {cl.flops[f]["d"]: j for j, f in enumerate(self.h0)}
        if site[0] == "fd" and site[1] in set(self.h0):
            return [], [(self.h0.index(site[1]), -2 if v else -1)]
        if site[0] in ("gin", "gout"):
            start = pos[("g", site[1])]
        else:
            start = pos[("f", site[1])]
        # cone: seq positions reachable from start
        out_net = lambda q: cl.gates[self.seq[q]]["out"] if self.seq[q] >= 0 else cl.flops[-self.seq[q] - 1]["q"]
        cone, stack = {start}, [start]
        while stack:
            q = stack.pop()
            for r in reads.get(out_net(q), []):
                if r not in cone:
                    cone.add(r)
                    stack.append(r)
        local = {}
        ops = []
        for q in sorted(cone):
            g = self.seq[q]
            o = len(local)
            if g >= 0:
                gate = cl.gates[g]
                refs = [local.get(x, -3 - x) if x not in (0, 1) else (-1 if x == 0 else -2) for x in gate["ins"]]
                t = E.tid[gate["type"] + ":" + gate["outpin"]]
                if q == start and site[0] == "gout":
                    ops.append([-3 if v else -2, o, 0])
                else:
                    if q == start and site[0] == "gin":
                        refs[site[2]] = -2 if v else -1
                    ops.append([t, o, len(refs)] + refs)
                local[gate["out"]] = o
            else:
                f = -g - 1
                d = cl.flops[f]["d"]
                if q == start and site[0] == "fq":
                    ops.append([-3 if v else -2, o, 0])
                elif q == start and site[0] == "fd":
                    ops.append([-1, o, 1, -2 if v else -1])
                else:
                    ops.append([-1, o, 1, local.get(d, -3 - d)])
                local[cl.flops[f]["q"]] = o
        ends = [(h0_of[n], o) for n, o in local.items() if n in h0_of]
        return ops, ends


def rtl_model():
    sys.path.insert(0, str(REPO / "scripts"))
    import fault_analysis as FA
    return FA, FA.load_model()


def pack_features(F38: np.ndarray, widths, W: int) -> np.ndarray:
    """(n, 38) integer features -> (sum(widths) + 1, W) uint64 bit-planes of the `features` port (LSB first)."""
    n = len(F38)
    planes = []
    for c, wd in enumerate(widths):
        u = F38[:, c].astype(np.int64) & ((1 << wd) - 1)
        for k in range(wd):
            planes.append(((u >> k) & 1).astype(np.uint8))
    nb = len(planes)
    M = np.zeros((nb, W * 64), np.uint8)
    M[:, :n] = np.array(planes)
    return np.packbits(M, axis=1, bitorder="little").view("<u8").reshape(nb, W)


def bits_to_words(b: np.ndarray, W: int) -> np.ndarray:
    M = np.zeros(W * 64, np.uint8)
    M[:len(b)] = b
    return np.packbits(M, bitorder="little").view("<u8")


def _realdata_worker(args):
    """Stage-A counts and stage-B flags of every collapsed fault on a list of training recordings (field mode: one
    decision per 4 clock cycles, features held, the alarm history cleared at the start of each recording)."""
    keys, faults, stA, stB = args
    import ctypes
    from seizelut.data.featureset import FeatureStore
    J = json.loads((WORK / "rom.json").read_text())
    cl = G.Netlist(J, CLS, CLS)
    S = Stages(cl)
    st = sites(cl, "")
    FA, M = rtl_model()
    th = json.loads((REPO / "export/n4_distill_s0/thresholds.json").read_text())
    widths = [int(f["width_bits"]) for f in th["features"]]
    EA = G.Engine(cl, WORK)
    EB = G.Engine(cl, WORK, gate_subset=S.B, flop_subset=S.h0 + S.other)
    progs = [S.program(st[(faults[r][0], faults[r][1])], faults[r][2], EA) for r in stA]
    po, prog, eo, ends = [0], [], [0], []
    for ops, en in progs:
        for op in ops:
            prog.extend(op)
        po.append(len(prog))
        for j, o in en:
            ends.extend([j, o])
        eo.append(len(ends))
    A = lambda x, dt=np.int32: np.ascontiguousarray(np.array(x, dt))
    po_, prog_, eo_, ends_, h0net, coef = A(po), A(prog), A(eo), A(ends), A(S.h0d), A(M["sign"])
    Pi = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
    Pu = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64))
    P = cl.ports
    pia = A(P["features"][1] + [P["rst"][1][0]])
    seq = A(S.seq)
    _, _, out0, _ = FA.forward(M, np.zeros((1, 38), np.int64))
    obs = P["score"][1] + P["decision"][1] + P["alarm"][1] + P["out_valid"][1]
    grp, always, ov = [0] * 6 + [1, 2, 3], [0] * 8 + [1], P["out_valid"][1][0]
    pib = [P["rst"][1][0], P["valid_in"][1][0]] + S.h0d
    cntA = np.zeros((len(stA), 3), np.int64)
    flB = np.zeros((len(stB), 4), bool)
    good = {"windows": 0, "decisions": 0, "alarms": 0}
    store = FeatureStore("int")
    for key in keys:
        r = store.load_run(key)
        Fx = r.X[:, M["spec"]].astype(np.int64)
        n = len(Fx)
        W = (n + 63) // 64
        _, _, out, score = FA.forward(M, Fx)
        dec = score >= THR
        alm = FA.alarms(dec)
        good["windows"] += n
        good["decisions"] += int(dec.sum())
        good["alarms"] += int(alm.sum())
        planes = pack_features(Fx, widths, W)
        piw = np.ascontiguousarray(np.vstack([planes, np.zeros((1, W), np.uint64)]))
        EA.lib.pp_good(W, len(pia), Pi(pia), Pu(piw), len(seq), Pi(seq))
        # netlist good LUT outputs must equal the RTL model's on every window
        buf = np.zeros(W, np.uint64)
        for j, dnet in enumerate(S.h0d):
            EA.lib.pp_get(dnet, Pu(buf))
            assert (np.unpackbits(buf.view(np.uint8), bitorder="little")[:n] == out[:, j]).all(), (key, j)
        sc8 = A(score, np.int8)
        dg = np.ascontiguousarray(bits_to_words(dec.astype(np.uint8), W))
        ag = np.ascontiguousarray(bits_to_words(alm.astype(np.uint8), W))
        c = np.zeros((len(stA), 3), np.int64)
        EA.lib.pp_faults(W, n, len(stA), Pi(po_), Pi(prog_), Pi(eo_), Pi(ends_), Pi(h0net), Pi(coef),
                         sc8.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)), Pu(dg), Pu(ag), THR, ALARM_N,
                         c.ctypes.data_as(ctypes.POINTER(ctypes.c_long)))
        cntA += c
        # stage B, cycle by cycle
        C = 1 + 4 * n + 4
        sb = np.zeros((C, len(pib)), np.uint8)
        sb[0, 0] = 1
        sb[1 + 4 * np.arange(n), 1] = 1
        Y = out.astype(np.uint8)
        prev = np.vstack([out0.astype(np.uint8), Y[:-1]])
        for k in range(4):
            sb[1 + 4 * np.arange(n) + k, 2:] = prev if k == 0 else Y
        sb[1 + 4 * n:, 2:] = Y[-1]
        for b0 in range(0, len(stB), LANES):
            batch = stB[b0:b0 + LANES]
            EB.clear()
            for lane, rr in enumerate(batch, start=1):
                inst, pin, v = faults[rr]
                EB.inject(st[(inst, pin)], lane, v)
            EB.reset()
            _, acc, _ = EB.run(pib, sb, obs, grp, 4, gate_net=ov, always=always)
            assert all((int(a) & 1) == 0 for a in acc)
            for lane in range(1, len(batch) + 1):
                flB[b0 + lane - 1] |= [bool((int(acc[g]) >> lane) & 1) for g in range(4)]
    return cntA, flB, good


def realdata(faults, reps, workers=4):
    from concurrent.futures import ProcessPoolExecutor
    from seizelut.data.featureset import FeatureStore
    from seizelut.data.split import official_train_subjects
    J = json.loads((WORK / "rom.json").read_text())
    cl = G.Netlist(J, CLS, CLS)
    S = Stages(cl)
    st = sites(cl, "")
    stA = [r for r in reps if S.stage_of_site(st[(faults[r][0], faults[r][1])]) == "A"]
    stB = [r for r in reps if r not in set(stA)]
    store = FeatureStore("int")
    keys = store.runs_of(official_train_subjects())
    parts = [keys[i::workers] for i in range(workers)]
    cntA = np.zeros((len(stA), 3), np.int64)
    flB = np.zeros((len(stB), 4), bool)
    good = defaultdict(int)
    with ProcessPoolExecutor(workers) as ex:
        for cA, fB, g in ex.map(_realdata_worker, [(p, faults, stA, stB) for p in parts]):
            cntA += cA
            flB |= fB
            for k, v in g.items():
                good[k] += v
    return {"recordings": len(keys), "stage_A": stA, "stage_B": stB, "cntA": cntA, "flagsB": flB, "good": dict(good)}


def load_designs():
    WORK.mkdir(parents=True, exist_ok=True)
    J = G.yosys_json(ROM_NETLIST, "seizelut_asic_top", WORK / "rom.json")
    designs = {"rom": (J, "seizelut_asic_top", None)}
    ref = {CLS: J["modules"][CLS]}
    for k, d in LBIST.items():
        Jl = G.yosys_json(G.SKY / "out" / d / "netlist.v", "seizelut_asic_lbist_top", WORK / f"{d}.json")
        designs[k] = (Jl, "seizelut_asic_lbist_top", ref)
        designs[k + "_own"] = (Jl, "seizelut_asic_lbist_top", None)
    return designs


# ---------------------------------------------------------------------------------------------------- ATPG
class ScanSim:
    """Full-scan fault simulation: one pattern (input bits and flip-flop states) per call, 63 faults per word.
    A fault is detected when a primary output or a value captured by a flip-flop differs from the fault-free one."""

    def __init__(self, cl: G.Netlist, faults):
        import ctypes
        self.cl, self.faults = cl, faults
        self.E = G.Engine(cl, WORK)
        self.st = sites(cl, "")
        P = cl.ports
        self.pi = [b for d, bits in P.values() if d == "input" for b in bits]
        self.outs = [b for d, bits in P.values() if d == "output" for b in bits]
        self.q = [f["q"] for f in cl.flops]
        A = lambda x: np.ascontiguousarray(np.array(x, np.int32))
        self._pi, self._obs = A(self.pi), A(self.outs)
        self._out = np.zeros(len(self.outs), np.uint64)
        self._nxt = np.zeros(len(cl.flops), np.uint64)
        self._ip = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
        self._up = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64))
        self.ALL = np.uint64(0xFFFFFFFFFFFFFFFF)

    def matrix(self, patterns, flist):
        """Detection matrix (patterns x faults) without fault dropping."""
        M = np.zeros((len(patterns), len(flist)), bool)
        lib = self.E.lib
        words = [(np.ascontiguousarray(np.where(pb.astype(bool), self.ALL, np.uint64(0))),
                  np.ascontiguousarray(np.where(qb.astype(bool), self.ALL, np.uint64(0)))) for pb, qb in patterns]
        for b0 in range(0, len(flist), LANES):
            batch = flist[b0:b0 + LANES]
            self.E.clear()
            for lane, r in enumerate(batch, start=1):
                inst, pin, v = self.faults[r]
                self.E.inject(self.st[(inst, pin)], lane, v)
            for k, (piw, qw) in enumerate(words):
                lib.comb_eval(len(self.pi), self._ip(self._pi), self._up(piw), self._up(qw), len(self.outs),
                              self._ip(self._obs), self._up(self._out), self._up(self._nxt))
                allw = np.concatenate([self._out, self._nxt])
                ref = np.where(allw & np.uint64(1), self.ALL, np.uint64(0))
                d = int(np.bitwise_or.reduce(allw ^ ref))
                for lane in range(1, len(batch) + 1):
                    if (d >> lane) & 1:
                        M[k, b0 + lane - 1] = True
        return M

    def first_detect(self, patterns, flist):
        """patterns: list of (input bits, state bits) uint8 arrays. Returns {fault: index of the first pattern that
        detects it} (fault dropping in pattern order)."""
        first = {}
        words = [(np.where(pb.astype(bool), self.ALL, np.uint64(0)), np.where(qb.astype(bool), self.ALL, np.uint64(0)))
                 for pb, qb in patterns]
        lib = self.E.lib
        for b0 in range(0, len(flist), LANES):
            batch = flist[b0:b0 + LANES]
            self.E.clear()
            for lane, r in enumerate(batch, start=1):
                inst, pin, v = self.faults[r]
                self.E.inject(self.st[(inst, pin)], lane, v)
            live = (1 << (len(batch) + 1)) - 2
            for k, (piw, qw) in enumerate(words):
                piw = np.ascontiguousarray(piw)
                qw = np.ascontiguousarray(qw)
                lib.comb_eval(len(self.pi), self._ip(self._pi), self._up(piw), self._up(qw), len(self.outs),
                              self._ip(self._obs), self._up(self._out), self._up(self._nxt))
                allw = np.concatenate([self._out, self._nxt])
                ref = np.where(allw & np.uint64(1), self.ALL, np.uint64(0))
                d = int(np.bitwise_or.reduce(allw ^ ref)) & live
                while d:
                    b = (d & -d).bit_length() - 1
                    d &= d - 1
                    first[batch[b - 1]] = k
                    live &= ~(1 << b)
                if not live:
                    break
        return first


def atpg(cl: G.Netlist, faults, targets, n_random=4096, seed=2026):
    """Full-scan test set for the testable collapsed faults: random patterns (kept only where they are the first to
    detect a fault), then one SAT-generated pattern per fault still undetected with fault dropping, then reverse-order
    compaction. Returns pattern counts and the scan-test cycles for one chain."""
    S = ScanSim(cl, faults)
    sat = ScanSAT(cl)
    rng = np.random.default_rng(seed)
    npi, nq = len(S.pi), len(S.q)
    rand = [(rng.integers(0, 2, npi, dtype=np.uint8), rng.integers(0, 2, nq, dtype=np.uint8)) for _ in range(n_random)]
    first = S.first_detect(rand, targets)
    keep = sorted(set(first.values()))
    pats = [rand[k] for k in keep]
    n_rand_kept = len(pats)
    det = set(first)
    rest = [r for r in targets if r not in det]
    n_rest = len(rest)
    st = S.st
    for r in rest:
        if r in det:
            continue
        inst, pin, v = faults[r]
        ok, m = sat.check(st[(inst, pin)], v, want_model=True)
        assert ok, ("a fault proven testable has no pattern", faults[r])
        val = lambda net: 1 if net == 1 else 0 if net == 0 else (1 if m[net] > 0 else 0)
        pat = (np.array([val(n) for n in S.pi], np.uint8), np.array([val(n) for n in S.q], np.uint8))
        f2 = S.first_detect([pat], [x for x in rest if x not in det])
        assert r in f2, ("SAT pattern does not detect its fault in simulation", faults[r])
        det |= set(f2)
        pats.append(pat)
    n_before = len(pats)
    # reverse-order compaction (twice)
    for _ in range(2):
        first = S.first_detect(pats[::-1], targets)
        assert len(first) == len(targets)
        keep = sorted(set(first.values()))
        pats = [pats[::-1][k] for k in keep]
    n_rev = len(pats)
    # greedy set cover on the full detection matrix, then drop patterns made unnecessary by later picks
    M = S.matrix(pats, targets)
    assert M.any(0).all()
    left, pick = np.ones(len(targets), bool), []
    while left.any():
        k = int(np.argmax((M & left).sum(1)))
        pick.append(k)
        left &= ~M[k]
    for k in list(pick):
        others = [x for x in pick if x != k]
        if M[others].any(0).all():
            pick = others
    L = nq
    return {"method": "full scan, SAT-based ATPG (CaDiCaL via python-sat) after random patterns, fault dropping, "
                      "reverse-order compaction twice, then greedy set cover on the detection matrix; no dynamic "
                      "compaction",
            "random_patterns_tried": n_random, "random_patterns_kept": n_rand_kept,
            "faults_left_after_random": n_rest, "patterns_before_compaction": n_before,
            "patterns_after_reverse_order": n_rev, "patterns": len(pick), "faults_detected": len(targets),
            "scan_flops": L, "scan_cycles_one_chain": len(pick) * (L + 1) + L}


# ---------------------------------------------------------------------------------------------------- summary
def cell_area(name: str) -> float:
    import re
    s = G.LIB.read_text()
    i = s.index(f'cell ("{name}")')
    return float(re.search(r"area : ([0-9.]+)", s[i:i + 4000]).group(1))


def realdata_classes(reps):
    """Per collapsed fault (aligned with reps): does it change score / decision / alarm / out_valid on the training
    recordings, and in how many windows (stage A only; stage B is cycle-accurate but only flags)."""
    R = np.load(WORK / "realdata.npz")
    pos = {r: i for i, r in enumerate(reps)}
    n = len(reps)
    fl = np.zeros((n, 4), bool)           # score, decision, alarm, out_valid
    cnt = np.full((n, 3), -1, np.int64)   # stage A: windows with a changed score, decision, alarm
    for k, r in enumerate(R["stA"].tolist()):
        fl[pos[r], :3] = R["cntA"][k] > 0
        cnt[pos[r]] = R["cntA"][k]
    for k, r in enumerate(R["stB"].tolist()):
        fl[pos[r]] = R["flagsB"][k]
    return fl, cnt, json.loads(str(R["good"])), int(R["recordings"]), set(R["stA"].tolist())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-sat", action="store_true")
    ap.add_argument("--no-atpg", action="store_true")
    ap.add_argument("--rerun", action="store_true", help="redo the self-test and SAT runs even if cached")
    ap.add_argument("--realdata-only", action="store_true", help="only the training-data run (needs faultlist.json)")
    args = ap.parse_args()
    t0 = time.time()
    if args.realdata_only:
        fl = json.loads((WORK / "faultlist.json").read_text())
        faults, cls_of = [tuple(x) for x in fl["faults"]], fl["cls_of"]
        R = realdata(faults, sorted(set(cls_of)))
        np.savez(WORK / "realdata.npz", stA=np.array(R["stage_A"]), stB=np.array(R["stage_B"]), cntA=R["cntA"],
                 flagsB=R["flagsB"], good=json.dumps(R["good"]), recordings=R["recordings"])
        print(R["good"], f"{time.time() - t0:.0f} s")
        return 0
    designs = load_designs()
    J = designs["rom"][0]
    cl = G.Netlist(J, CLS, CLS)
    faults, cls_of = fault_list(cl)
    reps = sorted(set(cls_of))
    print(f"classifier: {len(cl.gates)} gates, {len(cl.flops)} flip-flops; {len(faults)} faults, "
          f"{len(reps)} after collapsing")
    res = {"what": "single stuck-at faults on the cell pins of the synthesised SKY130 classifier netlist (module "
                   "lutnet_classifier_plain of results/asic/seizelut_asic_top_sky130.v), decision P30",
           "netlist": {"gates": len(cl.gates), "flip_flops": len(cl.flops), "cells": len(cl.cells)},
           "faults_uncollapsed": len(faults), "faults_collapsed": len(reps), "tests": {}}
    cache = WORK / "selftest_detect.npz"
    if cache.exists() and not args.rerun:
        D = np.load(cache)
        assert D["reps"].tolist() == reps
        det = {k: D[k] for k in ("rom", "lbist_4k", "lbist_16k", "lbist_32k")}
        ncyc = json.loads((WORK / "selftest_cycles.json").read_text()) if (WORK / "selftest_cycles.json").exists() \
            else {}
    else:
        det, ncyc = {}, {}
        for name in ("rom", "lbist_4k", "lbist_16k", "lbist_32k"):
            Jd, top, rep = designs[name]
            nl = G.Netlist(Jd, top, CLS, replace=rep)
            det[name], ncyc[name] = self_test(nl, reps, faults, 40000, "")
            print(f"{name}: {ncyc[name]} cycles, detects {det[name].sum()}  [{time.time() - t0:.0f} s]")
        np.savez(cache, reps=np.array(reps), **det)
        json.dump({"faults": faults, "cls_of": cls_of}, open(WORK / "faultlist.json", "w"))
    if not ncyc:
        for name in ("rom", "lbist_4k", "lbist_16k", "lbist_32k"):
            Jd, top, rep = designs[name]
            nl = G.Netlist(Jd, top, CLS, replace=rep)
            _, n_ = self_test(nl, reps[:1], faults, 40000, "")
            ncyc[name] = int(n_)
        (WORK / "selftest_cycles.json").write_text(json.dumps(ncyc))
    for name in det:
        res["tests"][name] = {"cycles_to_done": int(ncyc[name]), "detected": int(det[name].sum())}
    # the logic-BIST designs with their own classifier netlists (as synthesised with the generator), as a check
    own_f = WORK / "selftest_own.json"
    if own_f.exists() and not args.rerun:
        own = json.loads(own_f.read_text())
    else:
        own = {}
        for name in ("lbist_4k", "lbist_16k", "lbist_32k"):
            Jd, top, _ = designs[name + "_own"]
            clo = G.Netlist(Jd, CLS, CLS)
            fo, co = fault_list(clo)
            ro = sorted(set(co))
            nl = G.Netlist(Jd, top, CLS)
            d, _ = self_test(nl, ro, fo, 40000, "")
            own[name] = {"gates": len(clo.gates), "flip_flops": len(clo.flops), "faults_uncollapsed": len(fo),
                         "faults_collapsed": len(ro), "detected": int(d.sum())}
            print(name, "own netlist", own[name], f"[{time.time() - t0:.0f} s]")
        own_f.write_text(json.dumps(own))
    res["lbist_own_netlist_check"] = own
    # SAT: full-scan redundancy
    red_f = WORK / "redundant.json"
    if red_f.exists() and not args.rerun:
        red = set(json.loads(red_f.read_text()))
    elif not args.no_sat:
        sat = ScanSAT(cl)
        st = sites(cl, "")
        red = {r for r in reps if not sat.check(st[(faults[r][0], faults[r][1])], faults[r][2])[0]}
        red_f.write_text(json.dumps(sorted(red)))
    else:
        red = None
    if red is not None:
        anydet = np.zeros(len(reps), bool)
        for d in det.values():
            anydet |= d
        redm = np.array([r in red for r in reps])
        assert not (redm & anydet).any(), "a fault proven redundant is detected"
        res["redundant_full_scan"] = int(redm.sum())
        res["testable_full_scan"] = len(reps) - int(redm.sum())
        for name, d in det.items():
            res["tests"][name]["of_testable_pct"] = round(100 * d.sum() / (len(reps) - redm.sum()), 2)
    for name, d in det.items():
        res["tests"][name]["of_collapsed_pct"] = round(100 * d.mean(), 2)
    # ATPG
    atpg_f = WORK / "atpg.json"
    if red is not None and not args.no_atpg:
        if atpg_f.exists() and not args.rerun:
            res["atpg"] = json.loads(atpg_f.read_text())
        else:
            res["atpg"] = atpg(cl, faults, [r for r in reps if r not in red])
            atpg_f.write_text(json.dumps(res["atpg"]))
        print("ATPG", res["atpg"], f"[{time.time() - t0:.0f} s]")
        a_d, a_s = cell_area("sky130_fd_sc_hd__dfxtp_1"), cell_area("sky130_fd_sc_hd__sdfxtp_1")
        res["atpg"]["scan_flop_area_um2"] = {"dfxtp_1": a_d, "sdfxtp_1": a_s,
                                             "added_by_scan_flops": round(len(cl.flops) * (a_s - a_d), 1)}
    # training data
    if (WORK / "realdata.npz").exists():
        fl, cnt, good, nrec, stA = realdata_classes(reps)
        score, dec, alarm, valid = fl.T
        anyr = fl.any(1)
        dup = score | dec | alarm | valid           # what the comparator sees (out_valid, score, decision, alarm; P32)
        classes = {"any_output": anyr, "score": score, "decision": dec, "alarm": alarm, "out_valid": valid,
                   "alarm_only": alarm & ~(score | dec | valid)}
        tests = dict(det)
        tests["duplication"] = dup
        if red is not None:
            assert not (redm & anyr).any(), "a fault proven redundant changes an output on the training data"
            if res.get("atpg", {}).get("faults_detected") == res["testable_full_scan"]:
                tests["atpg_full_scan"] = ~redm     # the ATPG patterns detect every testable fault
        cov = {}
        for t, d in tests.items():
            cov[t] = {c: {"faults": int(m.sum()), "detected": int((d & m).sum()),
                          "pct": round(100 * (d & m).sum() / max(m.sum(), 1), 2)} for c, m in classes.items()}
        # how often do relevant faults that the ROM test misses act on the training data (stage A counts)
        missed = dec & ~det["rom"]
        a_idx = np.array([r in stA for r in reps])
        mA = missed & a_idx
        res["training_data"] = {
            "recordings": nrec, "windows": good["windows"], "decisions_positive": good["decisions"],
            "alarms": good["alarms"],
            "mode": "field mode: one decision per 4 clock cycles, features held, one reset cycle per recording",
            "faults_by_effect": {c: int(m.sum()) for c, m in classes.items()},
            "faults_without_effect": int((~anyr).sum()),
            "coverage": cov,
            "rom_missed_decision_faults": {
                "total": int(missed.sum()), "stage_A": int(mA.sum()), "stage_B": int((missed & ~a_idx).sum()),
                "stage_A_changed_decisions_median": float(np.median(cnt[mA, 1])) if mA.any() else None,
                "stage_A_changed_decisions_max": int(cnt[mA, 1].max()) if mA.any() else None,
                "stage_A_changed_alarms_max": int(cnt[mA, 2].max()) if mA.any() else None},
        }
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    print(f"wrote {OUT.relative_to(REPO)}  [{time.time() - t0:.0f} s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
