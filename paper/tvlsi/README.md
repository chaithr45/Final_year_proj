# TVLSI paper (draft)

IEEE Transactions on Very Large Scale Integration (VLSI) Systems, regular paper (decisions P19, P26, P28 in
`docs/DECISIONS.md`). Target: at most 9 pages including references and the biography.

## Template

Official TVLSI LaTeX regular template, `TVLSI_latex_regular_template_2026nov.zip`, downloaded by the author from the
journal's site. Only `IEEEtran.cls` is copied here, unmodified:

```
45553763534ccfc59a506ba2e17f91c825bf4f21675043ce6754650f1c9dd48d  IEEEtran.cls   (v1.8b)
```

The preamble of `main.tex` is the template's own (`bare_jrnl_new_sample4.tex`); no package is added. Consequences:
tables use `\hline` and `array` (no booktabs, no multirow), units use `textcomp` (`\textmu`, `\textdegree`) and thin
spaces (no siunitx), no colour (no xcolor), no TikZ: figures are PDF files. The bibliography uses `IEEEtran.bst` from
TeX Live (a style file, not a package). The template loads `algorithmic`/`algorithm`, which TeX Live ships in the
`algorithms` package (`texlive-science` on Debian/Ubuntu).

## Where the numbers come from

Every number of our own is a macro in `generated/numbers.tex` or a cell of a `generated/tab_*.tex` table, and the
figures are in `figures/`; all of them are written by

```
python scripts/paper/make_tvlsi.py
```

from the committed result files (`results/tables/`, `results/asic/`, `hw/kv260/measured/`, `export/n4_distill_s0/`).
Continuous integration runs `python scripts/paper/make_tvlsi.py --check`, which fails when a generated `.tex` file no
longer matches the results. Literature values (Table I) are typed from the cited abstracts (`docs/RELATED_WORK.md`);
every DOI in `refs.bib` was checked against Crossref.

## Build

```
cd paper/tvlsi && latexmk -pdf main.tex
```

## Open items for the author

- Acknowledgments: the system name in the disclosure sentence is approved; the clause that the author checked every
  result and reference is confirmed only after the author has read the full draft.
- Related work: the author is obtaining the full papers of Table I through the NITW library. Until each one is
  checked, the text says that their abstracts do not report a self-test, never that a chip has no self-test.
- Post-layout numbers replace the post-synthesis ones when the laptop place-and-route run returns (`hw/asic/pnr/`).
- Free page count (the author is confirming it on the journal's charges page).
