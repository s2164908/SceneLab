# V on the Claude Haiku 5.5 critic: calibration run r1 (S3-B48, DEC-43)

`report.json` is `scenelab calibrate-vision` over the twelve calibration scenes of X1
(`artifacts/vision-calibration-linux/captures`, unchanged), with the live vision critic on the
DEC-43 lock (`claude-haiku-5-5`, effort high) instead of `deepseek-flash`, against the same two
agent raters' CSVs (DEC-17; `artifacts/vision-calibration-linux/ratings/`) and the answer key:

    uv run --frozen --env-file .env scenelab calibrate-vision --captures artifacts/vision-calibration-linux \
      --live --budget-usd 1.0 --ratings artifacts/vision-calibration-linux/ratings/agent-rater-1.csv \
      artifacts/vision-calibration-linux/ratings/agent-rater-2.csv --rater-kind agent \
      --key artifacts/vision-calibration-linux/answer-key.json \
      --exposure-window 0.060 0.965 0.00059 0.0094 --out artifacts/vision-calibration-haiku-r1/report.json

Run on 2026-10-21 (manager session, an AI agent); twelve critic calls, no errors, US$0.044 by the
monthly spend guard. It is a calibration report, not a frozen V: freezing V on this critic is an
operator decision (a new freeze, `visual-gate-v2`).

## Against the frozen V's calibration (DeepSeek critic, `artifacts/vision-calibration-linux/report.json`)

| | DeepSeek critic (frozen V, X1) | Claude Haiku 5.5 critic (this run) |
|---|---|---|
| critic decision = raters' decision (scenes both raters decided) | 6 of 9 | 6 of 9 |
| mean absolute score difference to the raters: composition, robot visibility, material, prompt adherence | 0.417, 0.833, 0.500, 0.375 | 0.333, 0.333, 0.167, 0.458 |
| V outcome per scene, frozen rule (amendment 2 + DEC-8 exposure window) | defects 0 of 8 pass, references 4 of 4 pass | identical on every scene |
| that V against the raters | 8 of 9 agree (cal-02 disagrees) | 8 of 9 agree (cal-02 disagrees) |
| V outcome per scene, amendment 2 alone and the interim rule | as recorded | identical on every scene |

The critic's pass or fail decision is the same as DeepSeek's on all twelve scenes; its scores are a
little lower and closer to the raters on three of four dimensions. The predicate's measured parts
(luminance ratios, the exposure window, framing) do not depend on the critic, so the frozen rule
judges every calibration scene exactly as it did with the DeepSeek critic.

## What this does not show

- **Same family.** The raters were Claude Opus 5.5 and Claude Sonnet 5.5 sessions; the critic is now
  Claude Haiku 5.5. Agreement between them is same-family agreement (DEC-36's rule, DEC-43), weaker
  evidence than the DeepSeek critic's cross-family agreement. No person has rated the set (DEC-17).
- **Twelve scenes.** The set is X1's; it does not cover the stage 3 apartment or yard families.
