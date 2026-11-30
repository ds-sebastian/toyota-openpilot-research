# 15 LKA on StarPilot 7.0.3: a calmer-steering patch, and which settings help this car

StarPilot 7.0 / 7.0.3 steer this RAV4 on LKA (torque control) with a busier wheel than the older StarPilot builds did. This
page tests, in closed-loop simulation, one small controller patch and four StarPilot settings that might calm the wheel or
improve following and curves. Numbers: [`lka_lowpass_and_settings.json`](../data/summaries/lka_lowpass_and_settings.json);
figure: `tools/lka_lowpass_figure.py`; unit test: `tools/lka_error_lowpass_test.py`; diff:
[`patches/starpilot/50_starpilot_3296da63_lka_error_lowpass.patch`](../patches/starpilot/50_starpilot_3296da63_lka_error_lowpass.patch).

**Scope.** One RAV4 Hybrid run as the 2022 platform (`TOYOTA_RAV4_TSS2_2022`), StarPilot `testing` 3296da63 (7.0.3), LKA,
openpilot longitudinal with the radard lead hold from [14](14_radard_lead_dropouts.md). Everything here is simulation
(◐ at best) until it is driven.

## Summary

| option | result in simulation | verdict |
|---|---|---|
| **1 Hz error low-pass (patch 50)** | steering command ×0.72, wheel motion ×0.88, tracking slightly better | ◐ the one change that calms the wheel; needs a drive |
| Highway Smoothing 30-50 % | no effect: the smoother stays bypassed on this car | ◐ leave it; moot on the current controller |
| Lane Centering | on: command and wheel ×1.01 | ◐ off is slightly calmer; its centring is not judged here |
| Lead Approach Buffer | +0.5 m closest gap, peaks unchanged, a few s/h more gentle braking | ◐ low risk, small benefit |
| Curve Speed Controller | −20 % time at the steering torque limit, ~3 s/h lost, small slowdowns | ◐ low risk, small benefit |

## Why the wheel is busier on 7.0 / 7.0.3 (● logs, ◐ replay)

The older StarPilot builds that felt calm ran StarPilot's NNFF controller (a neural feed-forward model for this car), not
the classic torque law. 7.0.3 runs StarPilot's classic law (`HKGShapedTorquePolicy`, logged `torqueState.version` 2), and it
is about as busy as 7.0's standard law: logged 1-5 Hz command 41 CAN units on 7.0.3, 46 on 7.0, 23 on an NNFF build (hands-off,
≥ 20 m/s, different roads). In simulation, NNFF was calmer mostly because it tracked less of the 0.1-0.5 Hz request. 7.0.3 has
no NNFF.

## The patch: low-pass the error that feeds P and friction (◐ simulation)

The classic law feeds the error between requested and measured lateral acceleration into P, the friction term and the
integrator. Patch 50 passes it through a 1.0 Hz first-order low-pass before P and friction. The integrator keeps the raw
error, so steady offsets are corrected as before; feedforward is unchanged. It is enabled only for
`TOYOTA_RAV4_TSS2_2022` (one list in `generic_torque_policy.py`); every other car runs the unchanged path. About 35 lines,
Python only, no car, panda or safety code.

![options](../img/lka_lowpass_options.png)

**Results** (hands-off windows at ≥ 24 m/s, 89 windows; ratios against the current setup, 90 % segment-block bootstrap):
- **Steering command (1-5 Hz):** ×0.72 [0.70, 0.73].
- **Wheel motion (1-5 Hz):** ×0.88 [0.86, 0.90]. In curves (20 windows): command ×0.76, wheel ×0.90.
- **Tracking:** low-frequency delivery +0.020 [+0.017, +0.025], i.e. slightly better, not worse.
- **Robustness:** no instability up to 3× plant gain or +0.4 s extra delay; the ranking holds under four plant and
  disturbance assumptions.

**Fidelity.** The simulated current controller reproduces the logged 7.0.3 drives (command 40.9 vs 40.2 logged, wheel
0.094 vs 0.086°, delivery 0.90 vs 0.95; windows not used for the plant fit). The patched code matches the simulated
variant to 1e-9, and `tools/lka_error_lowpass_test.py` (3/3) checks that it is off for other cars, reduces to the unpatched
path with the filter made transparent, and filters P only.

**Limits.** The model's plan is replayed open loop, so the sim cannot show the model re-correcting; the wheel ratios may be
understated by motion the plant model misses; below 24 m/s the plant is borrowed from the 24-31 m/s fit (no claims below
15 m/s). It has not been driven yet.

