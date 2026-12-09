# Related work notes (v5 framing, Task B-2, 2026-11-24)

Working notes for `overleaf/references.bib` and the Related Work section (about 0.7 page) of the v5 paper, "Testing the Scene Checker: Seeded Faults, Observed Faults and Rebuild Stability for LLM-Specified Construction Robot Simulations". The paper does not evaluate scene generation; it tests the rule-based checker: RQ1 seeded faults (mutation testing by layer and fault class), RQ2 why real faults in generated scenes passed (fault census), RQ3 verdict stability when the same scene is rebuilt.

Rules for this file:

- Every entry below was read in the original: a full text (PDF or HTML) in `/mnt/cold/scenelab-isarc27/lane-b/lit-fulltext/` (sha256 in its `SHA256SUMS`), or, for the two ISO standards, the iso.org catalogue page with the scope text. "Read" names the parts actually read. Entries kept from v4 were read in full in WP13 (notes in `/mnt/cold/scenelab-isarc27/lane-b/wp13/notes/<key>.md`, with page numbers); for them this file gives the sections that support the proposed sentence.
- Page numbers are those of the file read. Where the file is a preprint or author version and not the version of record, this is said; numbers from such files are not quoted in the paper.
- Each entry gives one proposed sentence for the Related Work. The sentences only state what the cited work reports; sentences about this paper are marked "(ours)".
- Bibliographic data (authors, title, venue, year, volume, pages, DOI) were checked against Crossref on 2026-11-24 for the new entries, and against the proceedings pages (ICLR, PMLR) for entries without DOI.
- Priority: **core** = needed for the 0.7-page section; **optional** = usable if space allows; **old** = kept in the bib, not recommended for v5.

## 1. Simulation-based testing and falsification of autonomous systems

**`corso2021blackbox`** (core, existing). Corso, Moss, Koren, et al., "A Survey of Algorithms for Black-Box Safety Validation of Cyber-Physical Systems", Journal of Artificial Intelligence Research 72, 377-428, 2021. Read: Sections 1-3 and 9-11 sentence by sentence, Sections 4-8 skimmed (WP13 note). The assumption is stated on p. 380.
Proposed sentence: "Black-box safety validation searches for disturbances that make a cyber-physical system violate a safety property, assuming that `the environment and the system are fixed'~\citep{corso2021blackbox}."

**`riedmaier2020scenario`** (core, existing). Riedmaier, Ponn, Ludwig, et al., "Survey on Scenario-Based Safety Assessment of Automated Vehicles", IEEE Access 8, 87456-87477, 2020. Read: Sections I-IX in full (WP13 note); logical and concrete scenarios p. 87457, gap 6 on model validation p. 87471.
Proposed sentence: "Scenario-based assessment samples concrete scenarios from logical ones, and its survey finds that almost no work validates the simulation models on which the verdicts rest~\citep{riedmaier2020scenario}."

**`fremont2019scenic`** (core). Fremont, Dreossi, Ghosh, et al., "Scenic: A Language for Scenario Specification and Scene Generation", PLDI 2019, ACM, 63-78. Read: arXiv:1809.09310v2 (extended version), main text Sections 1-8 in full, Appendices B.3 and D (WP13 note). The default requirements (objects inside the workspace, not intersecting, visible) and rejection sampling are on pp. 6 and 10. Appendix D (manual filtering of misplaced cars) is in the arXiv appendix only and is not cited.
Proposed sentence: "Scenic describes a scenario as a distribution over scenes whose hard constraints are enforced by rejection sampling on the scene description~\citep{fremont2019scenic}; whether the simulator then builds the scene that was described is outside the language."

**`dreossi2019verifai`** (optional). Dreossi, Fremont, Ghosh, et al., "VerifAI: A Toolkit for the Formal Design and Analysis of Artificial Intelligence-Based Systems", Computer Aided Verification (CAV 2019), LNCS, Springer, 432-442. Read: arXiv:1902.04245v2, Sections 1-4 in full (WP13 note). The arXiv title lacks the word "Formal"; the bib uses the title of record (Crossref). Black-box simulator p. 2, monitors and error tables p. 5.
Proposed sentence: "VerifAI treats the simulator as a black box and searches environment parameters for counterexamples to a specification monitored on simulation traces~\citep{dreossi2019verifai}."

