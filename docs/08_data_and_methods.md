# 08 Data and methods

## Data

| group | car | control | drives | engaged h (> 5 m/s) | notes |
|---|---|---|---|---|---|
| LTA car | 2025 RAV4 Hybrid (radar `8821F0R03100`) | LTA | 71 | 13.5 | a tester's car, sunnypilot, learned steer ratio 16.4-17.5 |
| LKA car | RAV4 Hybrid, EPS `8965B42371`, run as RAV4 2022 | LKA (+ NNLC on sunnypilot) | ~70 | 19.6 | the maintainer's car, StarPilot and sunnypilot |
| LKA car on LTA | the same car, fingerprinted as RAV4 2023 | LTA | 2 | 0.15 | same driver as the LKA car |
| stock camera | four ARS510 RAV4s | camera LTA active | 77 logs | | 19,127 frames with the camera's request set |

- **Privacy.** Raw logs stay private. This repo carries only summary numbers, figures and code. Drives are named only by
  group. `tools/check_privacy.py` blocks route and dongle IDs, VINs, coordinates, private paths and addresses.
- **Who drove.** Different drivers and roads in the LTA and LKA groups, so cross-group differences are ◐. The same-car LTA
  sample is small (13 min, 0.8 curve min).

## Pipeline

1. **`lta_extract_ticks.py LOGS.txt`.**
   - Output: one row per 50 Hz `STEERING_LTA` frame that openpilot sent (`sendcan`, bus 0; the RAV4 sends it on TSS2 even on LKA).
   - Joined to the latest `carState` (speed, angle, offset, rate, torques, pressed), `carControl` (latActive, desired angle),
     `liveParameters` (steer ratio, stiffness, offset), `livePose` (yaw rate), `controlsState` (desired curvature),
     EPS_STATUS (`LTA_STATE`), and `STEER_ANGLE_SENSOR`.
   - Frames with `STEER_REQUEST` = 1 are LTA; frames with `latActive` and no request are LKA.
2. **`lta_limit_census.py`.** Where the current rate table binds; replays the table (the check reproduces the logged command
   to within 0.37° p99); open-loop vehicle-model limiter; EPS torque cap; tracking lag; offset and steer-ratio distributions.
3. **`lta_vm_replay.py`** (inside a patched opendbc checkout).
   - Runs the current, patch 1 and patch 1 + 2 controllers over every engaged run.
   - Sends patch 1 + 2's commands through the compiled safety (libsafety) with wheel speeds rebuilt from the logged `vEgo` and
     the logged torque-sensor angle as rx messages, on a synthetic 20 ms clock. The 50 Hz real-time check is therefore checked
     separately on the logged frame timing.
   - Carries limiter state across consecutive segments.
   - Reports rejections, lateral accel lost to each limiter, and the torque-return step.
4. **`lta_vs_lka_metrics.py`, `lta_extra_stats.py`.**
   - Yaw-based tracking: curvature from `livePose` yaw rate / speed against desired curvature, with the best lag; lateral-accel
     error = v² · Δκ; 1 Hz band split by a 1 s moving average.
   - Driver torque and pressing; torque cuts; before-press tracking.
   - EPS step rates after torque returns (command further from centre than the wheel, EPS torque toward it, driver not
     pushing toward it).
   - Handback re-override rate.
5. **`lta_stock_camera_census.py LOGS`.** Bus-2 0x191 frames with the latest bus-0 driver / EPS torque.
6. **`lta_limits_figure.py`.** All figures from the summary JSONs: `LTA_DATA=data/summaries python tools/lta_limits_figure.py --out img`.

`LTA_DATA` sets the working directory; the default is `data/work`, which is ignored by git. Extraction needs openpilot's
`LogReader` (`OPENPILOT=/path/to/openpilot`). The replay needs an opendbc checkout with patches 01-02 and its venv.

## Conventions

- Lateral accel = v² · curvature.
- Wheel angle to curvature uses the vehicle model: angle = κ · SR · L · (1 − sf · v²) · 180 / π, with the learned SR where
  logged and the stock 14.3 otherwise.
- openpilot's angle sign is opposite to its curvature sign.
- Angles in the torque-sensor frame (what LTA commands and what the panda sees) = `carState.steeringAngleDeg` +
  `steeringAngleOffsetDeg`.
- Driver torque is `STEER_TORQUE_DRIVER` raw units, the same as openpilot's `steeringTorque` and the 150 allowance.
