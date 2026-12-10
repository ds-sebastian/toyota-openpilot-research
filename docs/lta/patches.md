# Patches

Four opendbc patches, on opendbc master `66b40028` (2026-11-25), in [`patches/lta/`](../../patches/lta) (full map in the [LTA overview](README.md#patch-map) and [patches/README.md](../../patches/README.md)).
- **Patches 0 and 1 are the upstream stack** (PR 1 and PR 2).
- **Patch 2 is optional.** After the EPS-model simulation ([EPS model and simulation](eps_model_and_simulation.md)) it is a feel experiment, not a tracking improvement.
- **Patch 3 is a road-test experiment.**

**Sunnypilot ports** for testers ([tester guide](tester_guide.md)):
- `patches/lta/sunnypilot-master/30`-`33` on sunnypilot `master`'s opendbc (`6ae14e59`, synced to the same upstream commit). Toyota tests pass at
  every step, and sunnypilot's full suite passes on the tip.
- `patches/lta/sunnypilot-ars510/19`-`22` on our sunnypilot opendbc branch that carries the ARS510 `acc` profile. Same checks; `19` + `20` also
  apply to the source of sunnypilot's August 2026 opendbc.

| patch | changes | safety (panda) | evidence | |
|---|---|---|---|---|
| [00](../../patches/lta/opendbc/00_opendbc_lta_request_cut_follows_wheel.patch) request-cut fix | while the request is cut by ≥ 500 driver torque, send the measured angle (limiter gets the request's `lat_active`) | unchanged | 6 episodes / 17 blocked frames in 15.3 h fixed; controller-with-safety test | ● |
| [01](../../patches/lta/opendbc/01_opendbc_lta_vehicle_model_limits.patch) vehicle-model limits | rate table → `apply_steer_angle_limits_vm` / `steer_angle_cmd_checks_vm` | changed | replay, EPS step rates, EPS-model simulation | ◐ |
| [02](../../patches/lta/opendbc/02_opendbc_lta_follow_wheel_on_override.patch) follow the wheel on override | command = measured angle while driver torque ≥ 150 | unchanged | replay; simulation shows a small snap-back gain and a small tracking cost | ○ |
| [03](../../patches/lta/opendbc/03_opendbc_lta_driver_blend_EXPERIMENT.patch) gradual yield | command blends toward the wheel from 40 to 150 driver torque | unchanged | none offline | ○ |

Apply in an opendbc checkout: `git am patches/lta/opendbc/00_*.patch patches/lta/opendbc/01_*.patch` (then `02`, and `03` on top of 02, for the
experiments).

## Patch 0: the angle follows the wheel while the request is cut

- **The bug (upstream).** Above `MAX_USER_TORQUE` (500) the controller clears the STEERING_LTA request bits, but its angle
  limiter was given `CC.latActive` and kept rate-limiting toward the plan. Safety requires the measured angle while not
  requesting, so it blocked those frames: 6 episodes (17 frames) in 15.3 engaged hours on the LTA car.
- **The fix.** The limiter uses the same `lat_active` as the request bits (a one-word change).
- **The test.** `TestToyotaLtaController.test_driver_override_request_cut` drives the controller with libsafety in the loop.
  It fails on upstream and passes with the fix. The harness is reused by patch 1's engage test.

## Patch 1: vehicle-model lateral limits

The idea and the initial plan come from [smasher816](https://github.com/smasher816) (Rowan): swap `toyota.h` from `steer_angle_cmd_checks` to
`steer_angle_cmd_checks_vm`, with an `AngleSteeringParams` built from the RAV4's wheelbase, steer ratio and
`calc_slip_factor` ([LTA overview, Credits](README.md#credits)).

comma's 0.9.9 release post said other angle cars, "such as Toyota RAV4 2023+", would move to the vehicle-model angle limiting.
Tesla (opendbc #2298) and BYD use it. Toyota still uses the speed-breakpoint table from 2023.

**What it does**
- **Safety (`toyota.h`):**
  - calls `steer_angle_cmd_checks_vm`, with `.frequency = 50U` (adds the real-time rate check);
  - vehicle-model parameters of `TOYOTA_RAV4_TSS2_2023`, the only LTA platform: steer ratio 14.3, wheelbase 2.68986 m, slip
    factor −0.000786 (`calc_slip_factor`);
  - `max_angle`, the inactive-angle check, the torque wind-down checks and SecOC are unchanged.
- **Controller:** `apply_steer_angle_limits_vm` with `CarControllerParams.ANGLE_LIMITS` =
  `AngleSteeringLimitsVM(94.9461, MAX_ANGLE_RATE=1.0)`, `STEER_STEP = 2` set for angle-control cars (STEERING_LTA is sent at
  50 Hz), and `VehicleModel(get_safety_CP())`, built only for angle control.
  - **Engage gate:** LTA does not start steering while the last angle sent is beyond the lateral-accel cap. The panda checks
    each command's step from the last one it accepted (`desired_angle_last`), which while inactive is the wheel angle.
    - Without the gate: a command inside the cap is too large a jump from there, and one outside it is over the cap, so the
      panda blocks every frame until the wheel comes back.
    - Gating on the current wheel angle instead (the first version) still let a fast-returning wheel trip the step check.
      The second review caught that at 50 °/s and 35 m/s.
    - Once steering, it stays active.
  - **50 Hz:** the angle block runs on `self.params.STEER_STEP` (2 for angle control).
  - **Kept from the original:** the comment on the EPS's internal ~1500 units/s torque-rate limit.
  - The 1 °/frame (50 °/s) cap covers the 95th percentile of desired angle rate at every speed ([what limits LTA](what_limits_it.md)).
  - It is the knee of the simulated sweep: about 80 % of the uncapped catch-up gain, at wheel rates the EPS was seen to reach
    ([EPS model and simulation](eps_model_and_simulation.md)).
  - The panda allows the full vehicle-model step, as for Tesla and BYD.
- **Tests:**
  - **Safety:** the Toyota angle tests get BYD's lateral-accel and jerk limit tests, with 50 Hz timers. They fail with a wrong
    steer ratio, slip factor, wheelbase or frequency, or with any of the rate, accel or real-time checks removed (checked by
    mutation in the adversarial review).
  - **Controller with the safety in the loop** (`TestToyotaLtaController`, car tests).
    - Setup: the wheel starts beyond the cap and is brought back at 5, 50 and 100 °/s, at 15, 25 and 35 m/s, both
      directions, with torque-sensor offsets of 0 and ±3°.
    - Checks: every frame must pass the compiled safety, no request may be sent beyond the cap, and steering must start
      inside it.
    - It fails 54 cases without the gate, and 20 with a gate on the wheel angle.
  - **Platform guard:** `test_lta_platforms` (upstream) keeps RAV4 2023 the only angle platform, which `get_safety_CP`
    relies on.

**Limits it gives:** 3.6 m/s³ jerk and 3.6 m/s² lateral accel. In wheel-angle rate:

| speed | 5 m/s | 10 | 15 | 20 | 25 | 30 | 35 |
|---|---|---|---|---|---|---|---|
| current wind-up / unwind °/s | 15 / 18 | 13 / 17 | 11 / 16 | 9.4 / 14 | 7.5 / 13 | 7.5 / 13 | 7.5 / 13 |
| patch 1 °/s (cap 50) | 50 | 50 | 41 | 26 | 19 | 15 | 12.7 |

- **Slip factor matters:** without it the limits at 30 m/s would be 1.7× lower.
- **Steer ratio:** the stock 14.3 is used, as in `CarSpecs`, where paramsd learns 16.4-17.5 on the LTA car. The angle limits
  are therefore about 15 % tighter than with the learned ratio, and the 3.6 m/s² cap is about 3.05 m/s² in true lateral accel.

**Effect, replayed open loop on the LTA car's drives:**

| speed m/s | frames cut by > 0.5 m/s², current | patch 1 | patch 1 + 2 |
|---|---|---|---|
| 0-5 | 0.33 % | 0.03 % | 0.10 % |
| 5-10 | 1.76 % | 0.33 % | 0.60 % |
| 10-15 | 2.81 % | 0.13 % | 0.52 % |
| 15-20 | 0.16 % | 0 | 0.11 % |
| ≥ 20 | ≤ 0.01 % | 0 | ≤ 0.06 % |

Patch 2 adds "cuts" by design: while the driver overrides, the command follows the wheel instead of the plan.

**Safety checks**
- **Replay through the safety.** Patch 1 alone: 0 of 2,753,634 engaged LTA frames rejected
  ([`lta_vm_replay_patch1_only.json`](../../data/summaries/lta_vm_replay_patch1_only.json)); the replay does not model the
  request cut, so patch 0 is covered by its unit test instead. 2,753,634 engaged LTA frames from patch 1 + 2, run through the patched compiled safety (libsafety)
  with wheel speeds rebuilt from the logged `vEgo` (the speed the controller used) and the logged torque-sensor angles,
  on a synthetic 20 ms clock: 0 rejected. The real-time check is covered separately from the logged frame timing.
- **Real-time check.** The logged 0x191 timing peaks at 14 frames per 250 ms against the new limit of 16.
- **Lateral-accel cap never bound.** Peak demand was 85 % of the cap, and 919 engagement starts reached at most 70 %. That
  includes the 1.6-4.1° torque-sensor offset, which the panda cannot see.
- **Test suites:**
  - Toyota safety tests pass, and coverage is 100 % line and branch.
  - Mutation test: 1,904 of 1,904 mutants killed.
  - The full opendbc suite passes, including the new controller test.
  - comma's route test (`test_models` on the RAV4 2023 CI route) passes 7 of 7.
  - ruff, ty and MISRA are clean.
  - The sunnypilot ports (`patches/lta/sunnypilot-ars510/19`-`22`) pass sunnypilot's Toyota tests at every step and its full suite on the tip.
  - **Torque-control Toyotas are untouched.** Driven with the same random control sequence, their sent CAN is byte-identical
    with and without the patches (RAV4 2022, Corolla TSS2, Camry TSS2); only the RAV4 2023 changes. No RAV4 2023 route is
    in openpilot's process replay, so no expected diff there.
- **Real-car offsets.** An independent probe in the adversarial review drove libsafety with the controller's output for
  300 random trials at 0-40 m/s with ±4.5° sensor offsets: 0 of 30,000 frames rejected.

**Risks a reviewer will raise**
- **Engaging past the cap: handled.** The engage gate waits until the wheel is inside the cap. Tesla and BYD don't have this;
  the community PR opendbc #2746 tries a generic fix in the shared code. It was never needed in the 919 recorded
  engagements (worst 70 % of the cap).
- **The panda is looser at low speed.**
  - With its 1 m/s speed fudge, the panda allows about 158 °/frame below 2 m/s, 40 at 3 m/s, 10 at 5 m/s and 2.1 at
    10 m/s, against 0.27-0.36 °/frame before.
  - The 1 °/frame cap is controller-only, as for Tesla and BYD (whose controllers cap at 5 °/frame).
  - `max_angle` (94.9°) is still only enforced while inactive, as before. A shared hardening (enforce `max_angle` while
    active in `steer_angle_cmd_checks_vm`) would cover all vehicle-model cars and belongs in its own PR.
- **Highway: the panda allows more, the controller sends the same.** The wind-up step allowed at 20-35 m/s is 1.7-2.8× the
  old table's (0.56 vs 0.20 °/frame at 20 m/s) and symmetric. The old asymmetric up/down jerk (about 2.0 up, 3.5 down m/s³ at
  75 mph) is gone. The stock 14.3 steer ratio against the learned ~16.8 keeps about 15 % of physical margin.
- **Oscillation.** In #28847 sshane also wrote that the lower table at full torque felt like the less oscillating `SETME_X64` setting he tried on his Camry. Above 20 m/s patch 1 changes
  little in practice, because the table bound on about 1 % of frames there. Below 15 m/s, faster commands could bring that
  oscillation back. That needs a road check.
- **One car.** The EPS evidence comes from one 2025 RAV4 Hybrid. North American and Japanese builds handle driver torque
  differently (openpilot #30109).

## Patch 2: follow the wheel while the driver overrides

```python
steering_angle = CS.out.steeringAngleDeg + CS.out.steeringAngleOffsetDeg
apply_angle = actuators.steeringAngleDeg + CS.out.steeringAngleOffsetDeg
if abs(CS.out.steeringTorque) >= self.params.MAX_LTA_DRIVER_TORQUE_ALLOWANCE:
  apply_angle = steering_angle
```

- **Why:** while torque is wound down (driver ≥ 150), the command kept tracking the plan, so torque came back with the EPS
  pulling the wheel toward a stale angle ([what limits LTA](what_limits_it.md)).
- **Effect on the command, replayed:** the step at torque return, p50 / p90 / p99:

  | speed | current | patch 1 | patch 1 + 2 |
  |---|---|---|---|
  | 5-15 m/s | 0.14 / 0.61 / 2.02 | 0.12 / 0.36 / 0.87 | **0.04 / 0.19 / 0.57** m/s² |
  | 15-40 m/s | 0.20 / 0.58 / 1.30 | 0.19 / 0.55 / 1.17 | **0.07 / 0.20 / 0.49** |

- **What this does and does not show:**
  - The smaller gap is partly true by construction: the command is near the wheel when torque returns.
  - What is not shown offline is the closed-loop result, whether drivers re-override less.
  - The logs show re-overrides rising from 75 % to 87 % as the step grows past 0.8 m/s², which supports the direction.
- **Return to the plan is faster, not slower:** the command-to-plan gap 0.2 s after torque returns is p99 0.70 m/s² (current
  1.73); after 0.5 s it is 0.38 m/s² (current 1.72). Patch 1's faster limits carry the command back to the plan
  ([`lta_handback_return.json`](../../data/summaries/lta_handback_return.json)).
- **Effect on the wheel, [EPS-model simulation](eps_model_and_simulation.md).**
  - The command step mostly disappears in the EPS's own 0.38 s response.
  - Peak lateral jerk after the return falls only modestly (p99 1.85 → 1.75 m/s³ at 3-15 m/s, 2.67 → 2.31 above 15 m/s).
  - Wheel error to the plan over the next second rises slightly (p90 0.191 → 0.210 and 0.244 → 0.269 m/s²).
  - So patch 2 trades a little tracking for a little smoothness. Whether drivers prefer it is a road question, and it is not
    proposed upstream without that evidence.
- **Cost:** in the 22 % of override frames where the wheel is short of the command, following the wheel moves the command away
  from the plan until the driver lets go.
- **Precedent:** none upstream for this exact rule. Angle cars whose EPS drops out on override (Tesla, PSA) command the
  measured angle while inactive, which is the same idea.

## Patch 3 (experiment): yield gradually

```python
driver_blend = np.interp(abs(CS.out.steeringTorque), [40, 150], [0., 1.])
apply_angle += driver_blend * (steering_angle - apply_angle)
```

- **What it does:** the command gives way in proportion to the driver's torque. At 66 units, the LTA car's median hand torque,
  it moves a quarter of the way to the wheel. Full torque stays on until the 150 cut, where it equals patch 2.
- **Where it comes from:** the stock camera's `PERCENTAGE` ramp (40-100, 05), applied to the angle instead of to torque.
- **Precedents for scaling with driver torque:** Nissan scales LKAS max torque, and VW MEB interpolates steering power between
  a driver-torque allowance and a maximum. Both are torque-side.
- **Aim:** break the stiff-then-limp loop that makes LTA drivers press 70-90 % of curve time ([LTA vs LKA](lta_vs_lka.md)).
- **Status:** untested. It needs a road test with pressing time, torque-cut share and lane position compared with patch 1 + 2.
- **No offline estimate is possible**
  ([`lta_patch3_estimate.json`](../../data/summaries/lta_patch3_estimate.json), `tools/lta_patch3_estimate.py`).
  - A linear fit of EPS torque on LTA frames gives only 1.7 torque units per degree of command-to-wheel gap (R² 0.48),
    dominated by lateral-accel load and the driver's own torque.
  - So the "stiff hold" the driver feels is not a simple angle-error torque in this data, and its change under patch 3
    cannot be predicted from logs.
- **openpilot-side risk:** for Toyota, openpilot flags angle saturation when \|desired − measured\| > 2.5° for `steerLimitTimer`
  while the driver is not pressing. A resting hand below the pressed threshold now moves the wheel off the plan by design, so
  the road test must count steer-saturated alerts.

## Patch 4 (experiment): release LTA while the driver turns the wheel hard

**Why.** Every recorded LTA fault ("Steering Assist Temporarily Unavailable") came while LTA was requested and the driver
turned the wheel fast, usually through an intersection, far past the 94.9° LTA can command. When the wheel crosses 150 °/s:
- with LTA requested, the EPS faults within 0.5 s in 49 % of cases on the LTA car (998 crossings) and 24 % on the LKA car
  on LTA (33);
- with LTA released, 0 of 1,318 and 0 of 13.

**What it does (controller only).** While driver torque is at least 60 and the wheel turns at least 75 °/s or sits past
90°, the controller drops the LTA request, keeps it dropped 0.5 s after, then resumes through the engage gate.
- openpilot's own LTA commands stay below 50 °/s, so a 75 °/s wheel with the driver's hands on it is the driver.
- The 60-torque condition keeps it from ever releasing with hands off. That matters because openpilot can hold 90-95° by
  itself in tight low-speed turns.
- The panda safety is unchanged: with the request off it already accepts the measured angle clamped to ±94.9°.

**Evidence** ([`lta_release_rule.json`](../../data/summaries/lta_release_rule.json), `tools/lta_release_rule.py`):
- **Coverage:** releases ahead of 99.4 % of the LTA car's 535 fault onsets and all 11 on the LKA car.
- **Cost:** released 6 % of engaged time on the LTA car (about 100 times per hour, all at turning speeds) and 16 % on the
  LKA car's one drive. LTA comes back within 0-0.06 s.
- **Limit:** releasing once the wheel is already fast still faulted in 6 of 42 cases, against 49 % when requested. Expect
  far fewer faults, not none.
- **Checks:** scenario tests with the compiled safety in the loop (intersection turn, hands-off 92°, highway nudge; both
  directions; offsets 0 and ±3°) all pass with 0 blocked frames; fuzz 0 / 200 in all three configurations with patch 05.
- **Road (one short drive, the LKA car on LTA, patches 0-4 + 05):**
  - LTA faults fell from 11 in the previous drive (patches 0 + 1) to 0.
  - The wheel crossed 150 °/s 45 times while active with no fault (before: 8 of 33).
  - LTA was released 33 times with no fault on resuming, and handbacks were smooth.
  - The driver called it "a much better experience".

**What none of the patches change: the EPS ceiling in tight turns.** With hands off and full torque requested, once the
wheel stops following, the EPS delivers about 0.7-1.3 m/s². It stalls below openpilot's 1,500 torque cut on both cars:
- the LTA car: p50 0.72 m/s² at 8-11 m/s;
- the LKA car on LTA: p50 0.73 m/s² at 8-11 m/s and 1.21 m/s² at 11-14 m/s.

So tighter low-speed curves (1.5-2.5 m/s²) need the driver's help on LTA. The limit is in the EPS's LTA mode, and no
openpilot-side setting is known to raise it.

## StarPilot ports

StarPilot's Toyota code differs from upstream and sunnypilot, so the patches were ported by hand to StarPilot `testing`
29b703d2, in [`patches/lta/starpilot/`](../../patches/lta/starpilot):
- `40`: patches 0 + 1 (with the panda firmware rebuilt from the patched `toyota.h`);
- `41`: patches 2 + 3;
- `42`: patch 4;
- `43`: patch 05.

These are diffs against that commit, applied in order.

## openpilot side

For Toyota, openpilot does not use the sent angle (`actuatorsOutput`) for control. `steer_limited_by_safety` only feeds the
saturation check on Tesla and Hyundai, so patches 1 and 2 change nothing in openpilot's own logic. Saturation on Toyota uses
desired against measured angle and is suspended while the driver presses.

## Tried and rejected

| idea | result |
|---|---|
| Keep full torque while the driver pushes the same way as the EPS | the EPS motor torque includes power assist, so the sign does not separate fighting from helping. By wheel position, only 22 % of curve overrides are true agreement, and briefly. Needs a safety change for little gain. |
| Raise the 150 driver allowance | the stock camera yields from ~40. A higher allowance makes the stiff hold fight harder. Safety change, no evidence it helps. |
| Use `PERCENTAGE` < 100 | the stock camera does, but what the EPS does with it is unobserved; panda does not check it. Needs an injection test ([road test plan](road_test_plan.md)). |
| `SETME_X3` other values | 1 is the TSS 2.5 value (≈ 3000 torque per comma), 3 would lower it; 0 / 2 untried. |
| Raise the 1500 EPS torque cut | binds ≤ 0.21 % of frames. |
| Debounce the driver-torque cut to the panda's sample window | the cut chatters: 26,384 cut episodes, median 80 ms, 39 % ≤ 40 ms, median gap 180 ms. But the ≤ 40 ms blips are only 4 % of cut time and remove at most ~60 torque units each (EPS ramp 1500 units/s), while a debounce adds up to 100 ms of resistance at real override starts. Not adopted. |
| Closed-loop angle correction (P on yaw error) | `latcontrol_angle` is open loop upstream; tracking below 1 Hz already matches LKA. It would be an openpilot change, not opendbc. |
| Filter the command (Nissan style) | the wheel jitter is equal on LTA and LKA (0.22°). |