**`huck2020simbased`** (core). Huck, Ledermann, Kr\"oger, "Simulation-based Testing for Early Safety-Validation of Robot Systems", 2020 IEEE Symposium on Product Compliance Engineering (SPCE Portland), 1-6. Read: arXiv:2011.10294v1, Sections I-VII in full (WP13 note). Seeded design flaws p. 4, Table II-III p. 5, determinism assumption p. 2.
Proposed sentence: "Huck et al. seed three safety design flaws into a simulated human-robot cell and report how often stress testing finds each~\citep{huck2020simbased}; the seeded faults there test the cell, whereas ours test the checker (ours)."

**`zhang2024chatscene`** (core, existing). Zhang, Xu, Li, "ChatScene: Knowledge-Enabled Safety-Critical Scenario Generation for Autonomous Vehicles", CVPR 2024, 15459-15469. Read: arXiv:2405.14062v1, Sections 1-5 and Appendices A-C in full (WP13 note). Selection by collision p. 7; manual correction of snippets when the retrieval library is built pp. 5, 12.
Proposed sentence: "An LLM can write such scenarios as Scenic code, and the generated scenes are kept when they lead to a collision; whether a scene matches its text description is not checked at evaluation~\citep{zhang2024chatscene}."

## 2. The test oracle problem

**`barr2015oracle`** (core, new). Barr, Harman, McMinn, Shahbaz, Yoo, "The Oracle Problem in Software Testing: A Survey", IEEE Transactions on Software Engineering 41(5), 507-525, 2015. Read: full text of record (UCL Discovery copy, CC BY 3.0): Section 1 in full, Section 2 (definitions, 2.3 soundness and completeness against a ground truth, p. 509), Section 5.2 (metamorphic relations, including relations for non-deterministic systems, pp. 515-516), Section 8 headings; Sections 4, 6, 7 skimmed.
Proposed sentence: "A test oracle decides whether the observed behaviour of the system under test is correct; where no full specification exists, partial oracles are specified, derived, for example from metamorphic relations, or left to humans, and their soundness and completeness are defined against a ground truth that is in general unknown~\citep{barr2015oracle}. Our checker is such a partial, specified oracle, and RQ1 and RQ2 estimate its completeness on seeded and on observed faults (ours)."

## 3. Mutation testing, mutant validity and metamorphic testing

**`jia2011mutation`** (core, existing). Jia, Harman, "An Analysis and Survey of the Development of Mutation Testing", IEEE Transactions on Software Engineering 37(5), 649-678, 2011. Read: Sections 1-10 in full (WP13 note). Mutation score p. 652, competent programmer hypothesis and coupling effect pp. 650-651.
Proposed sentence: "Mutation testing measures a test suite by the share of seeded faults (mutants) it detects, and rests on the competent-programmer hypothesis and the coupling effect, that is, on mutants standing in for real faults~\citep{jia2011mutation}."

**`just2014mutants`** (core, new). Just, Jalali, Inozemtseva, Ernst, Holmes, Fraser, "Are Mutants a Valid Substitute for Real Faults in Software Testing?", FSE 2014, ACM, 654-665. Read: author copy (homes.cs.washington.edu/~rjust), Abstract, Section 1 (contributions), Section 3.2 (RQ2, Table 4, Figures 6-7: faults not coupled to mutants), Section 5 (Conclusion).
Proposed sentence: "On 357 real Java faults, mutant detection correlated with real-fault detection, but 27\% of the real faults were not coupled to mutants of the commonly used operators and 17\% to no mutant at all, mostly faults that needed an algorithm to be changed~\citep{just2014mutants}."

**`papadakis2018mutants`** (core, new). Papadakis, Shin, Yoo, Bae, "Are Mutation Scores Correlated with Real Fault Detection? A Large Scale Empirical Study on the Relationship Between Mutants and Real Faults", ICSE 2018, ACM, 537-548. Read: author copy (coinse.github.io), Abstract, Section 1, Section 7 (Conclusions) and the threats paragraph before it.
Proposed sentence: "Once test-suite size is controlled, the correlation between mutation score and real-fault detection is weak, because most mutants behave unlike the studied real faults and inflate the score~\citep{papadakis2018mutants}; this is the reason our RQ2 counts the observed faults instead of reading the mutation score as sensitivity to them (ours)."

