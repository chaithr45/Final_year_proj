# Related work: self-test and fault tolerance of neural-network hardware, and seizure-detection chips

Every reference below was checked on 2 Dec 2026 against its DOI record in Crossref (title, authors, venue, year,
volume and pages). Numbers in the comparison table come from the full papers for the seven chips of the paper's
Table I (read 5 Dec 2026, decision P44) and from each paper's own abstract for the other two (Chen et al., Huang et al.;
read through OpenAlex), not from secondary sources; where a source does not state a value the cell says so. BibTeX: `docs/related_work.bib`.
The LUT-network line (LogicNets, PolyLUT, NeuraLUT, TreeLUT, DWN) is in the paper's related-work section.

## 1. Reliability, self-test and fault tolerance of neural-network hardware

**Surveys.** Torres-Huitzil and Girau review fault and error tolerance in neural networks [TorresHuitzil2017].
Mittal surveys reliability modelling and improvement for DNN algorithms and accelerators [Mittal2020]. Ibrahim et al.
review soft errors in DNN accelerators [Ibrahim2020]. Ahmadilivani et al. give a systematic literature review of
hardware reliability assessment methods for DNNs [Ahmadilivani2024].

**Resilience analysis by fault injection.** Li et al. study how errors propagate in DNN accelerators and
applications [Li2017]. Reagen et al. present Ares, a framework that quantifies the resilience of DNNs to faults
[Reagen2018].

**Permanent faults and fault-aware mapping.** Zhang et al. analyse permanent faults in a systolic-array accelerator
and mitigate them [Zhang2018], and build fault-tolerant systolic-array accelerators [Zhang2019]. Hanif and Shafique
remap computations away from faulty units by saliency (SalvageDNN) [Hanif2020].

**In-field self-test of DNN accelerators.** Kundu et al. work toward functional safety of systolic-array accelerators
[Kundu2021] and give an overview of in-field testing of DNN accelerators [Kundu2022]. He et al. propose functional
in-field self-test for deep-learning accelerators [He2021], and Uezono et al. use it to meet automotive safety
requirements [Uezono2022].

**FPGA neural networks.** Libano et al. selectively harden neural networks on FPGAs against radiation-induced faults
[Libano2019]. Gambardella et al. make quantized neural-network accelerators error tolerant [Gambardella2019].

**Where SeizeLUT differs (for the paper).** The works above target multiply-accumulate datapaths (systolic arrays,
GPUs, dataflow accelerators) and estimate coverage or resilience by fault injection on samples of the fault space.
SeizeLUT's decision path is a small network of lookup tables and comparators, so its complete single-fault list can
be enumerated and simulated exactly: on the FPGA, 3,592 single faults of the truth tables, of which 2,890 can change
a decision, all 2,890 detected by the 255 stored vectors; in SKY130, 14,928 stuck-at faults of the netlist, of which
7,089 change a decision, all 7,089 detected by 126 stored windows (137 cycles; 6,989 of the 6,990 on the held-out
patients) and concurrently by duplication (`results/asic/`). That is a claim
about exhaustive coverage of a defined fault model, not about resilience of large accelerators, and the paper should
word it that way.

## 2. Seizure-detection chips: comparison table (full papers for the seven chips of Table I, abstracts for the other two)

| Work | Process | Area | Energy per classification | Other figures stated in the abstract | Self-test reported |
|---|---|---|---|---|---|
| Verma et al. 2010 [Verma2010] | 0.18 µm CMOS | 2.5 × 2.5 mm² (die) | 9 µJ per feature vector (one channel; classifier off chip) | 1 V supply, feature vectors at 0.5 Hz | no (full paper) |
| Yoo et al. 2013 [Yoo2013] | 0.18 µm CMOS | 25 mm² | 2.03 µJ/classification | 8 channels, 64 KB SRAM | no (full paper) |
| Chen et al. 2014 [Chen2014] | 0.18 µm CMOS | 13.47 mm² | not stated | 2.8 mW, detection accuracy > 92% within 0.8 s (rats) | not in the abstract |
| Bin Altaf et al. 2015 [BinAltaf2015] | 0.18 µm CMOS | 25 mm² | 2.73 µJ/classification (16 channels) | sensitivity 95.7%, specificity 98%, latency 1 s | no (full paper) |
| Shoaran et al. 2018 [Shoaran2018] | 65 nm | 540 × 1850 µm² | 41.2 nJ/class | gradient-boosted trees, iEEG | no (full paper) |
| O'Leary et al. 2018 [OLeary2018] | 130 nm CMOS | 2.55 × 1.3 mm² | 169 µJ/classification | sensitivity 97.7%, 0.185 false detections/h | no (full paper) |
| Huang et al. 2020 [Huang2020] | not stated | not stated | not stated | 1.9 mW, accuracy 96.6%, 0.28 false alarms/h, 0.71 s | not in the abstract |
| Chua et al. 2022, SOUL [Chua2022] | 28 nm | 0.1 mm² | 1.5 nJ/classification | sensitivity 97.5% / 97.9% at > 95% specificity | no (full paper; a scan chain feeds test data only to measure accuracy) |
| Shin et al. 2022, NeuralTree [Shin2022] | 65 nm CMOS | 0.014 mm²/channel | 0.227 µJ/class | 256 channels, sensitivity 95.6% / 94% | no (full paper) |
| **SeizeLUT (this work)** | SKY130 (130 nm), estimate | see `results/asic/summary_sky130.md`, section 6 | see `results/asic/summary_sky130.md`, section 6 | multimodal wearable recordings (SeizeIT2), training-fold settings | **yes: 126 stored windows detect all 7,089 gate-level decision-relevant faults (6,989 of 6,990 held out); duplication detects them concurrently** |

