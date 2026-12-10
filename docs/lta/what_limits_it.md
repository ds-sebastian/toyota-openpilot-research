# What limits LTA steering

openpilot steers the RAV4 2023+ (TSS 2.5) with Lane Tracing Assist **angle control**.
- **The command.** openpilot sends `STEERING_LTA` (0x191) at 50 Hz: a steering-wheel angle `STEER_ANGLE_CMD`, the request bits,
  and `TORQUE_WIND_DOWN` (100 = full torque, 0 = ramp the torque off). The steering ECU (EPS) closes the angle loop itself.
- **The angle frame.** The angle is in the torque-sensor frame (`STEER_TORQUE_SENSOR.STEER_ANGLE`), which sits 1.6-4.1° (p1-p99)
  away from the absolute angle and drifts within a drive. The controller adds `steeringAngleOffsetDeg` to compensate.

This page asks which link in that chain loses steering, using the LTA car's 71 drives (15.3 engaged LTA hours; the rate-table tables below use the 9.1 h with the driver not
pressing and above 1 m/s).
Numbers: [`lta_limit_census.json`](../../data/summaries/lta_limit_census.json),
[`lta_extra_stats.json`](../../data/summaries/lta_extra_stats.json), [`lta_vm_replay.json`](../../data/summaries/lta_vm_replay.json).

## The chain, link by link

| link | what it does | loss in the data | |
|---|---|---|---|
| openpilot plan → desired angle | `latcontrol_angle`: vehicle model + roll + learned offset, open loop | hands-off tracking matches the plan in ordinary curves ([LTA vs LKA](lta_vs_lka.md)) | ● |
| desired → command: **rate table** | `apply_std_steer_angle_limits`, 15 → 7.5 °/s wind-up, 18 → 13 °/s unwind | **below 15 m/s**, see below | ● |
| command → EPS torque: **driver-torque cut** | `TORQUE_WIND_DOWN` 0 while driver torque ≥ 150 | **15 % of engaged time** (LTA car), 20 % (the LKA car on LTA) | ● |
| command → EPS torque: EPS torque cap | `TORQUE_WIND_DOWN` 0 while EPS torque ≥ 1500 | ≤ 0.21 % of frames | ● |
| EPS: angle tracking | EPS follows the command, median lag 0.22 s | ≈ 1.0 of the command up to 2 m/s²; 0.92 at 2-3 m/s² (12 s of data) | ● |
| safety (panda) | same table, plus the 150 / 1500 torque rules | mirrors the controller | ● |

## The rate table binds below 15 m/s

The replayed table reproduces the logged command to within 0.37° (p99).

| speed m/s | engaged min | table binds | lost lateral accel p99 | frames losing > 0.5 m/s² |
|---|---|---|---|---|
| 0-5 | 35 | 35 % | 0.26 m/s² | 0.33 % |
| 5-10 | 57 | 23 % | 0.64 | 1.8 % |
| 10-15 | 42 | 8.0 % | 1.47 | 2.8 % |
| 15-20 | 74 | 3.2 % | 0.04 | 0.16 % |
| 20-40 | 338 | 1.0-1.6 % | ≤ 0.02 | ≤ 0.01 % |

- **The same on a second car.** The LKA car's 13 min on LTA (Japanese-built EPS): the table binds on 31 % of frames below
  10 m/s and on 4.5 % at 10-20 m/s, and 1.8 % / 1.1 % of frames lose more than 0.5 m/s²
  ([`second_car_census.json`](../../data/summaries/second_car_census.json)).
- **When it binds.** In short catch-ups: at 5-15 m/s, 461 episodes losing more than 0.5 m/s² (117 s in total, median 0.18 s),
  99.8 % of them starting within 2 s of an engagement or of the end of a driver override. By speed bin, 96.5-100 % of the
  frames losing more than 0.2 m/s² fall in that window, against 26-57 % of all frames ([`lta_misc_counts.json`](../../data/summaries/lta_misc_counts.json)).
- **What the driver feels.** In those frames the wheel is often ahead of the lagging command (46 % by more than 1°), so the EPS
  pulls the wheel back toward a stale angle.
- **How fast the plan actually moves.** Desired angle rate (°/s, 0.1 s smoothed):

  | speed m/s | p95 | p99 |
  |---|---|---|
  | 3-5 | 37 | 83 |
  | 5-8 | 25 | 55 |
  | 8-10 | 17 | 40 |
  | 10-15 | 8 | 20 |

  The table allows 12-15 °/s.