**`segura2016metamorphic`** (core, new). Segura, Fraser, S\'anchez, Ruiz-Cort\'es, "A Survey on Metamorphic Testing", IEEE Transactions on Software Engineering 42(9), 805-824, 2016. Read: accepted version (White Rose eprints 110335), Section 1 in full, Section 5.1.4 (simulation and modelling), Section 6.3 (types of faults: artificial vs real) and 6.5.1 (mutation score).
Proposed sentence: "Metamorphic testing alleviates the oracle problem by checking a relation between the outputs of related executions instead of each output, and most of its evaluations use artificial faults (mutants) rather than real bugs~\citep{segura2016metamorphic}."

**`chen2018metamorphic`** (optional, new). Chen, Kuo, Liu, Poon, Towey, Tse, Zhou, "Metamorphic Testing: A Review of Challenges and Opportunities", ACM Computing Surveys 51(1), 4:1-4:27, 2018. Read: author version from the University of Wollongong repository (ro.uow.edu.au/eispapers1/975, via figshare), Abstract and Section 1 in full. The page numbers of the file are not those of record.
Proposed sentence: "A metamorphic relation is a necessary property of the target function over multiple inputs and their outputs, and serves both to generate follow-up tests and to verify their results~\citep{chen2018metamorphic}; RQ3 uses one such relation, that rebuilding the same scene, with objects listed in another order, must not change the verdict (ours)."

## 4. Flaky tests and non-determinism in simulation-based testing

**`luo2014flaky`** (core, new). Luo, Hariri, Eloussi, Marinov, "An Empirical Analysis of Flaky Tests", FSE 2014, ACM, 643-653. Read: author copy (mir.cs.illinois.edu), Abstract, Section 1, Table 1 (findings F.1-F.11), Section 3 root-cause categories (including "Unordered Collections" and "Floating Point Operations") and the matching fix paragraphs in Section 5.
Proposed sentence: "Flaky tests pass or fail non-deterministically for the same code; besides asynchronous waits, concurrency and test-order dependency, their root causes include code that assumes a fixed iteration order of an unordered collection~\citep{luo2014flaky}."
Caution (B-2 review): unordered collections is a rare cause in this study (1 of the 161 classified commits, Table 2); do not suggest it is common.

**`parry2022flaky`** (core, new). Parry, Kapfhammer, Hilton, McMinn, "A Survey of Flaky Tests", ACM Transactions on Software Engineering and Methodology 31(1), 17:1-17:74, 2022 (online 2021). Read: accepted version (White Rose eprints 230095), Abstract, Section 1, Section 3.1 and Table 4 (cause categories).
Proposed sentence: "Flakiness threatens any method that assumes a test outcome depends only on the code it covers, and order-dependent tests are deterministic apart from their dependence on execution order~\citep{parry2022flaky}."

**`amini2024flakysim`** (core, new). Amini, Naseri, Nejati, "Evaluating the Impact of Flaky Simulators on Testing Autonomous Driving Systems", Empirical Software Engineering 29(2), 47, 2024. Read: arXiv:2311.18768v1 (submitted version; the version of record was not obtained), Abstract, Section 1 (with the summary of RQ1-RQ2), Section 5 (Discussion) opening, Section 7 (Conclusion). Percentages are from the preprint and are not quoted in the paper.
Proposed sentence: "Re-running the same test inputs of autonomous driving systems in CARLA and BeamNG changed the fitness values of many tests and, for some, the pass/fail verdict, and the authors list simulator bugs, timing and physics-model uncertainty as possible causes without identifying them~\citep{amini2024flakysim}."

**`afzal2021simtesting`** (core, existing key, now the ICST version). Afzal, Katz, Le Goues, Timperley, "Simulation for Robotics Test Automation: Developer Perspectives", ICST 2021, 263-274. Read: ICST author copy (clairelegoues.com, saved as `afzal2021simtesting-icst.pdf`), Abstract, Section I, the "Reproducibility" and "Scenario and environment construction" challenges (Section IV, RQ2). The earlier arXiv version (`afzal2021simtesting.pdf`, arXiv:2004.07368v1, different title) was read in WP13; the bib now cites the ICST version.
Proposed sentence: "Robotics developers report that simulation results are hard to repeat, and the authors argue that non-deterministic tests can lead to false conclusions~\citep{afzal2021simtesting}."

