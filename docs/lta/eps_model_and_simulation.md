# EPS model and closed-loop simulation

An open-loop replay shows only what each controller **sends**. To estimate where the **wheel** goes, we fitted a model of how
the LTA EPS follows the angle command and fed it each controller's commands after real catch-up events (◐: a fitted model
on one car, extrapolated to faster commands).
- **Numbers:** [`eps_model.json`](../../data/summaries/eps_model.json), [`catchup_sim.json`](../../data/summaries/catchup_sim.json),
  [`rate_cap_sweep.json`](../../data/summaries/rate_cap_sweep.json).
- **Scripts:** `tools/lta_eps_model.py`, `tools/lta_catchup_sim.py`, `tools/lta_rate_cap_sweep.py`.

## The EPS model

- **Data:** hands-off engaged LTA stretches (full torque, driver torque < 60, ≥ 5 s each), from the LTA car's drives split
  by drive: 33 for fitting (425 stretches) and 33 held out (338).
- **Form:** 50 Hz, torque-sensor frame, wheel angle m, command c:
  m[k+1] − m[k] = 0.231 · (m[k] − m[k−1]) + 0.0407 · (c[k] − m[k]) − 0.00025 · (lateral accel implied by m[k]).
  - In plain terms: a damped second-order follow of the command with an effective time constant of about 0.38 s, no extra
    delay, and a negligible load deficit in the linear range.
- **Held-out free-run simulation:** wheel angle error 0.12° RMS median (p90 0.44°). A "wheel = command" baseline gives
  0.26° (p90 0.62°).
- **Second car, same model, no refit:** the LKA car's 13 min on LTA (Japanese-built EPS `8965B42371`, 8 stretches):
  0.17° RMS median (p90 0.27°), against a 0.34° baseline. The EPS response carries over between the two cars, a 2025
  Hybrid and an earlier Japanese-built Hybrid.
- **Limits of the model:**
  - It is linear and was fitted on the rates the EPS saw under today's table.
  - Faster commands are bracketed by an EPS rate cap of 30 °/s, 50 °/s or none.
  - The cap barely matters: the results below differ by at most 0.015 m/s² across the three caps. The predicted gain does not
    depend on EPS rates beyond 30 °/s, the low end of what the EPS demonstrably does ([what limits LTA](what_limits_it.md)).

## Catch-ups after torque returns and after engaging

Events:
- 4,803 returns of LTA torque after a driver override (driver torque falls below 150 and stays below for 1 s);
- 160 engagements (with 1 s of clean data after).

For each event, every controller's commands over the next second are fed to the model from the logged wheel state.

Wheel error to the plan (lateral accel, m/s²), EPS cap 50 °/s:

| event | speed | current: mean over 1 s, p90 | patch 1 | patch 1 + 2 | current: at 1 s, p90 | patch 1 | patch 1 + 2 |
|---|---|---|---|---|---|---|---|
| torque return | 3-15 m/s (1,868) | 0.290 | **0.191** | 0.210 | 0.275 | **0.144** | 0.151 |
| torque return | 15-40 m/s (2,935) | 0.255 | **0.244** | 0.269 | 0.153 | **0.149** | 0.154 |
| engagement | 3-15 m/s (102) | 0.234 | **0.168** | 0.168 | 0.237 | **0.107** | 0.107 |
| engagement | 15-40 m/s (58) | 0.166 | **0.140** | 0.140 | 0.122 | **0.111** | 0.111 |

- **Patch 1** roughly halves the wheel's remaining error 1 s after a low-speed catch-up. It changes little above 15 m/s,
  where the old table rarely bound.
- **Patch 2** (follow the wheel while the driver overrides) is slightly **worse** for tracking. At the return, its command
  starts at the wheel instead of near the plan. Its gain is a smaller snap-back: the peak lateral jerk in the first 0.5 s
  falls at p99 from 1.85 to 1.75 m/s³ (3-15 m/s) and from 2.67 to 2.31 m/s³ (15-40 m/s). Only a road test can say whether
  drivers feel that. The EPS's own 0.38 s response already smooths most of the command step that the open-loop replay showed.
- **Patch 1 raises the snap-back slightly** (p99 1.60 → 1.85 m/s³ at 3-15 m/s), because the wheel is allowed to catch up
  faster. All values stay below the 3.6 m/s³ jerk limit at p99.

![catch-up simulation](../../img/lta_catchup_sim.png)

## Choosing `MAX_ANGLE_RATE`

Patch 1's only free parameter is the controller's low-speed rate cap (Tesla uses 5 °/frame, BYD 5). The sweep runs the same
events with patch 1 at different caps.

Torque returns, 3-15 m/s, EPS cap 50 °/s:

| `MAX_ANGLE_RATE` °/frame (°/s) | wheel error, mean over 1 s, p90 | at 1 s, p90 | simulated wheel rate p90 / p99 | peak jerk p99 |
|---|---|---|---|---|
| current table | 0.290 | 0.275 | 16 / 50 | 1.60 |
| 0.3 (15) | 0.294 | 0.290 | 15 / 50 | 1.71 |
| 0.6 (30) | 0.220 | 0.178 | 23 / 50 | 1.63 |
| **1.0 (50)** | **0.191** | **0.144** | 34 / 50 | 1.85 |
| 1.5 (75) | 0.180 | 0.139 | 37 / 50 | 1.90 |
| 2.0 (100) | 0.175 | 0.137 | 38 / 50 | 1.90 |
| none | 0.169 | 0.136 | 39 / 50 | 1.90 |

- **The knee is at about 1 °/frame.** It gets about 80 % of the uncapped gain at a simulated wheel rate within what the EPS
  was seen to do (p99 52-66 °/s below 10 m/s, 01).
- **Engagements** keep improving up to 2 °/frame (p90 0.168 → 0.134), but there are only 102 of them.
- **Above 15 m/s** the cap has no effect, because the vehicle-model jerk limit is lower there.
- **Consistency check:** the 0.3 row matches the current table, as it should, since the table allows 0.3 °/frame at low speed.

## What the simulation cannot show

- The driver. Hands that stay near the wheel after a return, or a driver who reacts to the wheel, are not modelled.
- EPS faults or internal rate limits above observed rates (bracketed, not modelled).
- How it feels. Comfort at handback is what patch 2 and patch 3 are about; it needs drivers.
