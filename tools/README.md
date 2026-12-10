# Tools

Scripts that produced the numbers in [`data/summaries/`](../data/README.md) and figures in `img/`, plus unit tests, radar
CAN filter utilities, and repository checks.

Work data (per-segment tables) goes to `$LTA_DATA` (default `data/work/`, ignored by git). Group names come from the log
list: `ltacar` (an LTA car), `lkacar` (a car on LKA) and `lkacar-lta` (the LKA car run on LTA).

## LTA analysis, replay & simulation

Used by [`docs/lta/`](../docs/lta/README.md). Run in roughly this order when starting from raw rlogs:

| Step | Script | Needs | Output |
|---|---|---|---|
| 1 | [`lta_extract_ticks.py`](lta_extract_ticks.py) `LOGS.txt` | openpilot (`OPENPILOT=…`) for `LogReader`; `LOGS.txt` = `<group> <rlog path>` | `ticks/<group>__<segment>.npz`: one row per 50 Hz `STEERING_LTA` frame |
| 2 | [`lta_limit_census.py`](lta_limit_census.py) | numpy | `lta_limit_census.json`: rate-table binding, losses, offsets, learned steer ratio |
| 3 | [`lta_vs_lka_metrics.py`](lta_vs_lka_metrics.py) | numpy | `lta_vs_lka_metrics.json`: yaw-based tracking by speed and lateral accel |
| 4 | [`lta_extra_stats.py`](lta_extra_stats.py) | numpy | `lta_extra_stats.json`: hands-off tracking, driver torque/cuts, band split, EPS step rates, handback |
| 5 | [`lta_stock_camera_census.py`](lta_stock_camera_census.py) `LOGS` | `OPENPILOT` | `lta_stock_camera.npz` (bus-2 `STEERING_LTA` vs driver torque); `PERCENTAGE` bins go into `lta_extra_stats.json` |
| 6 | [`lta_sharp_curve_decomposition.py`](lta_sharp_curve_decomposition.py) | opendbc venv (`VehicleModel`) | `sharp_curve_decomposition.json` |
| 7 | [`lta_eps_model.py`](lta_eps_model.py) | numpy | `eps_model.json`: fitted EPS response and held-out validation |
| 8 | [`lta_vm_replay.py`](lta_vm_replay.py) | opendbc checkout with `patches/lta/opendbc/00`-`02` (`PYTHONPATH`) | `lta_vm_replay.json` (patch 1+2), or `lta_vm_replay_patch1_only.json` with `LTA_REPLAY_FOLLOW=0` |
| 9 | [`lta_handback_return.py`](lta_handback_return.py) | same as 8 | `lta_handback_return.json`: command-to-plan gap after torque returns |
| 10 | [`lta_catchup_sim.py`](lta_catchup_sim.py) | same as 8 + `eps_model.json` | `catchup_sim.json`: simulated wheel after catch-ups (current / patch 1 / patch 1+2) |
| 11 | [`lta_rate_cap_sweep.py`](lta_rate_cap_sweep.py) | same as 10 | `rate_cap_sweep.json`: `MAX_ANGLE_RATE` sweep |
| 12 | [`lta_highway_steadiness.py`](lta_highway_steadiness.py) | same as 8 | `highway_steadiness.json` |
| 13 | [`lta_offset_sensitivity.py`](lta_offset_sensitivity.py) | numpy | `offset_sensitivity.json`: lateral-accel cap binding with extra angle-offset error |
| 14 | [`lta_baseline_faults.py`](lta_baseline_faults.py) | numpy | `lta_baseline_faults.json`: LTA fault onsets vs wheel rate |
| 15 | [`lta_misc_counts.py`](lta_misc_counts.py) | numpy | `lta_misc_counts.json`: catch-up episodes, transitions, desired rates, overrides, cut counts |
| 16 | [`lta_patch3_estimate.py`](lta_patch3_estimate.py) | numpy | `lta_patch3_estimate.json`: EPS torque fit (why patch 3 cannot be estimated offline) |
| 17 | [`lta_release_rule.py`](lta_release_rule.py) `[GROUP ...]` | numpy | `lta_release_rule.json`: fault share with LTA requested vs released, patch 4 coverage & cost |
| 18 | [`lta_safety_fuzz.py`](lta_safety_fuzz.py) `--seeds 300 [...]` | opendbc tree (`PYTHONPATH`) | `lta_safety_fuzz.json`: randomized controller + compiled safety fuzz |
| — | [`lta_limits_figure.py`](lta_limits_figure.py) `[--out DIR]` | matplotlib | Regenerates all `img/lta_*.png` (`LTA_DATA=data/summaries` uses committed summaries; run in CI) |