**`timperley2018crashing`** (optional, new). Timperley, Afzal, Katz, Hernandez, Le Goues, "Crashing Simulated Planes is Cheap: Can Simulation Detect Robotics Bugs Early?", ICST 2018, 331-342. Read: author copy (clairelegoues.com), Abstract, Section I, Section IV.A-B (bug characteristics, questions 1-2), Section VIII conclusion paragraph.
Proposed sentence: "A study of 228 fixed ArduPilot bugs found that only 10 needed physical hardware to be triggered or observed, so most could be reproduced in software-in-the-loop simulation~\citep{timperley2018crashing}; like our census, it classifies real faults by what would be needed to detect them (ours)."

## 5. Construction robot simulation and digital twins (with construction VR and safety)

**`kim2022bimworld`** (core, existing). Kim, Peavy, "BIM-based semantic building world modeling for robot task planning and execution in built environments", Automation in Construction 138, 104247, 2022. Read: Sections 1-6 in full (WP13 note). IFC-to-URDF conversion Section 4.2; limitation p. 10.
Proposed sentence: "BIM models are converted into robot simulation worlds (IFC to URDF for ROS and Gazebo), and the converted world is not checked against the model~\citep{kim2022bimworld}."

**`ye2026digitaltwin`** (core, new). Ye, Liu, K\"onig, "Digital Twin Framework for Humanoid Robotics in Construction: A Conceptual Approach for Scene and Task Simulation", Proc. 43rd ISARC, IAARC, 438-445, 2026. Read: full text (IAARC, 8 pages): Abstract, Section 3 (IFC-to-Scene converter, digital humanoid, task module), Section 4 (scenario demonstration), Section 5 (conclusion and limitations).
Proposed sentence: "A digital-twin framework for construction humanoids converts IFC models into MuJoCo scenes and evaluates balance, collision events and perception coverage in simulation before execution on the robot, but reports no quantitative evaluation~\citep{ye2026digitaltwin}."

**`schuster2023constructionmachinery`** (core). Schuster, Hagmanns, Sonji, et al., "Synthetic data generation for the continuous development and testing of autonomous construction machinery", at -- Automatisierungstechnik 71(11), 953-968, 2023. Read: Sections 1-5 in full (WP13 note); ISO 17757 and SOTIF as sources of safety requirements p. 957; expert assessment of realism p. 959; loop not yet closed p. 965.
Proposed sentence: "For an autonomous excavator, test scenes are derived from expert-elicited requirements, with perception safety requirements identified from ISO 17757 and SOTIF, and the realism of the environment models is to be assessed by experts, which the paper proposes but does not report~\citep{schuster2023constructionmachinery}."

**`madubuike2022dtreview`** (core, new). Madubuike, Anumba, Khallaf, "A review of digital twin applications in construction", Journal of Information Technology in Construction 27, 145-172, 2022. Read: full text (ITcon, open access, CC BY 4.0): Abstract, Section 1, Section 2 (definitions), Section 5.2 (limitations), Section 7 (conclusions); the industry-comparison sections skimmed.
Proposed sentence: "In construction, a digital twin is defined by real-time, bi-directional coordination between a physical asset and its virtual model~\citep{madubuike2022dtreview}; our scenes have no physical counterpart and serve as test fixtures (ours)."

**`soltani2016synthetic`** (optional, existing). Soltani, Zhu, Hammad, "Automated annotation for visual recognition of construction resources using synthetic images", Automation in Construction 62, 14-23, 2016. Read: full text (WP13 note); manual label check of 765 images.
Proposed sentence: "Rendered construction scenes are also used as training images, where the labels, not the scene geometry, were checked~\citep{soltani2016synthetic}."

**`speiser2024virtualsafecon`** (core, existing). Speiser, Teizer, "Formalizing virtual construction safety training: a schematic data framework enabling real-world hazard simulations using BIM and location tracking", ITcon 29, 980-1004, 2024. Read: full text (WP13 note); Section 7.2, p. 995.
Proposed sentence: "Closest to a scene check in construction, a BIM- and tracking-based training schema inspects one exported session and reports that hazard zones were instantiated correctly~\citep{speiser2024virtualsafecon}."

**`li2018critical`** (optional, existing). Li, Yi, Chi, et al., "A critical review of virtual and augmented reality (VR/AR) applications in construction safety", Automation in Construction 86, 150-162, 2018. Read: full text (WP13 note); evaluation layer of the classification.
Proposed sentence: "Reviews of VR and AR for construction safety evaluate such systems by their effect on people (effectiveness, usability, presence), not by the correctness of the scenes~\citep{li2018critical}."

