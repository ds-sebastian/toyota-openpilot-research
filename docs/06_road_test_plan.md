# 06 Road test plan

What would close the open points in 01-05, in order. Each item lists the build, what to drive, and what to compute. The
tools in [`tools/`](../tools) work on any rlog list (`lta_extract_ticks.py LOGS.txt`, with a group name per line).

## 0. Precondition: engage past the lateral-accel cap

Before driving patch 1, add an opendbc safety test: at about 12 m/s, hold the measured angle 10° past the cap with lateral
inactive, then engage. Count the frames the safety blocks with the real reset logic, and check that the controller does not
fault the EPS while blocked (compare opendbc #2745 / #2746, which handle this generically). On the road, avoid engaging mid-curve
until this is understood.

## 1. Patch 1 + 2 on an LTA car (closes most of PR A and B)

- **Build:** the fork the car runs, with `patches/01` and `02` applied to its opendbc.
- **Drive:**
  - normal mixed driving, at least 2 h with plenty of 5-15 m/s (turns, roundabouts, curvy roads);
  - engagements in curves;
  - deliberate overrides with release mid-curve.
- **Lateral maneuver mode** (`tools/lateral_maneuvers`, openpilot): 20 and 30 mph steps and sines, on master and on the
  branch, same road.
- **Compute (`lta_limit_census.py`, `lta_extra_stats.py`), against the same driver on master:**
  - catch-up episodes;
  - command-to-wheel step at torque return and re-override rate within 1 s;
  - EPS faults (`carState.steerFaultTemporary` / `Permanent`, EPS_STATUS `LTA_STATE`);
  - panda blocked messages (`pandaStates.safetyTxBlocked`);
  - low-speed oscillation (wheel angle above 1 Hz at < 15 m/s).
- **Pass:** no new EPS faults; 0 safety TX blocks outside engagement edge cases; catch-up losses and return steps down as in
  03; no oscillation increase.

## 2. EPS rate injection (rebuts #28847 directly)

- **Build:** a test mode that, while engaged on a straight empty road at 10, 20 and 30 m/s, sends angle steps of 2°, 5° and 10°
  through patch 1's limits. Hold each for 2 s and alternate the sign.
- **Supervision:** the owner or the tester drives and starts each step; hands near the wheel; one setting at a time.
- **Compute:** measured wheel rate and lateral jerk versus the commanded rate; time to 90 % of the step; any fault.
- **Result:** the EPS's real angle-rate or jerk ceiling per speed. If it sits below patch 1's limits at some speed, lower
  the controller's `MAX_ANGLE_RATE` or jerk to match, as comma did for Ford (#1394, "to match the EPS's limits").

## 3. `PERCENTAGE` injection (decides whether stock-style blending is usable)

- **Build:** with the driver off the wheel on a straight road, hold a small angle offset (2°) and step `PERCENTAGE` 100 → 50 → 0
  → 100, 2 s each.
- **Compute:** EPS torque (`STEER_TORQUE_EPS`) and wheel angle per step.
- **Result:** whether `PERCENTAGE` scales torque linearly, acts as on/off, or is ignored. Panda currently passes any value.

## 4. Patch 3 experiment (can LTA beat LKA on workload)

- **Build:** patches 01, 02 and 03 in order (03 replaces 02's threshold with the gradual blend, equal to 02 at the cut).
- **Drive:** the same routes as test 1, same driver, at least 1 h each build. Ideally the owner's car on LKA as well, for a
  same-driver comparison.
- **Compute (`lta_extra_stats.py`):** driver pressing share in curves, torque-cut share, driver torque p50 / p90, hands-off
  tracking, lane position from the model.
- **Pass:** pressing in curves well below today's 70-90 %, toward LKA's 38 %, with no loss in tracking and no rise in
  steer-saturated alerts (`selfdriveState` / `onroadEvents` `steerSaturated`).

## 5. Second LTA car variant

- **Why:** North American and Japanese-built 2023+ RAV4s differ in EPS driver-torque handling (openpilot #30109).
- **What:** repeat test 1 on the other variant before an upstream PR.