How to read it, and what the paper must say:

* The chips are fabricated silicon with measured numbers; SeizeLUT's numbers are pre-silicon estimates (post-synthesis
  now, post-layout after the laptop run). The table has to say so in its caption.
* "Energy per classification" is not defined the same way everywhere: some include the analog front end and feature
  extraction, some only the classifier; Verma et al. count energy per feature vector with the classifier off chip.
  SeizeLUT's figure covers the classifier and alarm logic only (features are computed by the front end, which is not
  in the SKY130 design). The paper compares like with like or states the difference in the same row.
* The accuracy figures come from different datasets (intracranial EEG, scalp EEG, rats, eye blinks) and different
  metrics, so they are not comparable to SeizeIT2 wearable results; the paper should not rank by them.
* "Self-test reported": for the seven chips of Table I the full papers were read (decision P44); none reports a
  self-test of the classifier or a check for faults in its hardware, and SOUL's built-in scan chain only feeds test
  data and reads out the classifier output to measure accuracy. For Chen et al. and Huang et al. only the abstracts
  were read, so the cell says only that the abstract does not mention one. The paper says that a chip "does not
  report a self-test", never that it has none.
* Zhu, Shin and Shoaran review closed-loop neural prostheses with on-chip classifiers and propose an energy-area
  figure of merit [Zhu2021]; use it if the paper needs one combined metric.

## 3. Search of 3 December 2026 for the TVLSI rewrite (decision P36)

Asked by the author: FPGA BIST (Stroud, Abramovici), fault tolerance of WiSARD-type weightless networks, Wunderlich's
work on test patterns, and recent work on faults in LUT networks; also a published SKY130 ROM density and the
safety-standard terms. Tools: a web search engine, then the Crossref REST API (`api.crossref.org/works`) for every DOI
and the arXiv API for the preprint. Every entry below was matched on title, authors, venue and pages against its
Crossref (or arXiv) record; BibTeX in `paper/tvlsi/refs.bib`. Only abstracts and indexed metadata were read, so the
paper cites these works for what their titles and abstracts state, nothing more.

Search terms, in the order used:

1. `Abramovici Stroud BIST-based test and diagnosis of FPGA logic blocks IEEE Transactions VLSI`
2. `WiSARD weightless neural network fault tolerance hardware faults`
3. `fault injection LUT-based neural network FPGA LogicNets reliability soft errors 2024`
4. `Wunderlich self test using unequiprobable random patterns weighted random pattern testing`
5. `arxiv 2603.22770 Boolean lookups accuracy resilience hardware fault tolerance weightless LUT networks`
6. `OpenRAM ROM compiler sky130 area density bit`
7. `"diagnostic test interval" ISO 26262 definition "single fault condition" IEC 60601-1 definition`
8. `differentiable weightless neural network fault tolerance bit flips LUT FPGA DWN robustness`
9. `IEC 60601-1 "single fault condition" definition medical electrical equipment`
10. `Ankhdjet open-source compiler mask-programmed ternary compute-in-ROM open PDK sky130 bit density`
11. `Stroud Konala Chen Abramovici built-in self-test of logic blocks in FPGAs finally a free lunch VLSI Test Symposium 1996`
12. Crossref bibliographic queries: `BIST-based test and diagnosis of FPGA logic blocks`, `Built-in self-test of logic
    blocks in FPGAs Stroud Konala Chen Abramovici 1996`, `Self test using unequiprobable random patterns`, `On computing
    optimized input probabilities for random tests Wunderlich`, `Dendrite-inspired computing to improve resilience of
    neural networks to faults in emerging memory technologies`, `Which concurrent error detection scheme to choose
    Mitra McCluskey`, `Microprocessor software-based self-testing Psarakis Gizopoulos`.