**`eiris2020desktop`** (optional, existing). Eiris, Gheisari, Esmaeili, "Desktop-based safety training using 360-degree panorama and static virtual reality techniques: A comparative experimental study", Automation in Construction 109, 102969, 2020. Read: full text (WP13 note); modelling effort p. 12 (printed page): "two modelers spent approximately 35 h replicating the hazard scenarios".
Proposed sentence: "Hazard scenes are costly to build by hand; one desktop hazard-recognition study reports about 35 modelling hours~\citep{eiris2020desktop}."

**`sacks2013vrtraining`** (optional, existing). Sacks, Perlman, Barak, "Construction safety training using immersive virtual reality", Construction Management and Economics 31(9), 1005-1017, 2013. Read: full text (WP13 note); pp. 1011-1012.
Proposed sentence: "An immersive training system replaced engine physics with scripted motion where the engine behaved unrealistically~\citep{sacks2013vrtraining}."

**`xu2026safetystandards`** (optional, existing). Xu, Cheung, Ng, et al., "Analysing Construction Robotics Safety Standards for Safety Modelling and Simulation", Proc. 43rd ISARC, IAARC, 810-817, 2026. Read: full text (WP13 note); Principle 6, p. 815.
Proposed sentence: "An analysis of Japanese, UK and ISO standards for construction robotics finds that the ISO standards bring environmental variability into risk assessment without prescribing validation procedures~\citep{xu2026safetystandards}."

**`teizer2010proximity`** (old). Teizer, Allread, Fullerton, et al., "Autonomous pro-active real-time construction worker and equipment operator proximity safety alert system", Automation in Construction 19(5), 630-640, 2010. Read: full text (WP13 note). Not needed in v5 (field trial of proximity alarms; no tie to checker testing). Recommend not citing.

## 6. LLM-generated simulation scenes and how they are checked

**`yang2024holodeck`** (core, existing). Yang, Sun, Weihs, et al., "Holodeck: Language Guided Generation of 3D Embodied AI Environments", CVPR 2024, 16277-16287. Read: full text and supplement (WP13 note); constraint solver p. 5, supplement p. 13.
Proposed sentence: "Holodeck enforces layout constraints during generation and leaves out objects that violate them~\citep{yang2024holodeck}."

**`wang2023gensim`** (core, existing). Wang, Ling, Yuan, et al., "GenSim: Generating Robotic Simulation Tasks via Large Language Models", ICLR 2024, 4890-4924 (proceedings.iclr.cc). Read: full text (WP13 note); filters and the misalignment sentence p. 6.
Proposed sentence: "GenSim filters generated tasks by syntax, execution and an expert demonstration that must succeed, and its authors note that an instruction that disagrees with the implemented task is not caught~\citep{wang2023gensim}."

**`wang2023robogen`** (core, existing). Wang, Xian, Chen, et al., "RoboGen: Towards Unleashing Infinite Data for Automated Robot Learning via Generative Simulation", ICML 2024, PMLR 235, 51936-51983. Read: full text (WP13 note); Section 4 and Appendix B.3.
Proposed sentence: "RoboGen's generated tasks were inspected by hand after generation, which found scene errors~\citep{wang2023robogen}."

