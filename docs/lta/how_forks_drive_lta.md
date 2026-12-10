# How comma and the forks drive Toyota LTA

A desk survey of the code, read 2026-11-28:
- comma opendbc master `66b40028` and openpilot master;
- the sunnypilot, StarPilot and FrogPilot branches used on the cars here;
- the GitHub default branches of several other forks.

Code reads are observed. PR statements are comma's claims, and their data was not re-checked. Effects on steering
strength are inferred unless marked.

## Summary

- **No `STEERING_LTA` field is known to raise EPS torque authority.** Every implementation checked sends `PERCENTAGE` 100,
  `ANGLE` 0, `SETME_X3` 1 on angle cars, and `TORQUE_WIND_DOWN` 0 or 100. That covers comma, sunnypilot, FrogPilot,
  StarPilot, carrotpilot, kisapilot, dragonpilot, iqpilot and AdventurePilot.
- **Upstream `LatControlAngle` is feed-forward only:** vehicle model, roll and learned offset, with no error term in its history
  since 2021. comma's only closed-loop lateral precedent is `LatControlCurvature` (a PID on curvature error, VW MEB only,
  openpilot #38141, 2026).
- **One fork has angle-error feedback:** StarPilot's Subaru Ascent target shaping, a P term of 0.25 clipped to ±8°. None does
  this for Toyota.
- **comma let one RAV4 2023 firmware use LKA, then reverted it.** openpilot #29896 whitelisted EPS `8965B42371` (a
  Japanese-built RAV4 Hybrid). #29978 reverted it because the stock camera steers with LTA, not for a measured performance
  reason. Forks reach LKA on that firmware only by a manual car-model override:
  - sunnypilot: platform select;
  - StarPilot: "Disable Fingerprinting" + Car Model;
  - FrogPilot: `force_fingerprint`.

## comma today

| item | where | what it does |
|---|---|---|
| LTA command | `opendbc/car/toyota/toyotacan.py` `create_lta_steer_command` | `PERCENTAGE` 100, `ANGLE` 0, `SETME_X1` 1, `SETME_X3` 1 (angle) / 3 (else), `TORQUE_WIND_DOWN` 0 / 100, both request bits, `STEER_ANGLE_CMD` |
| angle command | `opendbc/car/toyota/carcontroller.py` | desired angle + `steeringAngleOffsetDeg` (the EPS controls on the torque-sensor angle), then `apply_std_steer_angle_limits` |
| rate table | `opendbc/car/toyota/values.py` | up 0.3 → 0.15 °/frame, down 0.36 → 0.26 °/frame over 5-25 m/s; comment cites an internal EPS torque rate of ~1500 units/s |
| torque cut | carcontroller | `TORQUE_WIND_DOWN` 100 only while \|EPS torque\| < 1500 and \|driver torque\| < 150, else 0 (ramps down at ~1500 units/s) |
| panda | `opendbc/safety/modes/toyota.h` | angle rate (`steer_angle_cmd_checks`), equal request bits, `TORQUE_WIND_DOWN` ∈ {0, 100} only with a request, no 100 while driver > 150 or measured > 1500. **No check on `PERCENTAGE` or `SETME_X3`.** |
| platform | `values.py`, `interface.py` | `TOYOTA_RAV4_TSS2_2023` = `ANGLE_CONTROL`: actuator delay 0.18, no torque tune; `8965B42371` is fingerprinted here |
| angle controller | openpilot `selfdrive/controls/lib/latcontrol_angle.py` | angle = VM(−κ, v, roll) + learned offset; saturation flag at \|desired − measured\| > 2.5° |

DBC comments (`toyota_nodsu_pt.dbc`):
- `PERCENTAGE`: "driver override percentage (0-100), very close to steeringPressed in OP".
- `TORQUE_WIND_DOWN`: "used to wind down torque on user override". It was renamed from `SETME_X64` in opendbc #983.
- `ANGLE`: "angle of car relative to lane center on LTA camera".
- `SETME_X3`: "almost completely correlates with Toyota Safety Sense version, but may instead describe max torque when using LTA".
- `STEER_ANGLE_CMD`: "OEM steers up to 95 degrees, no angle limit but torque will bottom out".