What was found and is cited:

| Key | Work | Why it is cited |
|---|---|---|
| Stroud1996 | Stroud, Konala, Chen, Abramovici, VTS 1996, doi 10.1109/VTEST.1996.510883 | BIST of FPGA logic blocks by reconfiguring the fabric into pattern generators and response analysers |
| Abramovici2001 | Abramovici, Stroud, IEEE TVLSI 9(1):159-172, 2001, doi 10.1109/92.920830 | BIST-based test and diagnosis of FPGA logic blocks |
| Abramovici2004 | Abramovici, Stroud, Emmert, IEEE TVLSI 12(12):1284-1294, 2004, doi 10.1109/TVLSI.2004.837989 | online (roving) BIST of FPGA logic blocks |
| Wunderlich1987 | Wunderlich, DAC 1987, pp. 392-398, doi 10.1145/37888.37947 | optimised (weighted) input probabilities for random tests |
| Wunderlich1988 | Wunderlich, ITC 1988, pp. 236-244, doi 10.1109/TEST.1988.207808 | multiple weight distributions for random-pattern-resistant faults |
| Kochte2009 | Kochte, Zoellin, Wunderlich, ETS 2009, pp. 53-58, doi 10.1109/ETS.2009.26 | concurrent self-test with low test latency |
| Li2008CASP | Li, Makar, Mitra, DATE 2008, pp. 885-890, doi 10.1109/DATE.2008.4484786 | in-field self-test with stored test patterns |
| Mitra2000 | Mitra, McCluskey, ITC 2000, pp. 985-994, doi 10.1109/TEST.2000.894311 | choosing among concurrent error detection schemes (duplication among them) |
| Psarakis2010 | Psarakis, Gizopoulos, Sanchez, Sonza Reorda, IEEE D&T 27(3):4-19, 2010, doi 10.1109/MDT.2010.5 | functional (software-based) self-test from application-level stimuli |
| John2023 | John et al., ICRC 2023, pp. 1-5, doi 10.1109/ICRC60800.2023.10386729 | fault injection in weightless neural networks; resilience of their accuracy |
| Bacellar2026 | Bacellar et al., arXiv:2603.22770 (v2, 2 Jul 2026), preprint | resilience of logic and LUT networks to parameter bit flips (accuracy under random flips) |
| IEC60601 | IEC 60601-1:2005+AMD1:2012+AMD2:2020 | "single fault condition" of medical electrical equipment |
| ISO26262 | ISO 26262-1:2018 | "diagnostic test interval" |

Not found or not used:

* Wunderlich, "Self test using unequiprobable random patterns", FTCS-17 (1987): found as a PDF on the author's
  institute site, but Crossref has no record of it, so the DAC 1987 and ITC 1988 papers above are cited instead.
* Stroud et al., VTS 1996: Crossref gives no page numbers, so the entry has none.
* A 2024 paper that injects faults into LogicNets-, PolyLUT- or DWN-type networks: none found with these terms. The
  nearest are the weightless-network study (John2023) and the 2026 preprint (Bacellar2026); both measure accuracy under
  random faults, not the effect of each single fault on each decision, and neither tests the hardware.
* WiSARD fault tolerance: besides John2023, a 2019 UFRJ master's dissertation on bit flips in WiSARD was found
  (www.pesc.coppe.ufrj.br, publication 2909); a dissertation is not cited.
* **SKY130 ROM density.** No published bit density of a SKY130 ROM macro was found. OpenRAM reports SRAM (not ROM)
  densities for SKY130, and the open compute-in-ROM compiler found (Ankhdjet, arXiv:2608.26206) gives no density in
  the excerpts read. The sentence "a ROM macro would be smaller" is therefore removed from the paper (the stored
  windows of the 255-window design take 44,176 µm², about 0.44 µm² per stored bit, as synthesised logic).
* **Standards.** The definitions were read in secondary sources only: IEC 60601-1 defines a single fault condition as
  a "condition in which a single means for reducing a RISK is defective or a single abnormal condition is present"
  (quoted from the arXiv paper 2103.06815 and the Intertek note on clause 4.7); ISO 26262 defines the diagnostic test
  interval as the time between executions of the online diagnostic tests of a safety mechanism (Semiengineering
  glossary). The paper uses one sentence and cites the standards; **the author should check both definitions in the
  standards themselves (NITW library) before submission.**
