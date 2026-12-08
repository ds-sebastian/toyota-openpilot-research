# Toyota RAV4 (TSS 2 / 2.5) openpilot research

Research notes, data summaries, figures and patches for openpilot on the Toyota RAV4 outside the radar. The radar (Continental
ARS510) work lives in its own repository, `ds-sebastian/ars510-radar`. This one covers:

- **LTA lateral control** (angle control, `STEERING_LTA`): what limits it, how it compares with LKA torque control, and
  a two-PR upstream stack plus optional experiments (patch map below).
- **The dash**: the LTA icon, lane-line highlight and "follow-up" dots, and how openpilot can drive them.
- **openpilot longitudinal: radard lead dropouts**: when radard drops a radar-tracked lead, and two holds to test: the 3 s lead hold and a lane hold as an alternative (14).
- **LKA on StarPilot 7.0.3**: a low-pass steering patch that looked good in simulation but made the car weave on the road, and which StarPilot settings help this car (15).
- **Radar CAN filter**: how to build and check the board that lets openpilot control speed while the radar keeps stock AEB (16).
- **openpilot longitudinal: closing on a slower lead**: why drivers brake themselves there, which settings help (Relaxed), and why a
  throttle gate does not (17).

Confidence marks: ● confirmed (observed on the car or in logs at the stated scope), ◐ likely (derived, or inferred with
strong support), ○ candidate (plausible, untested). Every number links to a summary JSON in [`data/summaries`](data/summaries)
and a script in [`tools`](tools).

## Before you test a patch

Patch 1 changes the panda safety code. comma's [fork policy](https://github.com/commaai/openpilot/blob/master/docs/SAFETY.md)
allows that only when a fork drops the openpilot name and keeps the full safety test suite passing. Breaking the policy can
get the device's comma.ai account (connect, uploads) banned.
- **The patches meet the written rules.** The suite is kept, new tests are added, everything passes, and driver monitoring
  is untouched.
- **They do loosen the panda's low-speed steering-rate limit,** to comma's own vehicle-model limits. Whether that counts
  as "weakening" is comma's call.
- **The EPS has not been tested on a car at the new rates.** Supervised testing only.