What the stock camera actually does with these fields is in [stock LTA messages](stock_lta_messages.md). It varies `PERCENTAGE` and
keeps the rest constant.

## Forks

| fork | Toyota LTA code | angle controller | LKA on a RAV4 2023 |
|---|---|---|---|
| sunnypilot | same as comma | upstream | no per-firmware path. "Enforce torque" and NNLC are disabled for angle cars. The platform can be set by hand. |
| StarPilot | same as comma | adds a Subaru Ascent target shaper and a Honda Accord ratio fix, nothing for Toyota | "Disable Fingerprinting" + Car Model "RAV4 Hybrid 2022" |
| FrogPilot | same as comma | upstream | `force_fingerprint`; no lateral tuning toggles on angle cars |
| carrotpilot, kisapilot, ajouatom, dragonpilot, iqpilot, AdventurePilot | `PERCENTAGE` 100 and comma's `SETME_X3` / `TORQUE_WIND_DOWN`; carcontroller LTA section matches comma except a TSS2 membership test | not checked | not found |

## Feedback and torque-authority precedents elsewhere

| where | what | relevance |
|---|---|---|
| StarPilot Subaru Ascent 2023 (`openpilot/starpilot/car/subaru/angle_tune.py`) | `target += clip(0.25 · (target − measured) · w, ±8°)`, `w` ramps with speed (9 → 15 m/s) and angle (15 → 35°), off while the driver presses; low-speed first-order filter | over-commands the angle so the EPS's angle loop makes more torque: the closest template for a Toyota outer loop |
| StarPilot Honda Accord angle EPS | clips \|setpoint − measured\| to a speed-dependent maximum derived from the EPS firmware's PID | shows that on an angle EPS the torque follows the angle error; bounds torque rather than raising it |
| Hyundai CAN-FD angle (StarPilot, comma) | explicit torque-authority field `ADAS_ACIAnglTqRedcGainVal`, scheduled by speed and driver torque | Toyota's analogues (`PERCENTAGE`, `SETME_X3`) are unproven |
| Nissan (comma) | `MAX_TORQUE` in the angle message, scaled down with driver torque | same idea, torque-side |
| VW MEB (comma) | steering power interpolated between a driver-torque allowance and a maximum; curvature PID with a measured-vs-current curvature correction | comma-approved precedent for gradual driver blending and for closing the loop |

## comma's LTA evidence, in its own PRs

- **#30109 (enable LTA, 2023):**
  - stock LTA reaches about 1500 scaled EPS units (about 2 m/s²);
  - the EPS torque rate is about 1000-1200 units/s up and 1500 down, and sending at 100 Hz does not change it;
  - TSS 2.0 LTA has "lower torque anyway, about 1500 instead of 3000";
  - North American-built 2023 RAV4s blend driver torque in the EPS, while Japanese-built ones do not, hence openpilot's
    own 150 cut;
  - `SETME_X64` at 0 winds down in about 1.45 s, against about 0.1 s with the request bit off.
- **#28847:** the EPS "limits jerk to 2.0 m/s^2 [sic] up", from an injection test. Our on-road evidence is in [what limits LTA](what_limits_it.md).
- **Unmerged safety fix.** After the EPS torque oscillates (a pothole), the panda's min/max window keeps blocking
  `TORQUE_WIND_DOWN` 100 for a few frames. The fixes are panda #1948 and opendbc #1886 / #3686, all closed. The mechanism is
  still upstream (`toyota_torque_over_limit`), and its frequency is not measured here.

## Open ideas from the survey

1. **An outer loop on angle or curvature error** for Toyota LTA (StarPilot Ascent style, or comma's curvature PID).
   - Our data shows hands-off tracking already at LKA's level in ordinary curves ([LTA vs LKA](lta_vs_lka.md)), so the gain would be in sharp curves only.
   - It belongs in openpilot, not opendbc.
2. **A `PERCENTAGE` / `SETME_X3` injection test** ([road test plan](road_test_plan.md)): the only way to learn whether either field scales EPS torque.
3. **Driver-torque blending** like the stock camera, Nissan and VW: patch 3 does it in angle space ([patches](patches.md)).
