# PR evidence pack (patch 1)

Everything a reviewer of "Toyota: vehicle model lateral limits for LTA" is likely to ask for, in one place.
The idea and initial plan come from [smasher816](https://github.com/smasher816) ([LTA overview, Credits](README.md#credits)).
Plan and framing: [upstreaming](upstreaming.md). Details: [what limits LTA](what_limits_it.md), [patches](patches.md),
[EPS model and simulation](eps_model_and_simulation.md).

## The change

- **Limits:** TOYOTA_RAV4_TSS2_2023 (LTA) moves from the 2023 speed-breakpoint table to comma's vehicle-model angle limits
  (Tesla, BYD): 3.6 m/s³ lateral jerk and 3.6 m/s² lateral accel. Model: steer ratio 14.3, wheelbase 2.68986 m, slip factor
  −0.000786.
- **Real-time check:** 50 Hz.
- **Controller:** 1 °/frame rate cap.
- **Engage gate:** steering does not start while the last angle sent (what the safety checks against) is beyond the
  lateral-accel limit.
- **Prerequisite, PR 1 (patch 0):** the limiter uses the request bits' `lat_active`, a separate upstream bug fix.

![limits](../../img/lta_limits.png)

| speed | 5 m/s | 10 | 15 | 20 | 25 | 30 | 35 |
|---|---|---|---|---|---|---|---|
| current wind-up / unwind °/s | 15 / 18 | 13 / 17 | 11 / 16 | 9.4 / 14 | 7.5 / 13 | 7.5 / 13 | 7.5 / 13 |
| new (controller) °/s | 50 | 50 | 41 | 26 | 19 | 15 | 12.7 |
| new lateral-accel cap ° (torque-sensor frame) | 94.9 (EPS max) | 85 | 41 | 26 | 19 | 15 | 12.7 |

## Why: where the current table binds (one 2025 RAV4 Hybrid; 9.1 h engaged, driver not pressing, above 1 m/s)

| speed m/s | table binds | lost lateral accel p99 | frames losing > 0.5 m/s², current → new |
|---|---|---|---|
| 0-5 | 35 % | 0.26 m/s² | 0.33 % → 0.03 % |
| 5-10 | 23 % | 0.64 | 1.76 % → 0.33 % |
| 10-15 | 8.0 % | 1.47 | 2.81 % → 0.13 % |
| 15-20 | 3.2 % | 0.04 | 0.16 % → 0 |
| 20-40 | 1.0-1.6 % | ≤ 0.02 | ≤ 0.01 % → 0 |

96.5-100 % of the frames losing more than 0.2 m/s² come within 2 s of engaging or of the end of a driver override. On a
second car (13 min on LTA, Japanese-built EPS) the table binds on 31 % of frames below 10 m/s and 4.5 % at 10-20 m/s.

## What the wheel does (EPS model, 0.12° held-out RMS; 0.17° on a second car)

| event, 3-15 m/s | wheel error to plan, mean over 1 s, p90: current → new | at 1 s, p90 |
|---|---|---|
| after a torque return (1,868) | 0.290 → 0.191 m/s² | 0.275 → 0.144 |
| after engaging (102) | 0.234 → 0.168 | 0.237 → 0.107 |

Results hold with the EPS capped at 30 °/s. Above 15 m/s the change is small (0.255 → 0.244).

## The EPS is not the limit the table assumed

When torque returns, the command is further from centre than the wheel, the EPS torque points toward the command and the
driver isn't pushing that way. In the fastest tenth of those events the EPS moved the wheel at 19-26 °/s at every speed,
1.5-2.5× the current wind-up limit.

![EPS step rates](../../img/lta_eps_step_rates.png)

## Safety and regressions

| check | result |
|---|---|
| Toyota safety tests (incl. new lateral accel / jerk tests, 50 Hz timers) | pass; fail on wrong steer ratio, slip factor, wheelbase, frequency, or any check removed |
| coverage | 100 % line and branch |
| mutation test | 1,904 / 1,904 killed |
| MISRA, ruff, ty | clean |
| full opendbc suite | pass |
| `test_models`, RAV4 2023 CI route | 7 / 7 |
| openpilot unit tests (openpilot master, Sept 2026) with the patched opendbc: `selfdrive/car/tests` (257) and `selfdrive/controls/tests` (11) | same result as with stock opendbc: all pass except one module per directory that fails to import in this environment either way (longitudinal maneuver plant) |
| tester tree: sunnypilot `master` (2026-11-28) + patches 30-31 + the ARS510 `acc` installer | installer installs and `--check`s cleanly; Toyota car / safety / interface tests pass; fuzz 0 / 100 |
| controller + safety in the loop, engaging beyond the cap (15 / 25 / 35 m/s, wheel returning at 5 / 50 / 100 °/s, offsets 0 / ±3°, both signs) | 0 blocked frames; fails 54 cases without the gate, 20 with a wheel-angle gate |
| patch 1 controller limits replayed through the safety, 15.3 engaged LTA h | 0 / 2,753,634 rejected |
| random trials 0-40 m/s with ±4.5° sensor offset (independent review) | 0 / 30,000 rejected |
| randomized fuzz, controller + compiled safety, 300 seeds × 3000 frames ([`lta_safety_fuzz.json`](../../data/summaries/lta_safety_fuzz.json), `tools/lta_safety_fuzz.py`: speed 0-45 m/s with noise up to 0.1 m/s per frame, angle ±500°, offset ±5°, driver torque incl. the 500 boundary, lat and controls toggling) | base fails 300 / 300 (the request-cut bug); PR 1: 0 / 300 in every configuration; PR 2: 2-3 / 300, all at the lateral-accel limit while speed rose ~9 m/s² for a few frames (shared helper clips after the rate limit); PR 2 + patch 05: 0 / 300. The limit never bound in the logs |
| real-time rate on logged timing | peak 14 frames per 250 ms against 16 |
| lateral-accel cap with logged offsets (1.6-4.1°) | never binds; peak demand 85 % |
| cap with +4° extra offset error | binds on 0.0003 % of frames |
| highway (> 20 m/s) | command differs > 1 CAN unit on 0.8 % of frames; jitter 0.148° → 0.150° |
| torque-control Toyotas | byte-identical CAN |
| EPS faults vs wheel rate | all 247 recorded LTA faults followed a wheel rate ≥ 100 °/s (p10 141), driven by the driver; crossing 50 °/s while staying below 100: 1 fault in 4,725 (0.02 %). The 50 °/s controller cap stays at half the lowest rate faults were seen at (the panda allows more at low speed). openpilot-driven 50 °/s is not yet observed. |

## Known limits, stated up front

- **Panda looseness.** The safety allows more than before:
  - at low speed: about 10 °/frame at 5 m/s, against 0.36;
  - at 20-35 m/s: a 1.7-2.8× larger, symmetric wind-up step.

  This matches Tesla and BYD. The controller is what holds 1 °/frame.
- **Accelerating at the lateral-accel limit** can exceed the 1 °/frame cap, because the shared helper clips after the rate
  limit. Reaching the safety's jerk limit that way takes ≥ 7 m/s² of acceleration.
- **`max_angle` is enforced only while inactive**, as before. A shared hardening belongs in its own PR.
- **Steer ratio.** The stock 14.3 against a learned ~16.8 makes the limits about 15 % tighter in true lateral accel.
- **One car's EPS evidence (◐), no injection test, no road drive with the patch yet.** PR 2 stays a draft until these are
  attached:
  - a route recorded on the branch ([tester guide](tester_guide.md));
  - lateral maneuver reports, master vs branch;
  - no new LTA faults at the new rates;
  - ideally a North American-built RAV4 2023+.
