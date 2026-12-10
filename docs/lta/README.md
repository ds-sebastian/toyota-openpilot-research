# LTA lateral control (`STEERING_LTA`, RAV4 2023+)

Research on openpilot's Lane Tracing Assist (angle control) on the Toyota RAV4 2023+ (TSS 2.5): what limits it today, how it
compares with LKA torque control, a two-PR upstream patch stack (`patches/lta/opendbc/00` + `01`), optional feel/release
experiments, and everything needed to road-test and upstream the changes.

## Reading order

1. **Understand the problem:** [what limits LTA steering](what_limits_it.md) → [LTA vs LKA](lta_vs_lka.md) →
   [EPS model and simulation](eps_model_and_simulation.md) → [what Toyota's camera sends](stock_lta_messages.md).
2. **Try or inspect the patches:** [patches](patches.md) → [tester guide](tester_guide.md) →
   [road test plan](road_test_plan.md).
3. **Upstreaming & background:** [PR evidence pack](pr_evidence.md) → [getting it merged](upstreaming.md) →
   [comma precedents and LTA history](comma_precedents_and_history.md) → [how forks drive LTA](how_forks_drive_lta.md) →
   [data and methods](data_and_methods.md).

## Before you test a patch

Patch 1 changes the panda safety code. comma's
[fork policy](https://github.com/commaai/openpilot/blob/master/docs/SAFETY.md) allows that only when a fork drops the
openpilot name and keeps the full safety test suite passing. Breaking the policy can get the device's comma.ai account
(connect, uploads) banned.
- **The patches meet the written rules.** The suite is kept, new tests are added, everything passes, and driver monitoring
  is untouched.
- **They do loosen the panda's low-speed steering-rate limit,** to comma's own vehicle-model limits. Whether that counts
  as "weakening" is comma's call.
- **The EPS has not been tested on a car at the new rates.** Supervised testing only.

Read the risks and the ways to lower them in the
[tester guide](tester_guide.md#before-you-test-commas-fork-policy-and-the-risks) before installing anything.

## Status

| Topic | Finding | Confidence | Where |
|---|---|---|---|
| What limits LTA below 15 m/s | openpilot's angle-rate table (7.5-15 °/s) cuts the command 8-35 % of the time, in short catch-ups after engaging or after the driver lets go | ● replay | [what_limits_it.md](what_limits_it.md) |
| What limits LTA on the highway | not the rate table (binds ~1 %, ≤ 0.02 m/s²); tracking matches LKA below 1 Hz | ● replay | [what_limits_it.md](what_limits_it.md), [lta_vs_lka.md](lta_vs_lka.md) |
| Driver-torque cut | openpilot cuts LTA torque (`TORQUE_WIND_DOWN` 0) when driver torque ≥ 150: 15-20 % of engaged time; torque comes back ~1,400 times per engaged hour | ● logs | [what_limits_it.md](what_limits_it.md) |
| Why drivers press more on LTA | before they press in a curve the car is on the plan (median 0.985); the stiff-then-limp feel of angle control, not under-steering | ◐ derived | [lta_vs_lka.md](lta_vs_lka.md) |
| EPS speed | after torque returns, the EPS moves the wheel at p90 19-26 °/s at every speed, above the current table | ◐ derived (no injection test) | [what_limits_it.md](what_limits_it.md) |
| Sharp curves (≥ 1.5 m/s²) | not the limiter or the offset: ~8 % EPS shortfall near its torque cut plus 3-5 % vehicle-model curvature, over ~1 min of data | ◐ derived | [what_limits_it.md](what_limits_it.md) |
| Patch 0: request-cut fix (**upstream PR 1**) | an upstream bug: with ≥ 500 driver torque the request is cut but a non-measured angle was sent, which the safety blocks (6 episodes in 15.3 h); one-word fix plus a controller-with-safety test | ● unit test | [patches.md](patches.md) |
| Patch 1: vehicle-model limits (**upstream PR 2**) | comma's 3.6 m/s³ / 3.6 m/s² scheme (Tesla, BYD); > 0.5 m/s² command cuts at 10-15 m/s 2.8 % → 0.13 %; simulated wheel error 1 s after a low-speed catch-up roughly halved; highway unchanged; engage gate for wheels beyond the cap; 0 of 2.75 M replayed frames rejected; comma's route test passes | ◐ replay + simulation, needs a road test | [patches.md](patches.md), [eps_model_and_simulation.md](eps_model_and_simulation.md) |
| Fuzz with the safety in the loop | 300 seeds: base fails all (request-cut bug), PR 1 none, PR 2 2-3 at the lateral-accel limit with fast speed rises; a shared-helper reorder (patch 05, separate PR) fixes those | ● fuzz | [pr_evidence.md](pr_evidence.md) |
| Patch 2: follow the wheel during an override | smaller command jump at handback (p90 0.6 → 0.2 m/s²), but in simulation only slightly less snap-back and slightly worse tracking | ○ feel experiment | [patches.md](patches.md), [eps_model_and_simulation.md](eps_model_and_simulation.md) |
| Patch 3: gradual yield (experiment) | blends the command toward the wheel from 40 to 150 driver torque, like the stock camera's ramp | ○ road test only | [patches.md](patches.md) |
| Patch 4: release LTA in hard driver turns (experiment) | LTA faults come with the wheel turning fast while LTA is requested (49 % of 150 °/s crossings, 0 of 1,318 when released); dropping the request while the driver turns hard covers 99.4 % of fault onsets in replay. First drive on the LKA car run on LTA (with patches 0-3): faults 11 → 0, 0 of 45 fast-wheel moments faulted | ◐ replay + one short drive | [patches.md](patches.md) |
| Stock LTA blending | Toyota's camera lowers `PERCENTAGE` from 100 to 0 between ~40 and ~100 driver torque and leaves `TORQUE_WIND_DOWN` at 100 | ● logs (request side) | [stock_lta_messages.md](stock_lta_messages.md) |
| Getting it merged | what comma asks for, precedents, the open #28847 question, PR plan | ● sources | [upstreaming.md](upstreaming.md) |
| Road test plan | the drives and the injection test that would close the open points | | [road_test_plan.md](road_test_plan.md) |
| Tester guide | install on sunnypilot (the panda firmware must be rebuilt), what to watch, what to send back | | [tester_guide.md](tester_guide.md) |
| EPS model and simulation | fitted EPS response (0.12° held-out RMS), catch-up simulation, `MAX_ANGLE_RATE` sweep | ◐ model | [eps_model_and_simulation.md](eps_model_and_simulation.md) |
| comma precedents, LTA history | ~17 angle / curvature limit PRs with what was asked for; every Toyota LTA PR since 2023 | ● sources | [comma_precedents_and_history.md](comma_precedents_and_history.md) |
| How forks drive LTA | no field raises EPS authority; no closed loop on Toyota; the fork precedents for feedback and blending | ● code reads | [how_forks_drive_lta.md](how_forks_drive_lta.md) |
| PR evidence pack | every table and figure for the upstream PR in one page | | [pr_evidence.md](pr_evidence.md) |

## Can LTA beat LKA?

Cross-car comparison (different cars, drivers and roads) on frames where the driver is not pressing, so ◐:

- **On following the path when the driver is not pressing, it matches or beats LKA in ordinary curves.** Achieved over desired
  curvature is 0.997 against 0.956 at 0.5-1 m/s², and 0.978 against 0.959 at 1-1.5 m/s². Below 1 Hz the error is equal: 0.061
  against 0.063 m/s² RMS above 15 m/s. LTA is behind only in sharp curves (≥ 1.5 m/s², about 1 min of the data).
- **On driver workload it does not.** On the LTA car the driver presses during 70 % of curve time. The LKA car, on LKA, is at 38 %.
  The same driver and car on LTA was at 90 % (indicative: 13 min, 47 s of curves). That is the gap people feel as
  "weak LTA".
- **Patch 1 removes the measurable control-side loss in replay and simulation: slow catch-up at low speed.** Patch 2 trades a little tracking for a
  little smoothness at handback. Neither changes how often drivers press.
- **Only a road test can show whether LTA can beat LKA overall.** Patch 3 targets the pressing loop (stiff hold, then a full
  cut at 150) and is the only candidate that might.

![LTA vs LKA](../../img/lta_vs_lka.png)

## Patch map

All LTA patches live under [`patches/lta/`](../../patches/README.md#lta-lateral-control-rav4-2023):

| patch | what | `opendbc/` (master) | `sunnypilot-master/` (testers) | `sunnypilot-ars510/` (`acc` branch) | `starpilot/` (`testing` 29b703d2) | upstream |
|---|---|---|---|---|---|---|
| 0 | the angle follows the wheel while the request is cut (bug fix) | `00` | `30` | `19` | `40` (with 1) | PR 1 |
| 1 | vehicle-model limits + engage gate | `01` | `31` | `20` | `40` (with 0) | PR 2 |
| 2 | follow the wheel while the driver overrides (optional) | `02` | `32` | `21` | `41` (with 3) | only with road evidence |
| 3 | gradual yield to driver torque (experiment, on top of 2) | `03` | `33` | `22` | `41` (with 2) | fork experiment |
| 4 | release LTA while the driver turns the wheel hard (experiment, on top of 3) | — | — | — | `42` | fork experiment |
| — | shared helper: lateral-accel limit before the jerk limit (fuzz finding) | `05` | — | — | `43` | separate shared PR |

## Next steps

1. **Tester build** (maintainer, [tester guide](tester_guide.md#for-the-maintainer-building-the-test-branch)):
   - push the sunnypilot opendbc branch and a sunnypilot branch that builds on the device;
   - the tester drives phase 1 (patch 1) against a baseline.
2. **Road evidence** ([road test plan](road_test_plan.md)):
   - the tester's routes through `tools/`;
   - lateral maneuver reports, master vs patch;
   - ideally an injection test and a second (North American) RAV4 2023+.
3. **Upstream PRs** ([upstreaming](upstreaming.md), [PR evidence](pr_evidence.md)):
   - PR 1, patch 0 (bug fix): can go now;
   - PR 2, patch 1: opened as a draft and marked ready once the routes and reports are attached.
4. **Experiments:** after phase 1 looks good, patch 2 (handback feel) against phase 1, then patch 3 (gradual yield, which
   applies on top of patch 2) against patch 2.

## Data

- **LTA car:** a 2025 RAV4 Hybrid on LTA, 71 drives: 15.3 engaged hours in all, 13.5 above 5 m/s, 9.1 with the driver not pressing and above 1 m/s.
- **LKA car:**
  - On LKA torque control: a RAV4 Hybrid whose steering ECU (EPS firmware `8965B42371`) upstream fingerprints as 2023 (LTA). It
    was run as the RAV4 2022 platform, 19.6 engaged hours.
  - On LTA: the same car for 13 min.
- **Stock camera:** 77 logs from four cars where the stock camera's LTA was active.
- **Anonymisation:** drives are referred to only as these groups. See [data and methods](data_and_methods.md).

## Credits

The vehicle-model limits work (patch 1) started from [smasher816](https://github.com/smasher816) (Rowan), in a sunnypilot community discussion:
- **Where to look:** `opendbc/safety/lateral.h`, where `steer_angle_cmd_checks` and `steer_angle_cmd_checks_vm` decide
  what the panda allows.
- **The two checks:** `toyota.h` uses the speed-breakpoint check, while Tesla uses the vehicle-model one. Its
  `get_angle_from_curvature` path computes the allowed angle range from physics instead of a fixed delta.
- **comma's own TODO:** move every angle car to `_vm`.
- **What `_vm` needs:** an `AngleSteeringParams` with wheelbase, steer ratio and slip factor. The steer ratio is learned
  in `liveParameters`, and `calc_slip_factor` gives the slip factor.
- **The plan:** find the wheelbase, take the steer ratio from logs, compute the slip factor, build `AngleSteeringParams`,
  swap `toyota.h` to `steer_angle_cmd_checks_vm`, and see what happens.

PureElectricityS pointed to comma's 0.9.9 post, which says the RAV4 2023+ would move to this scheme. This repo carries out
that plan with log data, the controller side, tests and the road-test material.
