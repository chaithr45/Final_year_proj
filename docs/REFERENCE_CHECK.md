# Reference check of the TVLSI paper

Every reference in `paper/tvlsi/main.bbl` (65, in citation order) was checked on 5 December 2026 against the record of its DOI
(Crossref API) or, without a DOI, against the official page named in the table. For DOI references the check compares the
title (letters and digits only, ignoring capitals), the authors' family names in order, the year, the volume, the issue and the
pages automatically, and the venue by reading both names side by side. Capitalisation was checked separately, on the
rendered reference list. "Crossref" in the table means that all of these fields match the DOI's Crossref record; the
scripts and downloaded records were not committed.

Status: **PASS** = every field matches; **PASS after fix** = a field differed and `refs.bib` was corrected to the official
record; **PARTIAL** = everything matches except a field the official page could not be reached for; **NOT VERIFIED** = the
official page refused automated access.

| # | Key | Status | Checked against | Notes |
|---|---|---|---|---|
| 1 | `Elger2018` | PASS | Crossref (DOI 10.1016/S1474-4422(18)30038-3) |  |
| 2 | `Beniczky2021` | PASS | Crossref (DOI 10.1111/epi.16818) |  |
| 3 | `Verma2010` | PASS | Crossref (DOI 10.1109/jssc.2010.2042245) | capitalisation fixed: EEG, SoC |
| 4 | `Yoo2013` | PASS | Crossref (DOI 10.1109/jssc.2012.2221220) | capitalisation fixed: EEG, SoC |
| 5 | `Chen2014` | PASS | Crossref (DOI 10.1109/jssc.2013.2284346) | capitalisation fixed: CMOS, SoC |
| 6 | `BinAltaf2015` | PASS | Crossref (DOI 10.1109/jssc.2015.2482498) | capitalisation fixed: SoC |
| 7 | `Shoaran2018` | PASS | Crossref (DOI 10.1109/jetcas.2018.2844733) |  |
| 8 | `OLeary2018` | PASS | Crossref (DOI 10.1109/jssc.2018.2869579) | capitalisation fixed: NURIP |
| 9 | `Huang2020` | PASS | Crossref (DOI 10.1109/jssc.2019.2954775) | capitalisation fixed: mW, SVM |
| 10 | `Chua2022` | PASS | Crossref (DOI 10.1109/jssc.2022.3172231) | capitalisation fixed: SOUL |
| 11 | `Shin2022` | PASS | Crossref (DOI 10.1109/jssc.2022.3204508) | capitalisation fixed: NeuralTree, µJ, SoC |
| 12 | `IEC60601` | PASS | IEC webstore, publication 67497: "IEC 60601-1:2005+AMD1:2012+AMD2:2020 CSV, Medical electrical equipment - Part 1: General requirements for basic safety and essential performance", edition 3.2, published 2020-08-20 |  |
| 13 | `ISO26262` | PASS | https://www.iso.org/standard/68383.html, read by the author in a browser on 5 Dec 2026: ISO 26262-1:2018, "Road vehicles — Functional safety — Part 1: Vocabulary", edition 2, published 2018-12 | number, title and year match (the reference prints the dashes as en dashes); iso.org refuses automated access (HTTP 403), so this check was made by hand; capitalisation fixed: Functional |
| 14 | `Li2017` | PASS | Crossref (DOI 10.1145/3126908.3126964) | capitalisation fixed: DNN |
| 15 | `Reagen2018` | PASS | Crossref (DOI 10.1109/dac.2018.8465834) | the official title spells the framework "Ares" (not ARES); protected as written |
| 16 | `Ahmadilivani2024` | PASS | Crossref (DOI 10.1145/3638242) |  |
| 17 | `Zhang2018` | PASS | Crossref (DOI 10.1109/vts.2018.8368656) |  |
| 18 | `Zhang2019` | PASS | Crossref (DOI 10.1109/mdat.2019.2915656) |  |
| 19 | `Hanif2020` | PASS after fix | Crossref except the year (DOI 10.1098/rsta.2019.0164) | year 2019 -> 2020 and month Dec. -> Feb.: vol. 378, no. 2164 is the issue printed on 7 Feb. 2020 (Crossref journal-issue date; online 23 Dec. 2019); capitalisation fixed: SalvageDNN |
| 20 | `Kundu2021` | PASS | Crossref (DOI 10.1109/tvlsi.2020.3048829) |  |
| 21 | `Kundu2022` | PASS | Crossref (DOI 10.1109/vts52500.2021.9794227) | the DOI suffix contains 2021, but its record is the 2022 IEEE 40th VLSI Test Symposium, as cited |
| 22 | `He2021` | PASS | Crossref (DOI 10.1109/itc50571.2021.00017) |  |
| 23 | `Uezono2022` | PASS | Crossref (DOI 10.1109/itc50671.2022.00054); pages from the IEEE Xplore PDF supplied by the author | Crossref has no pages; pp. 465-473 (added from Semantic Scholar) match the printed page numbers of the PDF, 465 on its first page and 473 on its ninth and last |
| 24 | `Libano2019` | PASS | Crossref (DOI 10.1109/tns.2018.2884460) | capitalisation fixed: FPGAs |
| 25 | `Gambardella2019` | PASS | Crossref (DOI 10.1109/dft.2019.8875314) |  |
| 26 | `TorresHuitzil2017` | PASS | Crossref (DOI 10.1109/access.2017.2742698) |  |
| 27 | `Mittal2020` | PASS | Crossref (DOI 10.1016/j.sysarc.2019.101689) | capitalisation fixed: DNN |
| 28 | `Ibrahim2020` | PASS | Crossref (DOI 10.1016/j.microrel.2020.113969) | capitalisation fixed: DNN |
| 29 | `Bacellar2024` | PASS | PMLR page proceedings.mlr.press/v235/bacellar24a: title, seven authors in order, ICML, PMLR vol. 235, pp. 2277-2295, 2024 |  |
| 30 | `Umuroglu2020` | PASS | Crossref (DOI 10.1109/FPL50879.2020.00055) |  |
| 31 | `Petersen2022` | PASS after fix | NeurIPS proceedings page and its BibTeX: title, four authors, Advances in Neural Information Processing Systems vol. 35, 2022 (DOI 10.52202/068431-0146) | pages 2006-2018 and DOI 10.52202/068431-0146 added (were missing) |
| 32 | `Wang2019` | PASS | Crossref (DOI 10.1109/FCCM.2019.00014) |  |
| 33 | `Andronic2023` | PASS | Crossref (DOI 10.1109/ICFPT59805.2023.00012) |  |
| 34 | `Andronic2024` | PASS | Crossref (DOI 10.1109/FPL64840.2024.00028) |  |
| 35 | `Khataei2025` | PASS | Crossref (DOI 10.1145/3706628.3708877) |  |
| 36 | `AMD2025SEM` | PASS after fix | AMD documentation portal (docs.amd.com, PG187): "UltraScale Architecture Soft Error Mitigation Controller LogiCORE IP Product Guide (PG187)", version 3.1, released 2026-07-22 | year 2025 -> Jul. 2026 and version v3.1 added (current official edition); stray comma removed from the title |
| 37 | `John2023` | PASS | Crossref (DOI 10.1109/ICRC60800.2023.10386729) |  |
| 38 | `Bacellar2026` | PASS | arXiv abstract page and API for 2603.22770: "From Arithmetic to Logic: The Resilience of Logic and Lookup-Based Neural Networks Under Parameter Bit-Flips", seven authors in the cited order (Bacellar, Chemudupati, Nag, Seigler, Lima, França, John), v1 24 Mar 2026 (v2 2 Jul 2026), primary category cs.LG, no journal reference |  |
| 39 | `Stroud1996` | PASS | Crossref record of the DOI: title, authors and venue (14th VLSI Test Symposium) match (DOI 10.1109/VTEST.1996.510883); year and pages from the IEEE Xplore PDF supplied by the author | the record has no date and no pages; pp. 387-392 (added from Semantic Scholar) match the printed page numbers of the PDF, 387 on its first page and 392 on its sixth and last, and its first page prints "14th VLSI Test Symposium - 1996" and "(c) 1996 IEEE". Crossref stores the third author's whole name as the family name; the author is Ping Chen |
| 40 | `Abramovici2001` | PASS | Crossref (DOI 10.1109/92.920830) |  |
| 41 | `Abramovici2004` | PASS | Crossref (DOI 10.1109/TVLSI.2004.837989) |  |
| 42 | `Agrawal1993` | PASS | Crossref (DOI 10.1109/54.199807) |  |
| 43 | `Rajski2000` | PASS | Crossref (DOI 10.1109/43.875312) |  |
| 44 | `Alfke1996` | PASS | AMD documentation portal: XAPP052 v1.1, 7 July 1996, "Application Note by Peter Alfke", title as cited; its tap table lists 64,63,61,60 for 64 bits, as Section VII-B uses |  |
| 45 | `Wunderlich1987` | PASS | Crossref (DOI 10.1145/37888.37947) |  |
| 46 | `Wunderlich1988` | PASS | Crossref; the record has no date, so the year comes from the proceedings name (International Test Conference 1988) (DOI 10.1109/TEST.1988.207808) |  |
| 47 | `Touba2001` | PASS | Crossref (DOI 10.1109/43.918212) |  |
| 48 | `Hellebrand1995` | PASS | Crossref (DOI 10.1109/12.364534) |  |
| 49 | `Hellebrand1996` | PASS | Crossref; year from the proceedings name (International Test Conference 1996) (DOI 10.1109/TEST.1996.556962) |  |
| 50 | `Li2008CASP` | PASS | Crossref (DOI 10.1109/DATE.2008.4484786) |  |
| 51 | `Kochte2009` | PASS | Crossref (DOI 10.1109/ETS.2009.26) |  |
| 52 | `Psarakis2010` | PASS | Crossref (DOI 10.1109/MDT.2010.5) |  |
| 53 | `Mitra2000` | PASS | Crossref; year from the proceedings name (International Test Conference 2000) (DOI 10.1109/TEST.2000.894311) |  |
| 54 | `Bhagubai2025` | PASS | Crossref; 1228 is the article number (Crossref article-number), issue 1 (DOI 10.1038/s41597-025-05580-x) |  |
| 55 | `Dan2024` | PASS | Crossref (DOI 10.1111/epi.18113) | printed in vol. 66, suppl. S3, 2025 (online 2024); capitalisation fixed: the expansion of SzCORE |
| 56 | `Vandecasteele2021` | PASS | Crossref (DOI 10.1111/epi.16990) |  |
| 57 | `Hamzaoglu1998` | PASS | Crossref record of the IEEE DOI: title, authors, ICCAD 1998 (no pages in that record); pages 283-289 from the Crossref record of the ACM DOI of the same paper, 10.1145/288548.288615 |  |
| 58 | `Flores1999` | PASS | Crossref; year from the proceedings name (Ninth Great Lakes Symposium on VLSI) (DOI 10.1109/GLSV.1999.757365) |  |
| 59 | `Chvatal1979` | PASS | Crossref (DOI 10.1287/moor.4.3.233) |  |
| 60 | `Yosys` | PASS | yosyshq.net/yosys (page title "Yosys Open SYnthesis Suite") and the README of github.com/YosysHQ/yosys ("Copyright (C) 2012 - 2026 Claire Xenia Wolf") | capitalisation fixed: Open SYnthesis Suite |
| 61 | `SKY130` | PASS after fix | README of github.com/google/skywater-pdk: "The SkyWater Open Source PDK is a collaboration between Google and SkyWater Technology Foundry" | title changed to the official name "SkyWater open source PDK (SKY130)" and author order to Google and SkyWater Technology Foundry |
| 62 | `Icarus` | PASS | steveicarus.github.io/iverilog: "Icarus Verilog documentation", names Stephen Williams |  |
| 63 | `OpenSTA` | PASS after fix | README of github.com/parallaxsw/OpenSTA: heading "Parallax Static Timing Analyzer"; licensed by Parallax Software | title changed to "OpenSTA: Parallax static timing analyzer" |
| 64 | `LibreLane` | PASS after fix | github.com/librelane/librelane: package description "An infrastructure for implementing chip design flows" | title changed from a paraphrase to that description |
| 65 | `Verilator` | PASS | veripool.org/verilator names Wilson Snyder |  |

Totals: 59 PASS, 6 PASS after fix, 0 PARTIAL, 0 NOT VERIFIED, of 65 (updated 5 December 2026: [23] and [39] confirmed
from the publisher PDFs; [19] month; [13] checked by the author on iso.org).

No open items.

The seven chips of Table I ([3], [4], [6], [7], [8], [10], [11]) were also read in full, from PDFs the author supplied
(not committed): the process, area and energy cells of the table and the statement on self-test come from the full texts.

`refs.bib` also holds one entry the paper does not cite (`Zhu2021`); it does not appear in the reference list.
