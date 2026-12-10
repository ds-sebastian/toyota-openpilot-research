# Getting LTA changes merged upstream

What comma asks for, what precedents show, where the Toyota change stands, and the plan. Sources were checked with
`gh` on 2026-11-28; Discord was not searched.

## Written rules

| source | requirement |
|---|---|
| [openpilot CONTRIBUTING](https://github.com/commaai/openpilot/blob/master/docs/CONTRIBUTING.md) | clear goal, every line serves it, how it was tested, "if you've improved your car's tuning, post before and after plots", CI green; no "negative expected value" PRs ("first getting a failing test merged" lowers the risk) |
| [opendbc PR template](https://github.com/commaai/opendbc/blob/master/.github/pull_request_template.md) | validation: dongle ID and route, "ideally recorded with the exact branch of your pull request" |
| [opendbc safety](https://github.com/commaai/opendbc#safety-model) and `opendbc/safety/tests/test.sh` | MISRA C:2012, 100 % line **and branch** coverage, mutation test, per-variant safety tests |
| [opendbc car porting checklist](https://github.com/commaai/opendbc/blob/master/docs/CAR_PORTING_CHECKLIST.md) | limits match the platform and the safety; high steering rates and request transitions cause no EPS faults; tuning checked across speeds for oscillation, lag, saturation; `actuatorsOutput` matches what is sent |
| [openpilot SAFETY.md](https://github.com/commaai/openpilot/blob/master/docs/SAFETY.md) | actuators within reasonable limits; ISO 11270 / ISO 15622 |
| [`tools/lateral_maneuvers`](https://github.com/commaai/openpilot/tree/master/openpilot/tools/lateral_maneuvers) | on-device steps and 0.5 Hz sines at 20 and 30 mph, HTML report; comma hosts reports for PRs (used in opendbc #3405) |

## What maintainers asked for on similar PRs

| PR | change | what got it merged |
|---|---|---|
| [opendbc #2115](https://github.com/commaai/opendbc/pull/2115), [#2298](https://github.com/commaai/opendbc/pull/2298) (Tesla, 2025) | the vehicle-model angle safety | a plot of the lateral accel lost without the model; review demanded real-time checks ("what happens if I send the steer command at 100Hz?") and branch coverage |
| [opendbc #1762](https://github.com/commaai/opendbc/pull/1762) Tesla lower jerk | jerk limit | jerk-vs-speed plots, stock system angle rates from a route |
| [opendbc #1394](https://github.com/commaai/opendbc/pull/1394) Ford low-speed rates | raised the low-speed rate ~2× "to match the EPS's limits" | EPS-limit arithmetic, plot of the EPS limiting openpilot |
| [opendbc #1852](https://github.com/commaai/opendbc/pull/1852) Ford max curvature | lateral accel cap | injection route, peak accels, an explained surviving mutant |
| [opendbc #3405](https://github.com/commaai/opendbc/pull/3405) Ford native curvature (2026) | Ford to accel/jerk-space limits | test drive, master vs branch lateral maneuver reports; sshane: "What is that in accel/jerk space?", "we want to get rid of anything in curvature/angle space and use lat accel space" |
| [opendbc #2859](https://github.com/commaai/opendbc/pull/2859) Toyota EPS fault (2026) | 18 → 17 frames | per-platform routes plus a mechanism |
| [opendbc #2745](https://github.com/commaai/opendbc/pull/2745) / [#2746](https://github.com/commaai/opendbc/pull/2746) | engaging above the vehicle-model accel cap gets blocked | sshane: write the test that catches it first (#2746 still open) |

The CI "car behavior report" diffs only `CarState`, so limit changes such as #3405 show "0 changed". Do not cite it as
evidence.

## The Toyota history that a reviewer will remember

- [openpilot #28735](https://github.com/commaai/openpilot/pull/28735) and [#28847](https://github.com/commaai/openpilot/pull/28847)
  (2023) set the current table. In #28847 sshane wrote that the EPS on a TSS 2.5 vehicle "limits jerk to 2.0 m/s^2 [sic] up so it doesn't
  make sense to try to request more", from an injection test (the PR names a TSS 2.5 vehicle; a comment about `SETME_X64` mentions his Camry). He also wrote that with the lower limits and full torque "it
  feels similar to varying SETME_X64", meaning less oscillation.
- [#28848](https://github.com/commaai/openpilot/pull/28848): sshane called speed-interpolated rate checks plus a torque limit "super
  complicated to do cleanly in panda". That is an argument for replacing the table with the vehicle model.
- [openpilot #30109](https://github.com/commaai/openpilot/pull/30109) (enabled LTA, Dec 2023): North American and Japanese-built 2023
  RAV4s handle driver torque differently; driver-torque safety was added for that.
- [openpilot #29896 / #29978](https://github.com/commaai/openpilot/pull/29978): LKA on the Japanese RAV4 2023 was whitelisted and
  reverted because the stock camera uses LTA ("almost like using an undocumented steering command").
- [blog.comma.ai/099release](https://blog.comma.ai/099release/): "Our other angle-control cars will be moved over to this new
  angle limiting safety scheme soon, such as Toyota RAV4 2023+, Ford vehicles, and Nissan vehicles." Ford has moved (#3405);
  a community Nissan PR (opendbc #2774) was closed without a maintainer comment; Toyota has not moved, and no public reason
  was found.

## Where our patches stand

| requirement | patch 1 (vehicle-model limits) | patch 2 (follow the wheel) |
|---|---|---|
| goal in accel/jerk space | ● 3.6 m/s³ / 3.6 m/s², comma's constants | n/a (a handback fix) |
| plots | ● [limits](../../img/lta_limits.png), [EPS rates](../../img/lta_eps_step_rates.png) | ● [return steps](../../img/lta_torque_return.png) |
| safety tests, coverage, mutation, MISRA | ● 324 Toyota tests, 100 % line + branch, 1904/1904 mutants killed, MISRA clean | ● no safety change |
| real-time check | ● 50 Hz, logged timing peaks at 14 per 250 ms window against the limit of 16 | n/a |
| replay against the safety | ● 0 of 2.75 M frames rejected | ● same run |
| comma's route test (`test_models`, RAV4 2023 CI route) | ● 7 / 7 pass | ● |
| where the wheel goes, not just the command | ◐ EPS-model simulation: low-speed catch-up error 1 s after the event roughly halved ([EPS sim](eps_model_and_simulation.md)) | ◐ slightly worse tracking, slightly less snap-back ([EPS sim](eps_model_and_simulation.md)) |
| highway unchanged | ● command differs > 1 CAN unit on 0.8 % of frames above 20 m/s; jitter 0.148° → 0.150° | n/a |
| other Toyotas unchanged | ● torque-control platforms send byte-identical CAN; no RAV4 2023 route in openpilot process replay | ● |
| rebut #28847 ("EPS limits jerk") | ◐ EPS-driven wheel rates 19-26 °/s p90 on one car, not an injection test | n/a |
| route on the PR branch | ○ missing | ○ missing |
| lateral maneuver reports, master vs branch | ○ missing | ○ optional |
| NA and JP RAV4 variants | ○ one car (a 2025 Hybrid) | ○ |
| no EPS faults at the new rates | ○ missing | n/a |
| oscillation at low speed (the #28847 remark) | ○ missing | n/a |

## One PR or a stack?

**A stack of two PRs, then optional ones.**

- **PR 1, the request-cut fix (patch 0).** A real upstream bug, one word plus a test, standalone.
  - It also brings in the controller-with-safety test harness, so PR 2's engage test is a small addition.
  - Reviewers asked about scope twice in our own reviews; this keeps the limits PR focused.
- **PR 2, the vehicle-model limits (patch 1).** One PR, because the safety, the controller and the tests have to ship
  together:
  - safety alone: the panda allows commands the controller never sends, and a reviewer would ask what it is for;
  - controller alone: the controller sends commands today's panda rejects.

  comma's own moves to these limits were single PRs: Tesla #2115, Ford #3405, and the BYD port with vehicle-model safety
  from the start. The diff is small (about 160 lines, two thirds of it tests).

**Patch 2 is not stacked on it.** The simulation does not show a tracking benefit ([EPS model and simulation](eps_model_and_simulation.md)), so it goes upstream only if road
data shows drivers feel the difference, as its own PR. **Patch 3 stays in forks.**

## Adversarial review: what a maintainer would push back on, and what changed

An independent review of patch 1 (strict-maintainer framing, code only, nothing from our conclusions):

| finding | severity | resolution |
|---|---|---|
| engaging with the wheel beyond the lateral-accel cap: the safety blocks every frame until the driver brings it back | blocker | engage gate in the controller; the controller-with-safety test fails without it (54 cases) |
| panda much looser at low speed; `max_angle` not enforced while active | should-fix | documented in 03; shared hardening proposed as a separate PR |
| "covers the 95th percentile" is no reason for `MAX_ANGLE_RATE = 1.0` | should-fix | justified by the EPS-model sweep knee and the EPS rates seen on the road (12, 01) |
| "unchanged above 20 m/s" overstated | should-fix | commit message now states the 1.7-2.8× wind-up step and the loss of up/down asymmetry |
| torque-sensor offset skews the lateral-accel cap | should-fix | comment in `toyota.h`; offset sensitivity in 01 (cap binds on 0.0003 % of frames even with +4° extra) |
| nothing guards "RAV4 2023 is the only LTA platform" | should-fix | upstream `test_lta_platforms` already does; referenced in the comment |
| (second review) the gate checked the wheel angle, but safety checks the step from the last command it accepted: a fast-returning wheel (50 °/s at 35 m/s) still got frames blocked | blocker | gate on the last angle sent; test now covers 5 / 50 / 100 °/s returns and ±3° offsets (fails 20 cases with the old gate) |
| (second review) the `lat_active` fix is a separate bug fix | should-fix | split into its own PR (patch 0) with its own test |
| (second review) dead `continue` in the jerk test; angle block on `frame % 2` while `STEER_STEP` is 2; "a few degrees" unquantified | should-fix / nit | removed; `STEER_STEP`; "up to ~4 degrees" |
| (second review) `MAX_ANGLE_RATE` reason needs a number | should-fix | every recorded LTA fault followed a wheel rate ≥ 100 °/s ([what limits LTA](what_limits_it.md)); the comment says so |
| (third review, then our own fuzz) fuzz with the safety in the loop, 300 seeds × 3000 frames | — | base fails 300 / 300 during the request cut (PR 1 fixes it); PR 2: 2-3 / 300 at the lateral-accel limit with ~9 m/s² speed rises, from the shared helper's clip-after-rate-limit; patch 05 (shared, separate PR) reorders it: 0 / 300 |
| (third review) clip-after-rate-limit in the shared helper exceeds the cap while accelerating at the limit (≥ 7 m/s² to hit the safety) | should-fix | documented in the PR 2 message; shared code, a separate change |
| (third review) commit-message numbers mixed controller and safety values (0.36 vs 0.30 wind-up) | should-fix | corrected |
| (third review) why is the gate Toyota-only; PR 2 depends on PR 1's harness | should-fix | answered in the PR 2 body; "stacked on PR 1" stated |
| (third review) `setUp()` in a subTest loop; redundant term; harness doesn't feed driver torque to the safety | nit | `_reset()` helper; removed; driver torque fed |
| nested `class LTA` has no precedent; vehicle model built for every Toyota | nit | `ANGLE_LIMITS` at top level with `STEER_STEP = 2` for angle cars; vehicle model only for angle control |
| `CC.latActive` vs `lat_active` mismatch (pre-existing) | nit | limiter uses `lat_active` |
| deleted comment on the EPS torque-rate limit; hard-coded 17.452007 in a test; missing TODO | nit | restored / `self.DEG_TO_CAN` / TODO added |

## Plan

1. **Road test first** ([road test plan](road_test_plan.md)). It covers the missing items: an LTA car runs patches 0 + 1 with lateral
   maneuver mode at 20 and 30 mph, plus normal driving with engagements and overrides at 5-15 m/s. An injection-style test
   then confirms what the EPS does with faster commands and that it does not fault.
2. **PR 1: "Toyota: LTA angle follows the wheel while the request is cut"** (patch 0). Can go first, with no road test:
   the bug and the fix are shown by the unit test with the safety in the loop.
3. **PR 2: "Toyota: vehicle model lateral limits for LTA"** (patch 1).
   - Framing: comma's 0.9.9 plan, the lateral-accel-space goal from #3405, and simpler safety than the #28848 table.
   - Body: the limits plot; the census table (where the table binds, how much it costs); the EPS step-rate table and a route;
     the test results; the lateral maneuver reports.
   - Mention the engage gate (with its controller-in-the-loop test) and link the generic attempt #2746.
   - Credit smasher816 for the idea and initial plan: in the PR body, and as a `Co-authored-by` trailer if they share a commit
     email (otherwise a `Suggested-by:` line in the commit message).
4. **Shared PR, any time: "lateral: apply the vehicle model lateral accel limit before the jerk limit"** (patch 05).
   A 4-line reorder in `apply_steer_angle_limits_vm` (Tesla, BYD, Toyota). Fuzz evidence: 2-3 / 300 → 0 / 300 on PR 2.
   Tesla and BYD tests pass.
5. **PR 3, only with road evidence: "Toyota: LTA follows the wheel while the driver overrides"** (patch 2).
   - Framing: a stale command that the EPS snaps to when torque returns.
   - Evidence: before / after routes with the handback step and driver re-override rates.
6. **Patch 3 stays a fork experiment** until a road test shows lower pressing time. If it does, propose it with the stock
   camera's `PERCENTAGE` curve as the precedent ([stock LTA messages](stock_lta_messages.md)).
7. **Forks.** sunnypilot and StarPilot carry Toyota LTA code like upstream's, but their opendbc trees differ, so forks need
   ports (sunnypilot master: `patches/lta/sunnypilot-master/30`-`33`; ARS510 branch: `patches/lta/sunnypilot-ars510/19`-`22`).
8. **Process.** Open as drafts. Mark them ready only when routes and reports are attached; maintainers ask for "100% ready"
   before a review ping (opendbc #2503). The opendbc PR template asks for the dongle ID and route of the test drive.

## Draft PR 1 body

```
Toyota: LTA angle follows the wheel while the request is cut

Above MAX_USER_TORQUE the STEERING_LTA request bits are cleared, but the angle limiter was given CC.latActive and
kept rate limiting toward the desired angle. Safety requires the measured angle while not requesting, so it blocked
those frames (6 episodes, 17 frames in 15.3 engaged hours on a RAV4 2025). Use the same lat_active as the request bits.

Adds TestToyotaLtaController, which drives the car controller with the safety in the loop; the new test fails before.
```

## Draft PR 2 body

```
Toyota: vehicle model lateral limits for LTA

Stacked on #<PR 1> (reuses its controller-with-safety test harness).

Moves the RAV4 2023+ (LTA) from the speed-breakpoint angle table to steer_angle_cmd_checks_vm /
apply_steer_angle_limits_vm, as planned in the 0.9.9 release ("such as Toyota RAV4 2023+"): 3.6 m/s^3 jerk and
3.6 m/s^2 lateral accel from the TOYOTA_RAV4_TSS2_2023 vehicle model, 50 Hz real time check, 1 deg/frame
controller cap.

Idea and initial plan: smasher816 (https://github.com/smasher816).

Why: below 15 m/s the table (15 -> 11 deg/s) cuts the command on 8-35 % of engaged frames (up to 1.5 m/s^2 at p99),
almost all in catch-ups right after engaging or after an override. Above 20 m/s it binds on ~1 % of frames.
In the fastest tenth of torque returns with a gap to close, the EPS moved the wheel at 19-26 deg/s, so the table
is not the EPS limit.

Behaviour notes:
- low speed: safety allows ~10 deg/frame at 5 m/s (old 0.30 up / 0.36 down), like Tesla/BYD; the 1 deg/frame
  controller cap keeps commands at half the lowest wheel rate LTA faults were seen at in the logs (>= 100 deg/s,
  driver-driven)
- 20-35 m/s: safety allows a 1.7-2.8x larger, symmetric wind-up step; unwind ~3 % tighter above 33 m/s; the sent
  command differs from the table's on 0.8 % of highway frames
- the controller doesn't start steering while the last angle sent is beyond the lateral accel limit (otherwise
  safety blocks every frame until the wheel comes back). Tesla's EPS gates engagement on hands-on state; Toyota has
  no equivalent, so the controller waits. Tested with the safety in the loop at 5-100 deg/s wheel returns and +-3 deg
  offsets. A generic version could live in apply_steer_angle_limits_vm (see #2746)
- the shared helper clips to the lateral accel limit after the rate limit, so accelerating at the limit can exceed
  the 1 deg/frame cap; reaching the safety's jerk limit that way takes >= 7 m/s^2 of acceleration

Validation: <route on this branch>, lateral maneuver reports master vs branch <links>.
Safety tests with 100 % line and branch coverage, mutation test clean, test_models on the RAV4 2023 route.
Replay of the new limits over 15.3 engaged LTA hours through the new safety: 0 rejected frames; a 300-seed
randomized controller + safety fuzz (300 seeds, speed, angle, offset, driver torque, lat / controls toggling):
2-3 / 300 seeds rejected, all at the lateral accel limit while accelerating ~9 m/s^2, from the shared helper's
clip-after-rate-limit (separate PR: <lateral: apply the lateral accel limit before the jerk limit>, 0 / 300 with it).
```
