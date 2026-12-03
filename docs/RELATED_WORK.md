# Related work: self-test and fault tolerance of neural-network hardware, and seizure-detection chips

Every reference below was checked on 2 Dec 2026 against its DOI record in Crossref (title, authors, venue, year,
volume and pages). Numbers in the comparison table are quoted from each paper's own abstract (read through OpenAlex),
not from secondary sources; where an abstract does not state a value the cell says so. BibTeX: `docs/related_work.bib`.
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
be enumerated and simulated exactly: 3,592 single faults, of which 2,890 can change a decision, all 2,890 detected by
the 255 stored vectors (and, in the logic-BIST variant, by on-chip generated vectors; `results/asic/`). That is a claim
about exhaustive coverage of a defined fault model, not about resilience of large accelerators, and the paper should
word it that way.

## 2. Seizure-detection chips: comparison table (values from the authors' abstracts)

| Work | Process | Area | Energy per classification | Other figures stated in the abstract | Self-test in the abstract |
|---|---|---|---|---|---|
| Verma et al. 2010 [Verma2010] | not stated | not stated | 9 µJ per feature vector (one channel; classifier off chip) | 1 V supply, feature vectors at 0.5 Hz | no |
| Yoo et al. 2013 [Yoo2013] | 0.18 µm CMOS | 25 mm² | 2.03 µJ/classification | 8 channels, 64 KB SRAM | no |
| Chen et al. 2014 [Chen2014] | 0.18 µm CMOS | 13.47 mm² | not stated | 2.8 mW, detection accuracy > 92% within 0.8 s (rats) | no |
| Bin Altaf et al. 2015 [BinAltaf2015] | 0.18 µm CMOS | 25 mm² | 2.73 µJ/classification (16 channels) | sensitivity 95.7%, specificity 98%, latency 1 s | no |
| Shoaran et al. 2018 [Shoaran2018] | 65 nm | 540 × 1850 µm² | 41.2 nJ/class | gradient-boosted trees, iEEG | no |
| O'Leary et al. 2018 [OLeary2018] | 130 nm CMOS | not stated | 169 µJ/classification | sensitivity 97.7%, 0.185 false detections/h | no |
| Huang et al. 2020 [Huang2020] | not stated | not stated | not stated | 1.9 mW, accuracy 96.6%, 0.28 false alarms/h, 0.71 s | no |
| Chua et al. 2022, SOUL [Chua2022] | 28 nm | 0.1 mm² | 1.5 nJ/classification | sensitivity 97.5% / 97.9% at > 95% specificity | no |
| Shin et al. 2022, NeuralTree [Shin2022] | 65 nm CMOS | 0.014 mm²/channel | 0.227 µJ/class | 256 channels, sensitivity 95.6% / 94% | no |
| **SeizeLUT (this work)** | SKY130 (130 nm), estimate | see `results/asic/summary_sky130.md` | see `results/asic/summary_sky130.md` | multimodal wearable recordings (SeizeIT2), training-fold settings | **yes, 100% of 2,890 decision-relevant faults** |

How to read it, and what the paper must say:

* The chips are fabricated silicon with measured numbers; SeizeLUT's numbers are pre-silicon estimates (post-synthesis
  now, post-layout after the laptop run). The table has to say so in its caption.
* "Energy per classification" is not defined the same way everywhere: some include the analog front end and feature
  extraction, some only the classifier; Verma et al. count energy per feature vector with the classifier off chip.
  SeizeLUT's figure covers the classifier and alarm logic only (features are computed by the front end, which is not
  in the SKY130 design). The paper compares like with like or states the difference in the same row.
* The accuracy figures come from different datasets (intracranial EEG, scalp EEG, rats, eye blinks) and different
  metrics, so they are not comparable to SeizeIT2 wearable results; the paper should not rank by them.
* "Self-test in the abstract: no" means only that the abstract does not mention one. The author is obtaining the full
  papers through the NITW library. Until each one is checked, the paper says that a chip "does not report a
  self-test" (and, while only the abstract has been read, that its abstract does not), never that it has none.
* Zhu, Shin and Shoaran review closed-loop neural prostheses with on-chip classifiers and propose an energy-area
  figure of merit [Zhu2021]; use it if the paper needs one combined metric.
