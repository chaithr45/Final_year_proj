# Venue options for the first paper (checked 2 December 2026, official pages only)

**Final decision (3 December 2026, decisions P19 and P28): IEEE TVLSI, regular paper, official TVLSI LaTeX template,
target at most 9 pages; source in `paper/tvlsi/`.** The first decision of 2 December (P9, IEEE TBioCAS) was replaced
by P19; the comparison below is kept as the record.

The paper: a self-testing, multiplier-free, LUT-native multimodal seizure detector with its integer front end in the
fabric of a Kria KV260, exhaustive single-fault analysis and an on-chip self-test, measured on the board.

| | FCCM 2027 (conference) | IEEE TBioCAS (journal) | IEEE TCAS-II (journal, briefs) |
|---|---|---|---|
| Scope | FPGA and custom computing machines | "areas at the crossroads of Circuits and Systems and Life Sciences"; submissions "must demonstrate synergies between circuits and systems and medicine/biology" | "theory, analysis, design, and practical implementations of circuits, and the application of circuit techniques to systems and signal processing" |
| Length | long paper at most 8 pages, references excluded | "no more than 9 pages", references and biographies included; the IEEE 2026 charges list shows 11 pages for TBCAS (the two official sources disagree; plan for 9) | strict 5 pages: 4.5 content and 0.5 references |
| Review | double-anonymous | single-anonymous ("identities of the reviewers are not known to the authors") | single-anonymous |
| Mandatory cost, traditional (non open access) option | at least one author registered "at the full Member / Non-Member registration rate, regardless of whether or not they are students"; fee amounts not yet published; travel to Provo, Utah, 9-12 May 2027 | none within the page limit; $125 per page beyond it | none stated within 5 pages |
| Optional costs | none stated | voluntary page charge request $110 per page; colour in print $275 per figure (colour online is free) | voluntary $110 per page; colour in print $275 per figure |
| Open access fee (for reference) | n/a | $2,800 (2026), $2,995 (2027) | $2,800 (2026) |
| Remote presentation or student support | not stated on the official pages | n/a | n/a |
| Timing | abstract 10 Jan 2027, paper 17 Jan 2027, notification 14 Mar 2027 | "first decision within 60 days", final decision "within 120 days" | binary accept or reject; target publication 4 months after the month of submission |
| AI-assisted content | IEEE policy, quoted in the call: disclose in the acknowledgments | IEEE publication: same IEEE policy applies (not restated on the journal pages read) | same |

Sources: https://www.fccm.org/call-for-papers-2027/, https://www.fccm.org/registration-2027/,
https://www.fccm.org/venue-2027/, https://ieee-cas.org/publication/TBioCAS,
https://ieee-cas.org/publication/TBioCAS/guidelines-authors,
https://ieee-cas.org/publication/TBioCAS/tbiocas-manuscript-submission-guide,
https://ieee-cas.org/publication/tcas-ii, https://ieee-cas.org/publication/TCAS-II/guidelines-author,
https://ieee-cas.org/publication/TCAS-II/tcas-ii-manuscript-submission-guide,
https://open.ieee.org/for-authors/article-processing-charges/, IEEE 2026 Article Processing Charge list
(journals.ieeeauthorcenter.ieee.org, file dated 2026-07-30).

## Recommendation: IEEE TBioCAS

- **Scope fits.** The paper is exactly a circuits-and-systems contribution with a medical purpose; TBioCAS asks for
  that synergy explicitly. TCAS-II has no medical angle and FCCM has no clinical one.
- **No mandatory fee** if the paper stays within 9 pages including references and biographies; no travel.
- **Length fits the content.** Front end, classifier, fault analysis, self-test and board measurement need about 8
  pages; TCAS-II's 5 pages cannot hold them.
- **Single-anonymous review**, so the public repository and a Zenodo DOI can be published as soon as you decide.
- Trade-off: a journal decision takes about 2 to 4 months against FCCM's fixed March notification; FCCM has the
  stronger FPGA audience.

TCAS-II remains a good later home for a short, measured circuit result such as the Phase 3 delta-sigma ADC.

## Keeping the draft usable for either venue until you decide (superseded by P28: no switch; TVLSI only)

One LaTeX source with a switch: FCCM mode uses the IEEE conference class, anonymous author block, no biographies,
and at most 8 pages before references; TBioCAS mode uses the IEEE journal class, author block, guide and AI
acknowledgment, and biographies, at most 9 pages in total. The body is written to about 7.5 pages so that both fit.

## Second check (2 December 2026): IEEE TVLSI against IEEE TBioCAS

| | IEEE TVLSI | IEEE TBioCAS |
|---|---|---|
| Scope fit | covers "design and realization of microelectronic systems using VLSI/ULSI technologies"; listed topics include "System-level Test", "Reliable VLSI/ULSI Systems", "Adaptive Computing Systems with FPGA components" and "VLSI/ULSI Neural Networks and Their Applications". EDICS: TEST (Built-In Self-Test, Reliability, Fault-tolerant circuit design), REC (Hardware acceleration on FPGAs), DNN, SENS (Biomedical) | requires "synergies between circuits and systems and medicine/biology" |
| Regular paper length | 9 pages without overlength charge (IEEE 2026 charges list); the journal's own author page could not be read from here | 9 pages including references and biographies (journal guide); 11 in the IEEE 2026 list |
| Mandatory charge, non open access | none within the free pages; the overlength charge per page is printed as "$2" in the IEEE 2026 list (a truncated value; amount not confirmed) | none within 9 pages; $125 per extra page |
| Colour | online free; print $275 per figure (IEEE Author Center) | same |
| Review | single-anonymous, at least two reviewers | single-anonymous |
| Time to first decision | not stated on the pages read | "within 60 days" (target) |

Sources: https://ieee-cas.org/publication/tvlsi; TVLSI EDICS editorial, M. R. Stan, IEEE TVLSI 31(12), Dec 2023,
DOI 10.1109/TVLSI.2023.3324533 (https://ieee-cas.org/files/ieeecass/2024-01/Editorial_Rolling_Out_the_IEEE_TVLSI_EDICS.pdf);
IEEE 2026 Article Processing Charge list (journals.ieeeauthorcenter.ieee.org, 2026-07-30);
https://journals.ieeeauthorcenter.ieee.org/your-role-in-article-production/about-potential-article-processing-charges/.
https://tvlsi.ieee.org/ returned HTTP 418 to the automated reader, so its "Information for Authors" page is unverified.

Recommendation: TVLSI, on two conditions: a place-and-route result for the SKY130 design before submission, and a
related-work section that covers self-test and fault tolerance of neural-network hardware, since TVLSI reviewers judge
the VLSI evidence. Reasons: the contribution (self-test, exhaustive fault analysis, cost) is listed by name in the
TVLSI EDICS; the detection accuracy, the paper's weak point, matters less to a VLSI journal than to a biomedical one;
and TBioCAS stays free for the neonatal EEG paper. Decision pending (P18).