## Longitudinal (`radard` & closing on a slower lead)

Used by [`docs/longitudinal/`](../docs/longitudinal/README.md):

| Script | Needs | What |
|---|---|---|
| [`radard_dropout_figures.py`](radard_dropout_figures.py) `[--out img]` | matplotlib | Generates `img/radard_dropout_*.png` from `radard_dropout.json` |
| [`radard_lane_hold_figures.py`](radard_lane_hold_figures.py) `[--out img]` | matplotlib | Generates `img/radard_lane_hold_*.png` from `radard_lane_hold.json` |
| [`radard_lead_hold_test.py`](radard_lead_hold_test.py) `UNPATCHED PATCHED` | numpy | Unit test (11/11) of the 3 s lead hold on a `radard.py` pair |
| [`radard_lane_hold_test.py`](radard_lane_hold_test.py) `PATCHED` | numpy | Unit test (9/9) of the lane hold on a patched `radard.py` |
| [`closing_lead_figure.py`](closing_lead_figure.py) `[--out img]` | matplotlib | Generates `img/closing_lead_options.png` from `closing_lead.json` |

## LKA (StarPilot 7.0.3)

Used by [`docs/lka/starpilot_lowpass_and_settings.md`](../docs/lka/starpilot_lowpass_and_settings.md):

| Script | Needs | What |
|---|---|---|
| [`lka_lowpass_figure.py`](lka_lowpass_figure.py) `[--out img]` | matplotlib | Generates `img/lka_lowpass_options.png` from `lka_lowpass_and_settings.json` |
| [`lka_error_lowpass_test.py`](lka_error_lowpass_test.py) | StarPilot `3296da63` checkout with `patches/lka/50_*` applied | Unit test of the LKA error low-pass |

## Radar CAN filter (`ocelot Pro` + `smart_dsu`)

Used by [`docs/radar-can-filter/guide.md`](../docs/radar-can-filter/guide.md):

| Script | Needs | What |
|---|---|---|
| [`check_can_filter.py`](check_can_filter.py) `RLOG ... [--json OUT --label NAME]` | `OPENPILOT` (`LogReader`) | Verifies board presence, radar left on, `0x343` blocked, firmware edit, heartbeat marker, and `0x543` mirror |
| [`can_filter_flash.py`](can_filter_flash.py) `IMAGE [--dry-run]` | `panda` (on the comma, openpilot stopped, debug panda firmware) | Reflashes the radar CAN filter over CAN; refuses unless the board is seen and the car is stopped |
| [`test_check_can_filter.py`](test_check_can_filter.py) | stdlib | Unit test for `check_can_filter.py` on synthetic bus data (run in CI) |
| [`test_can_filter_flash.py`](test_can_filter_flash.py) | stdlib | Unit test for `can_filter_flash.py` against a simulated board (run in CI) |

## Repository checks

Run both before every commit (CI runs them on every PR):

| Script | What |
|---|---|
| [`check_privacy.py`](check_privacy.py) | Scans all tracked text files for route/dongle IDs, VINs, GPS coordinates, local/device paths, and private IPs |
| [`check_links.py`](check_links.py) | Verifies every relative markdown link across the repository resolves to an existing file |