**Testing it.** See the header of the diff: from `/data/openpilot`, parked, `patch -p1 --dry-run` first, then `patch -p1`;
undo with `patch -R -p1`. It takes effect when openpilot next starts. Compare with a drive without it on the same roads and
report the wheel feel, any late correction (bookmark it), the route and the build.

## StarPilot settings for this car

### Highway Smoothing does nothing here (◐ sim, ● code and logs)

Highway Smoothing (`HighwaySmoothingLevel`; level 10 = UI 0 % = off) blends the requested curvature toward a slower
baseline above about 30-40 mph. It steps aside whenever controlsd flags the steering as limited, and blends back in only
after 0.4 s clear of the flag plus the steering delay (about 0.66 s here).
- `controlsd` sets that flag when the torque it asks for differs from the torque `card` reports as applied, which is the
  command from two frames earlier on this car.
- So it is set in 49 % of hands-off frames on 7.0.3 (63-75 % on 7.0), and the longest clear stretch was 0.53 s.
- Fed the logged inputs, the smoother's mean blend weight is 0.0008 (0.89 if the flag is ignored). In closed loop, 30 % and
  50 % give command ×1.00 and wheel ×1.00.

With patch 50 the flag fires less (15 %), so smoothing acts a little: 30 % on top is neutral (command ×0.72, wheel ×0.87),
50 % costs tracking (delivery −0.013 [−0.035, −0.002]) for little extra calm.

### Lane Centering (◐ sim)

StarPilot's Lane Centering adds a small correction (capped at ±0.0012 1/m) after smoothing. Turned on, the simulated command
and wheel are ×1.01 [1.01, 1.02]. The sim scores tracking against the model's path, so it cannot judge whether centring in
the lane is better with it on.

### Lead Approach Buffer (◐ sim)

`LeadApproachBuffer` raises the follow time by up to +0.16 s while closing on a slower or braking radar lead. Simulated with
the real 7.0.3 radard and planner on every stretch where it would act (93 on 7.0-family drives, 282 on older drives
replayed through the 7.0.3 planner; open-loop fidelity 0.004 m/s², closed loop 0.03-0.08 m/s²):
- **Closest gap:** +0.52 m [+0.44, +0.61] (older drives +0.54); mean time gap +0.03 s; min TTC +0.24 s where the base braked
  ≤ −1.5 m/s².
- **Hard braking (≤ −2 m/s²):** −0.8 s per long-control hour [−1.9, +0.1] (older drives −0.25 [−0.43, −0.08]).
- **Peaks and jerk:** unchanged (±0.01 m/s²); no window braked more than 0.3 m/s² harder.
- **Cost:** +5.0 s/h [+2.9, +7.3] of gentle braking (≤ −0.5 m/s²).

It acts on radard's lead, so it does nothing while radard has dropped one ([14](14_radard_lead_dropouts.md)).

### Curve Speed Controller (◐ sim)

`CurveSpeedController` lowers the cruise speed before curves the model sees ahead. Simulated with the real 7.0.3 planner and
curve code, the road curvature re-indexed by distance travelled, and an empty learned table (1.3 h on 7.0-family drives,
3.9 h on older, mostly highway drives):
- **Benefit (7.0 drives):** time at the steering torque limit −20 % (9.1 → 7.4 s/h); time above 2 m/s² lateral 25 → 14 s/h.
  In tight curves the median peak lateral acceleration drops only 0.08 m/s², and most still reach the torque limit.
- **Cost:** 2.8 s/h lost; about 5 unneeded slowdowns per hour, all under 1 m/s.
- **Older drives:** almost no change.

Why so little: the model sees tight curves late (at 100 m ahead it reports about half their real curvature), the 7.0.3
cruise path slows at most −0.5 m/s², and the default comfort level is already close to how fast this driver takes curves.
Driver torque and driver reactions are not simulated.

## Method

- **Lateral:** a torque-to-wheel model fitted to this car's hands-off driving (lead-lag, ~0.05 s, held-out R² 0.79-0.87),
  the real 7.0.3 `LatControlTorque` in the loop, delay 0.26 s, the steering-limited flag rebuilt the way controlsd computes
  it. 145 hands-off windows of 10 s from 7.0.3 and 7.0 drives, scored against the original request (before smoothing and
  lane centering), so smoothing cannot win by asking for less. Withheld curvature was integrated into an upper bound on
  drift.
- **Longitudinal:** the real 7.0.3 radard (with the lead hold), longitudinal planner and MPC with a fitted car response,
  the logged lead and the camera plan replayed. Windows chosen by each feature's own trigger plus a random sample of
  ordinary following for cost.
- All intervals are 90 % segment-block bootstraps. One car, one driver; drives are not identified.
