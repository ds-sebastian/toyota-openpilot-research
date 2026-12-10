# comma precedents and Toyota LTA history

The full tables behind [upstreaming](upstreaming.md). Checked with `gh` on 2026-11-28 (read-only); Discord was not searched.
Route IDs below are comma's own, quoted from public PRs. Dates are merge or close dates.

## Precedent PRs: angle and curvature limits and VM safety

Dates are merge or close dates.

| PR | State | What changed | Evidence supplied or asked for |
|---|---|---|---|
| [opendbc #2115](https://github.com/commaai/opendbc/pull/2115) "Tesla: raised lateral limits" (sshane) | merged 2025-05-15 | **The VM angle safety.** The 0.9.9 blog cites it as the redesign. It touched `safety.h`, `safety_tesla.h`, `tests/common.py`, `test_tesla.py`, and the Tesla/Ford carcontrollers. | A plot showing that without the VM curvature factor "we get 60% less lateral accel than we could at 80 m/s". Inline review covered the roll sign (curvature vs angle). |
| [opendbc #2298](https://github.com/commaai/opendbc/pull/2298) "Tesla: generic angle cmd limit check" (sshane) | merged 2025-05-24 | Generic `steer_angle_cmd_checks_vm` in `safety.h`. | adeebshihadeh's inline review: "seems this doesn't have any real time checks. we absolutely need these, e.g. what happens if I send the steer command at 100Hz?"; "how does this pass the safety coverage tests? we should only hit one branch"; "50Hz should be pulled out, this is Tesla-specific"; naming. Follow-ups #2328, #2329, #2334 (frequency param), #2321, #2336, #2343, #2350, #2351, #2353 (violation-recovery test). |
| [opendbc #1762](https://github.com/commaai/opendbc/pull/1762) "tesla: lower lateral jerk" | merged 2025-02-21 | Lowered jerk. | Old/new jerk-vs-speed plots, plus stock FSD angle rates per frame at 30 and 5 m/s from a route (`2c912ca5de3b1ee9/00000061--464f9c85c3`). | <!-- comma public route, privacy-ok -->
| [opendbc #2281](https://github.com/commaai/opendbc/pull/2281) "Tesla: lower comfort angle rate limit" | merged 2025-05-22 | Extra low-speed angle-rate cap "for comfort … Once the models get better, we can gradually raise this". | Rationale only. |
| [opendbc #1648](https://github.com/commaai/opendbc/pull/1648) "Tesla: Jerk Limit" (lukasloetkolben) | merged 2025-01-21 | Longitudinal jerk below 5.0. | Two routes: 4.9 OK and 5.0 faults (`JERK_ISO_OUT_OF_BOUNDS`). |
| [opendbc #1394](https://github.com/commaai/opendbc/pull/1394) "Ford: higher curvature rate limits at low speed" (+ [panda #2065](https://github.com/commaai/panda/pull/2065)) | merged 2024-10-26 | Raised the low-speed rate about 2x "to match the EPS's limits". | Arithmetic showing the EPS limit at 7 m/s, and a plot of the stock EPS limiting openpilot. |
| [opendbc #1852](https://github.com/commaai/opendbc/pull/1852) "Ford Q4: limit max curvature from vehicle speed" | merged 2025-03-03 | Max-curvature cap (about 2.4 m/s²). | Injection route (Mach-E), measured peak lateral accels, and plots. sshane explained the single surviving mutant ("expected"). |
| [opendbc #3405](https://github.com/commaai/opendbc/pull/3405) "Ford native curvature" (elkoled) | merged 2026-06-04 | Ford to generic accel/jerk-space curvature limits (3.6 / 3.6), replacing hand-picked breakpoints. | Checkboxes "Ford bronco test drive" and "lateral reports", with master vs branch [lateral reports](https://commaai.github.io/opendbc-data/lateral_reports/FORD_BRONCO_SPORT_MK1_5beb9b58bd12b691_00000280--0681ceae98.html) and envelope plots. sshane asked "What is that in accel/jerk space?" and wrote "we want to get rid of anything in curvature/angle space and use lat accel space". adeebshihadeh: "We should really have these plots generated in the loop somewhere in the repo". car_diff: 91 passed, 0 changed. | <!-- comma public route, privacy-ok -->
| [opendbc #3414](https://github.com/commaai/opendbc/pull/3414) "unify MAX_LAT_ACCEL and JERK" | merged 2026-05-31 | One constant pair for all VM and curvature cars. | car_diff: 111 segments, 0 changed. |
| [opendbc #2503](https://github.com/commaai/opendbc/pull/2503) / [#2633](https://github.com/commaai/opendbc/pull/2633) | merged 2025-08-06 | Common `apply_steer_angle_limits_vm` helpers. | adeebshihadeh (CHANGES_REQUESTED): "If you're going to directly ping us like this and ask for a prompt review, please make sure it's 100% ready to go." Process-replay float diffs had to be fixed first. |
| [opendbc #3337](https://github.com/commaai/opendbc/pull/3337) BYD Atto 3 | merged 2026-09-16 | New port on VM safety (`byd.h`, `test_byd.py`) from the start. | Bounty-locked. The author planned remote testing, then a rented car for final validation (a plan, not attached evidence). car_diff: no changes. |
| [opendbc #2774](https://github.com/commaai/opendbc/pull/2774) "Nissan: Use vehicle model for lateral" (community) | closed 2025-09-28, unmerged | Nissan to VM. | The author wrote "Needs tests for lateral acceleration and jerk". There is no maintainer comment, so the close reason is **not verified**. |
| [opendbc #2745](https://github.com/commaai/opendbc/pull/2745) → [#2746](https://github.com/commaai/opendbc/pull/2746) VM: clip to lateral accel while disengaged | #2745 closed 2026-01-29; #2746 open | Engaging above the VM accel cap gets blocked. | sshane: "writing the test that catches this change first, then testing the new behavior". |
| [opendbc #3294](https://github.com/commaai/opendbc/pull/3294) relax jerk during accel conflicts (devtekve) | open (draft) | VM accel-vs-jerk conflict. | sshane: "it's the ISO 11270 jerk limits, not comfort", asked whether to handle this in opendbc instead of safety, and wrote "You need to write a fuzzer to be able to validate this well". |
| [opendbc #3947](https://github.com/commaai/opendbc/pull/3947), [#3948](https://github.com/commaai/opendbc/pull/3948) Subaru angle (elkoled) | open | Driver release before engaging beyond the accel limit; a low-speed filter. | A validation route, a before route where panda blocks every frame and the EPS faults, and plots over 207 segments. |
| [opendbc #4098](https://github.com/commaai/opendbc/pull/4098) angle safety last-inactive-angle reset | closed 2026-11-23 | Engagement over the rate limit. | Replay counts (89/1297 drives not steering vs 0/1284). Close reason **not verified**. |

## Toyota LTA: statements and known issues

- **0.9.9 blog** ([blog.comma.ai/099release](https://blog.comma.ai/099release/), verified by curl): "Our other angle-control
  cars will be moved over to this new angle limiting safety scheme soon, such as Toyota RAV4 2023+, Ford vehicles, and
  Nissan vehicles." This is intent only. No later statement on Toyota was found.
- **0.9.6 blog** ([blog.comma.ai/096release](https://blog.comma.ai/096release/)): RAV4 2023-24 "utilize Lane Tracing
  Assist, Toyota's new angle-based steering control API". No steering caveat is stated.
- **Why the limits are what they are** (openpilot [#28847](https://github.com/commaai/openpilot/pull/28847), sshane):
  - lower limits "matches Ford safety more closely with up/down jerks"
  - the EPS on TSS 2.5 "limits jerk to 2.0 m/s^2 [sic] up so it doesn't make sense to try to request more"
  - injection route `297b4b460f361603|2023-07-06--22-11-36` <!-- comma public route, privacy-ok -->
- **Why the torque cap is hard to put in safety** ([#28848](https://github.com/commaai/openpilot/pull/28848), sshane): "down
  rate checks interpped on speed and now EPS torque will be super complicated to do cleanly in panda". This is a
  maintainer preference for simple safety checks; it supports a VM switch that drops the speed table.
- **LTA is mandatory where the camera uses it** ([#29978](https://github.com/commaai/openpilot/pull/29978)). The revert of
  "torque control for Japanese-made 2023 RAV4" says the stock camera uses LTA, so LKA is "almost like using an
  undocumented steering command". This matches the TODO in #33601.
- **EPS variants differ** ([#30109](https://github.com/commaai/openpilot/pull/30109) comments). North American 2023 RAV4s have
  EPS driver-torque blending; Japanese-made ones do not, like the TSS 2.5 Camry, so driver-torque safety was added.
  Measured EPS internal torque rate: about 1000-1500 units/s up, about 1500/s down. A Toyota VM PR should therefore
  cover both NA and JP variants (inferred).
- **TORQUE_WIND_DOWN (formerly SETME_X64) bug.** Oscillating EPS torque leaves panda's min/max window above
  threshold, which blocks re-enable.
  - Reported by sshane in [panda #1948](https://github.com/commaai/panda/pull/1948), with route
    `8494c69d3c710e81/00000019--7c84cbf43c/11`. Closed when safety moved to opendbc. <!-- comma public route, privacy-ok -->
  - Re-filed as [opendbc #1886](https://github.com/commaai/opendbc/pull/1886) (closed) and
    [opendbc #3686](https://github.com/commaai/opendbc/pull/3686) (closed 2026-08-23, unmerged, with a failing-first
    regression test). The close reason is **not verified**.
  - Related: [openpilot #32425](https://github.com/commaai/openpilot/issues/32425), a TX fuzz test (open).
- **Toyota EPS fault prevention** ([opendbc #2859](https://github.com/commaai/opendbc/pull/2859), merged 2026-01-23, wtogami).
  - Evidence: 18 → 17 frames, with per-platform routes and timestamps.
  - jyoung8607 approved with a mechanism argument: the controlsd split added a frame of latency.
  - This is a good template for an evidence-light but mechanism-backed Toyota change.
- **No issue found** on "RAV4 2023 steering weak", LTA understeer or LTA catch-up lag (searched openpilot and opendbc
  issues; Discord not searched).

## Toyota LTA history (openpilot / panda / opendbc)

| PR | State / date | Content and justification |
|---|---|---|
| [openpilot #26722](https://github.com/commaai/openpilot/pull/26722) | closed 2023-08-24 | sshane's dev branch: "New 2023 RAV4s only use LTA to steer and are unresponsive to LKA requests." |
| [panda #1295](https://github.com/commaai/panda/pull/1295), [#1296](https://github.com/commaai/panda/pull/1296) | merged 2023-03-17 | Base LTA safety (LTA param forbids LKA torque) and the SETME_X64 check. |
| [openpilot #27646](https://github.com/commaai/openpilot/pull/27646) | merged 2023-03-22 | "allow no torque" (panda asserts the signal to 0). |
| [openpilot #28722](https://github.com/commaai/openpilot/pull/28722) | merged 2023-06-28 | Actuator delay. Connect route and plots of desired vs actual accel, with torque limited to about 1500. |
| [openpilot #28735](https://github.com/commaai/openpilot/pull/28735) | merged 2023-06-29 | Set and limit angle. Initial table: UP `[5,25]→[0.36,0.18]`, DOWN `[0.36,0.26]` °/frame, commented "~2.5 m/s^3 up (9 deg/s), ~3.6 m/s^3 down (13 deg/s) at 75 mph". |
| [openpilot #28847](https://github.com/commaai/openpilot/pull/28847) | merged 2023-07-08 | Lowered UP to `[0.3,0.15]` (about 2.0 m/s³ at 75 mph; worst case about 4.0 up / 4.9 down). Justified by an injection test (see section 3). sshane: with these limits and full torque, "it feels similar to varying SETME_X64". |
| [openpilot #28848](https://github.com/commaai/openpilot/pull/28848), [#28850](https://github.com/commaai/openpilot/pull/28850), [#28711](https://github.com/commaai/openpilot/pull/28711), [#28717](https://github.com/commaai/openpilot/pull/28717), [#28833](https://github.com/commaai/openpilot/pull/28833) | merged 2023-06/07 | Max angle limited by applied EPS torque (1500), with injection plots; driver-torque fault prevention; LTA fault checks; angle-sensor-init alert. |
| [panda #1693](https://github.com/commaai/panda/pull/1693) | merged 2023-10-17 | Safety replay support for LTA, a prerequisite for #1189. |
| [panda #1189](https://github.com/commaai/panda/pull/1189) "Toyota: LTA steering control safety" | merged 2023-12-08 | Angle rate lookups, driver and EPS torque thresholds forcing TORQUE_WIND_DOWN, wind-down only 0 or 100. The PR body is empty; the evidence is in openpilot #30109. |
| [panda #1761](https://github.com/commaai/panda/pull/1761), [#1757](https://github.com/commaai/panda/pull/1757); [openpilot #30603](https://github.com/commaai/openpilot/pull/30603), [#30579](https://github.com/commaai/openpilot/pull/30579), [#30613](https://github.com/commaai/openpilot/pull/30613) | merged 2023-12 | Torque measurement, SETME_X64 → TORQUE_WIND_DOWN rename, cleanup, unit test. |
| [openpilot #30109](https://github.com/commaai/openpilot/pull/30109) "Toyota: enable LTA" | merged 2023-12-08 | Enabled RAV4 2023. Routes: stock reaching about 1500 scaled EPS units, 2 m/s². Comparisons of EPS rate limits, signal search for an LTA flag, NA vs JP variants, and SETME_X64 (about 1.45 s ramp) vs STEER_REQUEST (about 0.1 s) wind-down routes. |
| [openpilot #29978](https://github.com/commaai/openpilot/pull/29978) | merged 2023-09-19 | Revert of LKA for the JP RAV4 (stock camera uses LTA). |
| [opendbc #3085](https://github.com/commaai/opendbc/pull/3085) | merged 2026-01-29 | Removed the angle RAV4 from the PID list (housekeeping). |

The current upstream table (`opendbc/car/toyota/values.py`, `ANGLE_LIMITS`) is still the #28847 one: max 94.9461°,
UP `[0.3, 0.15]`, DOWN `[0.36, 0.26]` °/frame at `[5, 25]` m/s. Its comment reads "the EPS has its own internal limits
at all speeds which are less than that: Observed internal torque rate limit on TSS 2.5 Camry and RAV4 is ~1500
units/sec". `toyota.h` mirrors the table and calls `steer_angle_cmd_checks`.
