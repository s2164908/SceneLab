# Humanoid joint limits: source check for the K0 signature

Written by the manager (an AI agent) on Thu 29 Oct 2026 at about 16:40, for K0 item B. Lane B quoted the sources in
`humanoid_limits.md` from memory and asked the operator to verify them before signing. This note records what the manager
could check online. It does not replace the operator's check.

## The references

| as cited in `humanoid_limits.md` | what was found |
|---|---|
| Winter, *Biomechanics and Motor Control of Human Movement*, 4th ed., 2009 | Exists: Wiley, Hoboken NJ, 2009, ISBN 978-0-470-39818-0. Its joint-moment values were not checked. |
| Novacheck, *Gait & Posture* 7, 1998, "The biomechanics of running" | Exists: *Gait & Posture* 7(1):77–95, doi 10.1016/S0966-6362(97)00038-6, a review covering joint moments and powers. Its values were not checked. |
| Schache et al., *Gait & Posture* 2011 and *J Biomech* 2011 | **Venue wrong.** The paper is Schache AG, Blanch PD, Dorn TW, Brown NAT, Rosemond D, Pandy MG, "Effect of running speed on lower limb joint kinetics", *Med Sci Sports Exerc* 43(7):1260–1271, 2011, doi 10.1249/MSS.0b013e3182084929. Its values were checked (below). |

## Schache et al. 2011, Table 1, against the limits

Eight runners (5 men, 3 women), overground, inverse dynamics, torques normalised by body mass. The humanoid's body mass is
78.4 kg. Ratio = the limit divided by the human mean peak at 3.50 m/s.

| joint | limit (N·m) | limit (N·m/kg) | human peak at 3.50 m/s (N·m/kg) | human peak at 5.02 m/s (N·m/kg) | ratio at 3.50 m/s |
|---|---|---|---|---|---|
| hip pitch (extension, initial stance) | 247.4 | 3.16 | 2.02 ± 0.36 | 2.95 ± 1.08 | 1.56 |
| hip yaw (internal rotation, stance) | 80 | 1.02 | 0.49 ± 0.17 | 0.56 ± 0.20 | 2.1 |
| knee (extension, midstance) | 240 | 3.06 | 3.12 ± 0.56 | 3.52 ± 0.51 | 0.98 |
| ankle (plantarflexion, midstance) | 160 | 2.04 | 2.94 ± 0.35 | 3.55 ± 0.39 | 0.69 |

## Findings

1. Lane B's summary, "2 to 3 N·m per kg at the hip extensors, the knee extensors and the ankle plantar-flexors", agrees with
   Schache 2011 at 3.50 m/s (2.02, 3.12 and 2.94). The knee and ankle peaks fall in midstance, not in early and late stance as
   the doc says.
2. Measured against the human peaks at 3.50 m/s:
   - The hip limit is generous: 1.56 times the human extension peak.
   - The knee limit about equals the human peak.
   - The ankle limit is restrictive: 0.69 times the human peak, as the doc itself says ("the ankle below its usual peak").
   - The doc gives no reason for setting the ankle lower.
3. The earlier 3.40 m/s run needed 317–322 N·m at the stance hip (4.0–4.1 N·m/kg). That is about twice the human hip peak at
   3.50 m/s, so the controller's run leans on the hip far more than a human does.
4. **The arm limits have no source.** These are shoulder 55/45/45, elbow 45 and wrist 20 N·m. No reference is given for any of
   them, and capability 4's carry saturates the wrist and the shoulder (lane C, 29 Oct).

## What this means for the signature

- If the operator signs the limits as written, the Schache citation should be corrected first.
- The deliberately low ankle limit, and the arm limits with no source, should be recorded as the authors' choices, not as
  literature values.
- Changing any limit now, after the run and carry results are known, would have to come from a principle fixed in advance
  (for example "the human peak at the target speed, for every joint"). It must never be a change made to fit a result.
- Such a uniform principle would also lower the hip limit to about 158 N·m. That is below what the current walk needs (up to
  254 N·m at the hip).