**`delatorre2024llmr`** (optional). De La Torre, Fang, Huang, et al., "LLMR: Real-time Prompting of Interactive Worlds using Large Language Models", CHI 2024, ACM, 1-22 (Crossref; the PDF's ACM reference says 46 pages including appendices). Read: arXiv:2309.12276v3 with CHI header, Sections 1-11 in full (WP13 note); p. 13.
Proposed sentence: "LLMR counts a generated Unity world as failed only when its code raises a compile or run-time error~\citep{delatorre2024llmr}."

**`yang2024physcene`** (core). Yang, Jia, Zhi, Huang, "PhyScene: Physically Interactable 3D Scene Synthesis for Embodied AI", CVPR 2024, 16262-16272. Read: arXiv:2404.09465v2, Sections 1-5 and supplement A-H (WP13 note); metrics p. 6, supplement B.1. Not an LLM method (diffusion model); cited for its scene metrics.
Proposed sentence: "Generated layouts are scored by static geometric metrics such as object collision, reachability and walkable area~\citep{yang2024physcene,tam2026sceneeval}."

**`tam2026sceneeval`** (core, existing). Tam, Pun, Wang, et al., "SceneEval: Evaluating Semantic Coherence in Text-Conditioned 3D Indoor Scene Synthesis", WACV 2026, 7355-7365. Read: full text and appendices (WP13 note); human agreement p. 6, static checks throughout.
Proposed sentence: "SceneEval reports agreement of its checks with human annotators on explicit requirements, and, like PhyScene, it scores the static layout without running the scene in a physics engine~\citep{tam2026sceneeval}."

**`wu2026xrautogen`** (core, existing). Wu, Lee, Mei, et al., "An Automated Content Generation Framework in Extended Reality Based Safety Training in Construction", Proc. 43rd ISARC, IAARC, 295-302, 2026. Read: full text (WP13 note); p. 300.
Proposed sentence: "For construction safety training, an LLM-based XR framework proposes, but does not yet implement or evaluate, regulatory checks on generated layouts~\citep{wu2026xrautogen}."

## 7. Standards (positioning only)

Read on the iso.org catalogue page (the Abstract, which is the scope text, and "General information"). `www.iso.org` refused automated access; the same catalogue page was read at `committee.iso.org/standard/<id>.html` and saved as HTML. The Online Browsing Platform preview could not be opened (same block), so nothing beyond the catalogue scope was read. Neither standard is used for numbers.

**`iso17757`** (core, new). ISO 17757:2019 "Earth-moving machinery and mining --- Autonomous and semi-autonomous machine system safety", edition 2, published 2019-07, ISO/TC 127/SC 2, 47 pages; confirmed in the 2024 systematic review (stage 90.93); replaces ISO 17757:2017. URL https://www.iso.org/standard/76126.html. Read: catalogue page (Abstract and General information), saved as `iso17757.html`.
Scope (paraphrase of the page): safety requirements for autonomous and semi-autonomous machines (ASAM) used in earth-moving and mining operations and their systems (ASAMS), covering the machines and their associated systems and infrastructure, hardware and software, over the life cycle; applicable to autonomous and semi-autonomous versions of the earth-moving machinery defined in ISO 6165 and of mobile mining machines; not to remote control (ISO 15817).
Proposed sentence: "Autonomous earth-moving machines and their systems, including the site infrastructure, are governed by ISO 17757:2019~\citep{iso17757}, and driverless industrial trucks and their operating zones by ISO 3691-4:2023~\citep{iso3691-4}; our haul-road and laydown-yard scenes fall within these scopes, but we take no thresholds from either standard (ours)."

**`iso3691-4`** (core, new). ISO 3691-4:2023 "Industrial trucks --- Safety requirements and verification --- Part 4: Driverless industrial trucks and their systems", edition 2, published 2023-06, ISO/TC 110/SC 2, 74 pages; stage 90.92 "to be revised" (ISO/DIS 3691-4 under development); replaces ISO 3691-4:2020. URL https://www.iso.org/standard/83545.html. Read: catalogue page (Abstract and General information), saved as `iso3691-4.html`.
Scope (paraphrase of the page): safety requirements and the means of their verification for driverless industrial trucks (for example automated guided vehicles and autonomous mobile robots) and their systems (control system, guidance means, power system); the preparation of the operating zone is specified in Annex A; not applicable to public roads, public zones, or trucks guided only by mechanical means.
Proposed sentence: shared with `iso17757` above.

## Draft Related Work (about 0.7 page; for the controller, not yet in main.tex)

```latex
\section{Related work}\label{sec:related}

\paragraph{Simulation-based testing.}
Safety validation of autonomous systems searches for disturbances that make a system violate a safety property, assuming that ``the environment and the system are fixed''~\citep{corso2021blackbox}; scenario-based assessment samples concrete scenarios from logical ones, and its survey finds almost no validation of the simulation models on which verdicts rest~\citep{riedmaier2020scenario}.
Scenario languages enforce constraints on the scene description~\citep{fremont2019scenic,dreossi2019verifai}, and LLM-written scenarios are kept when they cause a collision, without a check that the scene matches its text~\citep{zhang2024chatscene}.
Huck et al.\ seed safety design flaws into a simulated robot cell to test whether falsification finds them~\citep{huck2020simbased}; we seed faults to test the checker.

\paragraph{Oracles, mutants and real faults.}
A test oracle decides whether observed behaviour is correct; most are partial, and their completeness is defined against an unknown ground truth~\citep{barr2015oracle}.
Mutation testing scores a test suite by the seeded faults it detects~\citep{jia2011mutation}, but 27\% of real Java faults were not coupled to common mutants~\citep{just2014mutants}, and with suite size controlled the correlation between mutation score and real-fault detection is weak~\citep{papadakis2018mutants}.
Metamorphic relations check related executions instead of single outputs~\citep{segura2016metamorphic,chen2018metamorphic}; rebuild stability (RQ3) is one such relation.

\paragraph{Flaky tests and simulators.}
Flaky tests change outcome without a code change; causes include test-order dependence and assumed iteration order of unordered collections~\citep{luo2014flaky,parry2022flaky}.
Robotics developers name non-reproducible simulation as an obstacle to testing~\citep{afzal2021simtesting}, and re-running autonomous-driving tests in CARLA and BeamNG changed fitness values and some verdicts~\citep{amini2024flakysim}.

\paragraph{Construction simulation and generated scenes.}
BIM models are converted into Gazebo and MuJoCo worlds for construction robots, and neither work reports a check of the converted scene~\citep{kim2022bimworld,ye2026digitaltwin}; test scenes for an autonomous excavator are derived from expert-elicited requirements, with perception safety requirements identified from ISO 17757, and expert realism checks are proposed but not reported~\citep{schuster2023constructionmachinery}.
These are not digital twins in the sense of a bi-directional link to a physical asset~\citep{madubuike2022dtreview}.
Generated scenes are checked by constraints during generation~\citep{yang2024holodeck}, by syntax, execution and expert success~\citep{wang2023gensim}, by manual inspection~\citep{wang2023robogen}, or by static geometric metrics that do not run physics~\citep{yang2024physcene,tam2026sceneeval}; in construction, one schema inspects hazard-zone instantiation~\citep{speiser2024virtualsafecon} and one XR framework proposes regulatory checks~\citep{wu2026xrautogen}.
The closest standards for our vehicle tasks are ISO 17757 (autonomous and semi-autonomous earth-moving and mining machines) and ISO 3691-4 (driverless industrial trucks)~\citep{iso17757,iso3691-4}; we take no thresholds from them.
None of these works measures what such a checker misses on seeded and real faults, or whether its verdicts survive a rebuild.
```

This draft cites 29 entries: all "core" entries above plus the optional `dreossi2019verifai` and `chen2018metamorphic`. About 370 words of prose; the controller should measure it in the built PDF and cut the optional ones first.

## Not obtained (looked for, not used beyond what is stated)

- ISO Online Browsing Platform previews of ISO 17757:2019 and ISO 3691-4:2023 (blocked for automated access); only the catalogue scope was read.
- Version of record of `chen2018metamorphic` (ACM DL, blocked) and its Nottingham accepted manuscript (worktribe and eprints.nottingham blocked); the Wollongong author version was read instead.
- Version of record of `amini2024flakysim` (Springer, not open access); the arXiv v1 was read.
- Version of record of `dreossi2019verifai` (Springer LNCS); arXiv v2 read.
- `halder2021quadruped` (ISARC 2021; no full text at IAARC or in open repositories), carried over from v4.

## Old entries: keep in the bib, recommendation for v5

| Key | Recommendation | Reason |
|---|---|---|
| `osha2016focusfour` | drop from the text | The v5 paper tests the checker; it does not need a fatal-hazard statistic. If the introduction keeps a one-line motivation for falls and struck-by, this is the one to keep. |
| `osha1926fall` | drop from the text | Only needed if the slab-edge scene description cites the guardrail rule for a parameter; v5 takes no safety numbers from regulations. |
| `whs2011reg` | drop from the text | Served the v3/v4 safety-margin paragraph, which v5 does not have. |
| `cdm2015reg` | drop from the text | Same as `whs2011reg`. |
| `teizer2010proximity` | drop from the text | No tie to checker testing. |
| `eiris2020desktop`, `sacks2013vrtraining`, `li2018critical`, `soltani2016synthetic` | optional | Construction VR context; cut first if the section is over length. |
| `xu2026safetystandards`, `timperley2018crashing`, `delatorre2024llmr` | optional | Usable, but the draft does without them. |
| `dreossi2019verifai`, `chen2018metamorphic` | optional | In the draft; the first to cut if over length. |

## Removed from `references.bib` (B-3, 2026-11-24)

The text cites 30 entries; uncited entries are not kept in the bib (PM, 2026-11-24). Removed: `cdm2015reg`, `delatorre2024llmr`, `li2018critical`, `osha1926fall`, `osha2016focusfour`, `sacks2013vrtraining`, `soltani2016synthetic`, `teizer2010proximity`, `timperley2018crashing`, `whs2011reg`, `xu2026safetystandards`. Their notes above stay, so they can be restored if a sentence needs them; the full texts stay in the lit-fulltext folder.

## Removed from `references.bib` (R410 page budget, 2026-11-25)

The PM capped the list at 27 (R410 item 8): one entry was cut only where the same sentence keeps another citation for the claim, and each direction keeps at least one entry. Removed:

| Key | Sentence it supported | What still supports it |
|---|---|---|
| `chen2018metamorphic` | Metamorphic relations compare related executions instead of single outputs. | `segura2016metamorphic` |
| `parry2022flaky` | Flaky tests change outcome without a code change; causes include test-order dependence and an assumed iteration order of unordered collections. | `luo2014flaky`, which reports both causes (unordered collections as a rare category; see section 4 above). |
| `tam2026sceneeval` | Generated scenes are checked by static geometric metrics without physics. | `yang2024physcene` |

Their notes above stay; the full texts stay in the lit-fulltext folder.

## Page references for the paper's negative or limiting claims (R411, 2026-11-25)

| Key | Claim in the paper | Where in the original |
|---|---|---|
| `eiris2020desktop` | two modellers spent about 35 h on the hazard scenes | p. 12 (printed), Section 8 |
| `corso2021blackbox` | assumes a fixed environment | p. 380 |
| `riedmaier2020scenario` | almost no validation of the simulation models | p. 87471 (gap 6) |
| `zhang2024chatscene` | scenes kept when they cause a collision; no check at evaluation that the scene matches its text | p. 7 (arXiv 2405.14062v1) |
| `kim2022bimworld` | the converted world is not checked against the model | Section 4.2; limitation p. 10 |
| `ye2026digitaltwin` | no quantitative evaluation | Sections 4-5 |
| `schuster2023constructionmachinery` | ISO 17757 as a source of perception safety requirements; expert realism assessment proposed, not reported | pp. 957, 959 |

## Removed from `references.bib` (R412 page budget, 2026-11-25)

The PM capped the list at 25 (R412 item 6); each direction keeps at least one entry.

| Key | Sentence it supported | Change |
|---|---|---|
| `dreossi2019verifai` | Falsification tools search scene parameters. | The sentence now says only that a scenario language constrains the parameters of generated scenes (`fremont2019scenic`); the simulation-testing direction keeps `corso2021blackbox`, `riedmaier2020scenario`, `fremont2019scenic`, `zhang2024chatscene`, `huck2020simbased`. |
| `madubuike2022dtreview` | Our scenes are not digital twins in the sense of a bi-directional link to a physical asset. | Clause dropped; the construction direction keeps `kim2022bimworld`, `ye2026digitaltwin`, `schuster2023constructionmachinery` and the two ISO standards. |

## Added (R414, 2026-11-25)

**`jahangirova2016oracle`** (core, new; suggested by the cold review). Jahangirova, Clark, Harman, Tonella, "Test Oracle Assessment and Improvement", Proc. ISSTA 2016, ACM, 247-258, doi 10.1145/2931037.2931062 (pages and DOI from Crossref). Read: author version from UCL Discovery (discovery.ucl.ac.uk/1493269/1/main.pdf), abstract and Sections 1-2. Abstract: "Our technique combines test case generation to reveal false positives and mutation testing to reveal false negatives." Section 1 defines completeness (no false positives) and soundness (no false negatives) of an oracle.
Sentence in the paper: "an oracle can itself be assessed by generating tests that expose its false positives and mutants that expose its false negatives".
This brings the list to 26; the PM capped it at 25 in R412 and asked for this entry in R414.

DOI check (cold review, 2026-11-25): `ye2026digitaltwin` 10.22260/ISARC2026/0057 and `wu2026xrautogen` 10.22260/ISARC2026/0039 both resolve in Crossref (titles match; container "Proceedings of the 43rd International Symposium on Automation and Robotics in Construction") and doi.org redirects to the IAARC proceedings pages.

URL change (page budget, 2026-11-25): `wang2023gensim` now points to its ICLR 2024 OpenReview page, https://openreview.net/forum?id=OI3RoHoWAN (OpenReview API: title "GenSim: Generating Robotic Simulation Tasks via Large Language Models", venue "ICLR 2024 spotlight"), instead of the long proceedings.iclr.cc address; same paper.