## The driver-torque cut is the biggest control-side event

- **How often.** openpilot winds LTA torque down whenever `|steeringTorque|` ≥ 150 (safety enforces the same). On the LTA car that
  is 14.8 % of engaged time. Torque comes back about 1,400 times per engaged hour (21,970 returns in 15.3 engaged hours,
  [`lta_handback_return.json`](../../data/summaries/lta_handback_return.json); a return = driver torque falling back below 150) (often a hand resting near the threshold).
- **Who is pushing.** In curves where the driver is at or over 150 (51 min of 13.5 h), the driver pushes into the turn 98 % of
  the time. Relative to LTA's command, the wheel is:
  - past it 64 % (the driver wants more than LTA),
  - at it 15 %,
  - short of it 22 %.
- **The cut itself is right.** It is an override, and LTA's own angle loop would otherwise hold the wheel against the driver.
- **The cost comes at handback.** The command kept moving toward the plan while the wheel went where the driver put it. When
  torque returns, the EPS yanks the wheel to the stale command:

  | speed m/s | command-to-wheel gap at return, p50 / p90 | as a lateral accel step, p50 / p90 / p99 |
  |---|---|---|
  | 5-15 | 4.8° / 21.8° | 0.14 / 0.61 / 2.02 m/s² |
  | 15-40 | 1.1° / 3.6° | 0.20 / 0.58 / 1.30 m/s² |

  The driver cuts in again within 1 s after 75 % of returns, and after 87 % when the step is above 0.8 m/s². That
  dose-response is consistent with the yank provoking a new override (◐, confounded by drivers who keep resting a hand).
- **How the stock camera does it.** It does not cut this way. It fades `PERCENTAGE` from 100 to 0 between about 40 and 100
  units of driver torque ([stock LTA messages](stock_lta_messages.md)).

![torque return](../../img/lta_torque_return.png)

## How fast the EPS can move the wheel

comma lowered the LTA wind-up table in openpilot #28847 (2023) after an injection test on a TSS 2.5 car: "the EPS on a TSS 2.5
vehicle limits jerk to 2.0 m/s^2 [sic] up so it doesn't make sense to try to request more".

The logs contain a natural test of what the EPS can do: torque returns with the command several degrees from the wheel. To keep
self-centring and the driver out of it, only events count where:
- the command is further from centre than the wheel,
- the EPS torque points toward the command,
- the driver does not push that way.

| speed m/s | events | gap p50 | EPS-driven wheel rate p90 / p99 | current wind-up limit |
|---|---|---|---|---|
| 2-5 | 216 | 12.4° | 26.5 / 66 °/s | 15 °/s |
| 5-10 | 970 | 7.9° | 21 / 52 | 14 |
| 10-15 | 384 | 5.4° | 20 / 34 | 12 |
| 15-25 | 380 | 3.6° | 19 / 36 | 9.4 |
| 25-40 | 100 | 2.6° | 19 / 22 | 7.5 |

So in the fastest tenth of these events, the EPS on this car moved the wheel 1.5-2.5× faster than the table allows, at every speed.
(◐: the rate is a 0.5 s maximum of a 1 °/s-resolution signal; the medians are near 0 because many returns are followed by a
new override or the wheel barely moves; this is not an injection test.) The proposed limits ([patches](patches.md)) stay within
these observed rates above about 15 m/s. Below that they allow up to 50 °/s, which the EPS reached at p99.

![EPS step rates](../../img/lta_eps_step_rates.png)

## When the EPS faults LTA

The LTA car's drives contain 247 LTA fault onsets (`EPS_STATUS.LTA_STATE` 25, 21 or 9: temporary faults, about 16 per
engaged hour) on today's limits ([`lta_baseline_faults.json`](../../data/summaries/lta_baseline_faults.json)).
- **Every one followed a steering-wheel rate of at least 100 °/s** in the half second before (p10 141, median 183, p90
  260 °/s).
- **They happened at low speed** (median 3.2 m/s, p90 5.3 m/s), mostly with the driver turning the wheel: driver torque
  above 150 in 71 %, LTA torque cut in 81 %.
- **How the risk rises with rate:** after the wheel rate crosses a threshold, a fault follows within 0.5 s in

  | rate crossed | 50 °/s | 75 | 100 | 125 | 150 | 200 |
  |---|---|---|---|---|---|---|
  | share followed by a fault | 3.8 % | 12 % | 23 % | 39 % | 48 % | 51 % |

