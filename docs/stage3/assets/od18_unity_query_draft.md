# OD-18 draft: written question to Unity about Starter Assets in renders shown to a vision model

OD-18 (07 §7, by Fri 6 Nov 2026) is optional: "written query to Unity on whether UCL Starter Assets may
appear in renders shown to a vision-language model". Nothing depends on it; without an answer the
ambiguity stays stated in the paper (05 §6.4(a), 03 §11.1). The procurement lane (an AI agent)
drafted this text; **the operator decides whether to send it, and sends it**. Nothing has been sent.

**Before sending**

- Check the quoted clauses against the current Asset Store terms (unity.com/legal/as-terms). The
  quotes below are from the plan's research notes, which read the terms dated 4 Dec 2024 on
  2026-10-15; the lane did not re-fetch them.
- Choose the channel: a Unity Support ticket under Asset Store licensing, or Unity's legal contact as
  listed on unity.com/legal. The lane did not look up or guess an address.
- Fill in the bracketed fields. Add no credentials, no `.env` values and no unpublished results.

---

**Subject:** Licensing question: Starter Assets (Third Person) in research renders reviewed by an AI model

Dear Unity Asset Store team,

I lead [SceneLab, a research prototype at the Example University; operator's name and role]. We
study AI agents that build and check Unity scenes. We would like to use Unity's **Starter Assets:
Third Person** package (Asset Store listing 196526, version 2.0.1), which we understand is provided
under the **Unity Companion License v1.4**. We use only its humanoid armature, Avatar, the Idle, Walk
and Run animation clips and the "Idle Walk Run Blend" Animator Controller, inside Unity 6000.3 under
[our Unity licence: Student / university licence].

How the asset would be used:

1. The walking figure appears in Unity scenes rendered on our own workstation for a non-commercial
   university research study.
2. Some of those rendered images and short clips are shown to a vision-language model, a
   third-party AI model accessed through its provider's API, which comments on whether the scene
   looks physically plausible. We do not use the renders to train any model [operator: confirm
   the API provider's current terms on training before keeping a sentence about the provider].
3. Research bundles (a Unity project with the asset and its licence text) may be shared with
   reviewers who replay our experiments, and an anonymised research release may accompany a
   published paper.

Our questions:

1. Is Starter Assets: Third Person 2.0.1 licensed under the Unity Companion License v1.4 (rather
   than the standard Asset Store EULA)?
2. Does the Asset Store Terms of Service's restriction on using assets "for data sets, in the
   creation process, or as inputs for artificial intelligence or machine learning model programs"
   (§2.2.1.1(g)), or the restriction in §3.8(v), apply to Unity-provided assets licensed under the
   Unity Companion License? In particular, may rendered images of scenes containing the asset be
   shown to a vision-language model for evaluation, as in (2) above?
3. Does sharing the Unity project containing the asset and its licence text with reviewers, or in a
   research release, fall within the Unity Companion License's "distribution of applications,
   software, or other content" made under a valid Unity Engine License?
4. We read the Unity Companion License's exclusion of use "for competitive analysis or to develop a
   competing product or service" as not covering an academic benchmark of AI agents that build
   Unity scenes. Is that reading correct?

A short written confirmation (or correction) would let us state the licence position accurately
in our paper. We will credit Unity Technologies and ship the licence text with any bundle that
contains the asset.

Kind regards,
[Operator's name]
[Role, School, The Example University]
[Contact address]

---

**Recording the answer.** File the reply (or "not sent") in A02's admission note and in the T8
record; if Unity answers that renders shown to a model are not permitted, Starter Assets moves to
Tier 3 and OD-11 takes the CC0 fallback.