Read the risks and the ways to lower them in the [tester guide](docs/11_tester_guide.md#before-you-test-commas-fork-policy-and-the-risks)
before installing anything.

## Status

| Topic | Finding | | Where |
|---|---|---|---|
| What limits LTA below 15 m/s | openpilot's angle-rate table (7.5-15 °/s) cuts the command 8-35 % of the time, in short catch-ups after engaging or after the driver lets go | ● replay | [01](docs/01_lta_what_limits_it.md) |
| What limits LTA on the highway | not the rate table (binds ~1 %, ≤ 0.02 m/s²); tracking matches LKA below 1 Hz | ● replay | [01](docs/01_lta_what_limits_it.md), [02](docs/02_lta_vs_lka.md) |
| Driver-torque cut | openpilot cuts LTA torque (`TORQUE_WIND_DOWN` 0) when driver torque ≥ 150: 15-20 % of engaged time; torque comes back ~1,400 times per engaged hour | ● logs | [01](docs/01_lta_what_limits_it.md) |
| Why drivers press more on LTA | before they press in a curve the car is on the plan (median 0.985); the stiff-then-limp feel of angle control, not under-steering | ◐ derived | [02](docs/02_lta_vs_lka.md) |
| EPS speed | after torque returns, the EPS moves the wheel at p90 19-26 °/s at every speed, above the current table | ◐ derived (no injection test) | [01](docs/01_lta_what_limits_it.md) |
| Sharp curves (≥ 1.5 m/s²) | not the limiter or the offset: ~8 % EPS shortfall near its torque cut plus 3-5 % vehicle-model curvature, over ~1 min of data | ◐ derived | [01](docs/01_lta_what_limits_it.md) |
| Patch 0: request-cut fix (**upstream PR 1**) | an upstream bug: with ≥ 500 driver torque the request is cut but a non-measured angle was sent, which the safety blocks (6 episodes in 15.3 h); one-word fix plus a controller-with-safety test | ● unit test | [03](docs/03_patches.md) |
| Patch 1: vehicle-model limits (**upstream PR 2**) | comma's 3.6 m/s³ / 3.6 m/s² scheme (Tesla, BYD); > 0.5 m/s² command cuts at 10-15 m/s 2.8 % → 0.13 %; simulated wheel error 1 s after a low-speed catch-up roughly halved; highway unchanged; engage gate for wheels beyond the cap; 0 of 2.75 M replayed frames rejected; comma's route test passes | ◐ replay + simulation, needs a road test | [03](docs/03_patches.md), [12](docs/12_eps_model_and_simulation.md) |
| Fuzz with the safety in the loop | 300 seeds: base fails all (request-cut bug), PR 1 none, PR 2 2-3 at the lateral-accel limit with fast speed rises; a shared-helper reorder (patch 05, separate PR) fixes those | ● fuzz | [13](docs/13_pr_evidence.md) |
| Patch 2: follow the wheel during an override | smaller command jump at handback (p90 0.6 → 0.2 m/s²), but in simulation only slightly less snap-back and slightly worse tracking | ○ feel experiment | [03](docs/03_patches.md), [12](docs/12_eps_model_and_simulation.md) |
| Patch 3: gradual yield (experiment) | blends the command toward the wheel from 40 to 150 driver torque, like the stock camera's ramp | ○ road test only | [03](docs/03_patches.md) |
| Patch 4: release LTA in hard driver turns (experiment) | LTA faults come with the wheel turning fast while LTA is requested (49 % of 150 °/s crossings, 0 of 1,318 when released); dropping the request while the driver turns hard covers 99.4 % of fault onsets in replay. First drive on the LKA car run on LTA (with patches 0-3): faults 11 → 0, 0 of 45 fast-wheel moments faulted | ◐ replay + one short drive | [03](docs/03_patches.md) |
| Stock LTA blending | Toyota's camera lowers `PERCENTAGE` from 100 to 0 between ~40 and ~100 driver torque and leaves `TORQUE_WIND_DOWN` at 100 | ● logs (request side) | [05](docs/05_stock_lta_messages.md) |
| Getting it merged | what comma asks for, precedents, the open #28847 question, PR plan | ● sources | [04](docs/04_upstreaming.md) |
| Road test plan | the drives and the injection test that would close the open points | | [06](docs/06_road_test_plan.md) |
| Tester guide | install on sunnypilot (the panda firmware must be rebuilt), what to watch, what to send back | | [11](docs/11_tester_guide.md) |
| EPS model and simulation | fitted EPS response (0.12° held-out RMS), catch-up simulation, `MAX_ANGLE_RATE` sweep | ◐ model | [12](docs/12_eps_model_and_simulation.md) |
| comma precedents, LTA history | ~17 angle / curvature limit PRs with what was asked for; every Toyota LTA PR since 2023 | ● sources | [09](docs/09_comma_precedents_and_lta_history.md) |
| How forks drive LTA | no field raises EPS authority; no closed loop on Toyota; the fork precedents for feedback and blending | ● code reads | [10](docs/10_how_forks_drive_lta.md) |
| PR evidence pack | every table and figure for the upstream PR in one page | | [13](docs/13_pr_evidence.md) |
| radard lead dropouts (openpilot longitudinal: openpilot master, sunnypilot, StarPilot 7.0) | radard (the same logic in openpilot master, sunnypilot and StarPilot 7.0) drops a radar-tracked lead while the camera is unsure: 6.2 dropouts ≥ 0.5 s per long-control hour [3.3, 10.0], some of them are leads leaving the lane, including the worst case; two holds with tester diffs: the 3 s lead hold (fixed 0.7 / 2 m / 3 s; driven) and, as an alternative to investigate, a lane hold (keep the radar lead while it stays within half a lane of the model's path) that bridges about twice the in-lane dropout time without holding more on cars that left (replay); measured on one RAV4 / ARS510 | ● logs, ◐ holds (replay) | [14](docs/14_radard_lead_dropouts.md) |
| LKA on StarPilot 7.0.3: low-pass patch and settings | a 1 Hz low-pass on the error feeding P and friction (RAV4 2022 only) calmed the command in simulation but on the road made the car overshoot at 0.5-0.7 Hz (a weave the driver felt): do not use; Highway Smoothing has no effect on this car (bypassed while the steering-limited flag is set, ~half the time); Lead Approach Buffer +0.5 m closest gap; Curve Speed Controller −20 % time at the torque limit | ● patch (road), ◐ settings (simulation) | [15](docs/15_lka_lowpass_and_starpilot_settings.md) |
| Closing on a slower lead (openpilot longitudinal, StarPilot 18c647e1) | the driver's brake takeovers while closing are mostly anticipation: plan and driving model both asked ~−0.2 m/s², the driver −1.3; a throttle gate does nothing (and `allow_throttle` is gone upstream, #39097); Relaxed (1.75 s on StarPilot) is the one setting that helps: +2.2 m when the driver braked, 10-15 % less hard braking; upstream gave Relaxed Standard's gap in #39440, so no upstream PR | ◐ sim + logs | [17](docs/17_closing_on_a_slower_lead.md) |
| Radar CAN filter guide (ocelot Pro + smart_dsu) | keeps stock AEB and radar leads with openpilot longitudinal on radar-ACC Toyotas; build, a firmware patch (the 2022 RAV4 edit as a switch, plus a heartbeat marker so a drive log shows what the board runs), an optional patch that copies the radar's own ACC frame to `0x543` so it stays in the logs under openpilot longitudinal, wiring, reflashing it over CAN from the comma (done once on a car), which forks use it (not upstream), and a log check that the board works | ● logs (2 cars) + source | [16](docs/16_radar_can_filter.md) |
| Dash: LTA icon and follow-up dots | 0x412 `LKAS_STATUS` 2 = green icon, `BARRIERS` 0 = highlight off, bit 38 = the three dots | ● on the dash | [07](docs/07_dash_lta_display.md) |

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

![LTA vs LKA](img/lta_vs_lka.png)

## Next steps

1. **Tester build** (maintainer, [11](docs/11_tester_guide.md#for-the-maintainer-building-the-test-branch)):
   - push the sunnypilot opendbc branch and a sunnypilot branch that builds on the device;
   - the tester drives phase 1 (patch 1) against a baseline.
2. **Road evidence** ([06](docs/06_road_test_plan.md)):
   - the tester's routes through `tools/`;
   - lateral maneuver reports, master vs patch;
   - ideally an injection test and a second (North American) RAV4 2023+.
3. **Upstream PRs** ([04](docs/04_upstreaming.md), [13](docs/13_pr_evidence.md)):
   - PR 1, patch 0 (bug fix): can go now;
   - PR 2, patch 1: opened as a draft and marked ready once the routes and reports are attached.
4. **Experiments:** after phase 1 looks good, patch 2 (handback feel) against phase 1, then patch 3 (gradual yield, which
   applies on top of patch 2) against patch 2.

## Patch map

| patch | what | opendbc master | sunnypilot master (testers) | sunnypilot + ARS510 `acc` opendbc branch | upstream |
|---|---|---|---|---|---|
| 0 | the angle follows the wheel while the request is cut (bug fix) | `00` | `30` | `19` | PR 1 |
| 1 | vehicle-model limits + engage gate | `01` | `31` | `20` | PR 2 |
| 2 | follow the wheel while the driver overrides (optional) | `02` | `32` | `21` | only with road evidence |
| 3 | gradual yield to driver torque (experiment, on top of 2) | `03` | `33` | `22` | fork experiment |
| — | shared helper: lateral-accel limit before the jerk limit (fuzz finding) | `05` | — | — | separate shared PR |
| 4 | release LTA while the driver turns the wheel hard (experiment, on top of 3) | — | — | — | fork experiment |
| — | dash LTA icon and follow-up dots | `10` (`10b` on top of 00-02) | — | — | separate |

## Layout

- `docs/`: one page per topic, numbered.
- `img/`: figures, made by `tools/lta_limits_figure.py`, `tools/radard_dropout_figures.py`, `tools/radard_lane_hold_figures.py` and `tools/lka_lowpass_figure.py`, plus dash photos.
- `patches/`:
  - `00`-`03`: opendbc LTA patches on opendbc master `66b40028`, as `git format-patch` files (00 + 01 are the upstream stack).
  - `30`-`33`: the same for sunnypilot master's opendbc (testers, 11); `19`-`22` for our sunnypilot opendbc branch that
    carries the ARS510 `acc` profile.
  - `10`-`11`: dash display patches.
  - `starpilot/40`-`43`: hand ports of patches 0-4 and 05 to StarPilot `testing` 29b703d2 (03).
  - `starpilot/50`: LKA error low-pass for the RAV4 2022 platform on StarPilot `testing` 3296da63; kept as a record, not recommended (it made the car weave on the road, 15).
  - `radard/`: the radard hold diffs for testers (14): `radard_lead_hold_*` (3 s hold; openpilot master, sunnypilot master, StarPilot 7.0.3) and `radard_lane_hold_*` (lane hold, the alternative; openpilot master, StarPilot 7.0.3). Apply one, not both.
- `data/summaries/`: the anonymised numbers behind every page. Raw drives stay private.
- `tools/`: extraction, analysis, safety replay and figure scripts, with a privacy check for this repo.

## Data

- **LTA car:** a 2025 RAV4 Hybrid on LTA, 71 drives: 15.3 engaged hours in all, 13.5 above 5 m/s, 9.1 with the driver not pressing and above 1 m/s.
- **LKA car:**
  - On LKA torque control: a RAV4 Hybrid whose steering ECU (EPS firmware `8965B42371`) upstream fingerprints as 2023 (LTA). It
    was run as the RAV4 2022 platform, 19.6 engaged hours.
  - On LTA: the same car for 13 min.
- **Stock camera:** 77 logs from four cars where the stock camera's LTA was active.
- **Anonymisation:** drives are referred to only as these groups. See [08](docs/08_data_and_methods.md).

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

Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). Run `python tools/check_privacy.py` before every commit.
