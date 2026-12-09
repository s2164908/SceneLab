# Stage 3 planning brief (verbatim from the user, 2026-10-15)

The SceneLab repo is currently at stage 2 (ongoing R&D), the UniGen repo is at git@github.com:yxwan123/UniGen.git with report at https://arxiv.org/abs/2509.26161. Our research question is:

"Read the following Nature papers:
- https://www.nature.com/articles/s41586-026-10265-5  (Towards end-to-end automation of AI research — The AI Scientist; Lu, Lu, ..., Clune; Nature 651:914–919, 25 Mar 2026)
- https://www.nature.com/articles/s41586-026-10644-y  (Accelerating scientific discovery with Co-Scientist; Gottweis, Weng, ..., Natarajan; Nature 655:487–496, 19 May 2026)
- https://www.nature.com/articles/s41586-026-10652-y  (A multi-agent system for automating scientific discovery — Robin; Ghareeb, Chang, ..., Rodriques; Nature 655:497–505, 19 May 2026)

Learn some inspirations from these papers, and think how we use multiple agents to add scenes, objects, and their properties. One possibility is to organize agents hierarchically to control different objects, while the other is to assign agents by function, for example, scene generation, object placement, motion, and physics. The agents could also search for suitable models in the Unity Asset Store and learn from templates or existing open-source projects, etc. We need to design the agent roles based on how Unity actually works.

Then a more fundamental question: let's think about why we need multi agents, or in other words, why using a single agent is insufficient. To answer this, we need to identify the failure modes of a single agent. Another way to think about it is similar to conducting ablation tests for our multi-agent components. Then we can build the cases for why you need to add those elements from the three Nature papers, for example, why we need interactive refinement. A simple example may be that we can specify the lighting location and the spatial relationships of objects placed in the scene, but then we need to check, when they are in motion, whether the shadows still make sense or whether there are collisions in more complex setups, etc.

We can use the SceneLab to test a couple of environments. One may have humanoid or wheeled robots, and we can place them in indoor rooms or outdoor environments. There are many assets available online and we can search and get some inspirations."

Task: assume Stage 2 of SceneLab is implemented; make a Stage 3 plan that answers these research questions and reaches a conference-letter level report. Output: markdown files only. Do not modify any repos.

# Source files in this folder
- paper1_ai_scientist_nature2026.txt — full text of Nature paper 1 (The AI Scientist)
- paper2_co_scientist_nature2026.txt — full text of Nature paper 2 (Co-Scientist)
- paper3_multiagent_discovery_nature2026.txt — full text of Nature paper 3 (Robin)
- scenelab_plan.md — SceneLab implementation plan (the Stage 1/2 specification; ~200 KB; §0 current position, §2 contracts, §3 API/scheduler, §5 backlog T00–T20, §6 evaluation & conditions A–F, §7 sprint calendar incl. optional S7/S8 held-out pilot)
- scenelab_readme_limitations_status.txt — README (2026-10-06 state), docs/limitations.md, and an older docs/status.md
- scenelab_docs_status.md — the verified progress ledger (latest)
- scenelab_review.md — human setup/review checklist
- scenelab_evidence_summary.json — evidence summary of real runs

# Additional source (added 2026-10-15 01:20)
- scenelab_pm_report_2026-10-09_text.txt — text of the project-manager status deck of 09 Oct 2026 (main @ 68080cf). It defines Stage 1 (closed 07 Oct) and Stage 2 (WS1–WS6 workstreams, exit gates X1–X6) and reports the completed 24-run A/B engineering campaign (A 0/6 vs B 6/6 hard-failure repairs; cost US$0.170 vs US$0.397). A digest is at notes/scenelab_stage2_pm_report_2026-10-09.md. "Stage 2 implemented" = X1–X6 closed.