When the wheel crossed 50 °/s but stayed below 100 °/s for the next half second (4,725 times), a fault followed once
(0.02 %).

![LTA faults vs wheel rate](../../img/lta_faults_vs_rate.png)

So LTA faults were only seen with the wheel turning faster than about 100 °/s (most often 140-260 °/s), much like the
100 °/s rule openpilot already works around for LKA.
- **Who drove the wheel that fast.** Today, the driver: openpilot's table allows at most 18 °/s. Even the faults after a
  torque return that started as EPS-driven motion (25 of 1,119 events with an EPS-driven peak of 30-66 °/s) reached
  150-250 °/s before the fault. Those happened at about 2 m/s, with the wheel hundreds of degrees off centre, in parking
  manoeuvres.
- **What is not observed.** How the EPS reacts to openpilot itself commanding 50 °/s. Patch 1's 1 °/frame (50 °/s)
controller cap keeps openpilot's own commands at half the lowest fault-associated rate. That margin is the controller's
(as for Tesla and BYD); the panda itself allows much more at low speed ([patches](patches.md)). This is the EPS reason for the
value, alongside the simulated knee ([EPS model and simulation](eps_model_and_simulation.md)).

## Sharp curves: where the curvature goes

Above 1.5 m/s² LTA reaches less of the plan than LKA ([LTA vs LKA](lta_vs_lka.md)). Each link is split out with openpilot's own vehicle model, using
each frame's learned steer ratio, stiffness, angle offset and road roll
([`sharp_curve_decomposition.json`](../../data/summaries/sharp_curve_decomposition.json),
`tools/lta_sharp_curve_decomposition.py`). Hands-off frames above 10 m/s, LTA car:

| desired lateral accel | minutes | command / plan (limiter) | wheel / command (EPS) | car / wheel (vehicle model) | car / plan |
|---|---|---|---|---|---|
| 0.5-1 m/s² | 34 | 0.999 | 0.998 | 0.999 | 0.997 |
| 1-1.5 | 5.6 | 0.999 | 1.005 | 0.975 | 0.978 |
| 1.5-2 | 1.0 | 0.997 | 0.999 | 0.947 | 0.943 |
| 2-3 | 0.2 | 0.998 | **0.923** | **0.947** | 0.872 |

- **Limiter and offset: nothing** (≥ 0.997). The rate table and the angle offset do not cost sharp curves.
- **EPS, at 2-3 m/s² only:** the wheel stops about 8 % short of the command. EPS torque is near 1160 there, close to the 1500
  cut, so the angle loop runs out of authority.
- **Vehicle model, from 1 m/s²:** the car turns 2.5-5 % less than the model predicts from the wheel angle. That is tyre
  non-linearity beyond what the learned steer ratio captures; the ratio is learned mostly in gentle driving. LKA shows the
  same link at 0.955-0.984.
- **Stock steer ratio is not the cause.** With the stock 14.3 instead of the learned 16.8, the model would be 12-18 % off, but
  openpilot's desired angle already uses the learned ratio. The stock ratio only enters the new limits ([patches](patches.md)), where it makes
  them conservative.
- **Bottom line:** sharp curves are a few percent of EPS authority plus vehicle-model curvature, over about 1 min of data.
  Neither has a clean opendbc-side fix.
  - Over-commanding the angle (the StarPilot Subaru P-term idea) would push EPS torque into the 1500 cut.
  - Correcting the model belongs in openpilot's controller.

![sharp curves](../../img/lta_sharp_curves.png)

## Not limiting

- **EPS torque cap (1500):** ≤ 0.21 % of frames.
- **Lateral-accel cap ([patches](patches.md)) and the angle offset:** never within 15 % of binding in 9 h with the logged offset. With an extra
  offset error added ([`offset_sensitivity.json`](../../data/summaries/offset_sensitivity.json)):

  | extra offset error | frames where the cap would bind |
  |---|---|
  | 2° | 0 |
  | 4° | 0.0003 % |
  | 6° | 0.012 % |
  | 8° | 0.12 % |

- **Max angle (94.9°):** 2.9 % of frames below 5 m/s want more (tight turns). No rate change helps there.
- **Highway steadiness with patch 1** ([`highway_steadiness.json`](../../data/summaries/highway_steadiness.json)):
  - commands differ by more than one CAN unit on 0.8 % of frames above 20 m/s;
  - command content above 1 Hz goes from 0.148° to 0.150° RMS;
  - the p99 frame step goes from 0.18° to 0.22°.
