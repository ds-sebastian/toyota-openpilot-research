# tools

Everything that produced the numbers in `docs/` and `data/summaries/`. Work data (per-segment tables) goes to `$LTA_DATA`
(default `data/work/`, ignored by git). Group names come from the log list: `ltacar` (an LTA car), `lkacar` (a car on LKA)
and `lkacar-lta` (the LKA car run on LTA).

| step | script | needs | output |
|---|---|---|---|
| 1 | `lta_extract_ticks.py LOGS.txt` | openpilot checkout (`OPENPILOT=…`) for `LogReader`; LOGS.txt = `<group> <rlog path>` per line | `ticks/<group>__<segment>.npz`: one row per 50 Hz STEERING_LTA frame with car state, control, learned params, yaw, roll |
| 2 | `lta_limit_census.py` | numpy | `lta_limit_census.json`: where the rate table binds, losses, offsets, learned steer ratio |
| 3 | `lta_vs_lka_metrics.py` | numpy | `lta_vs_lka_metrics.json`: yaw-based tracking by speed and lateral accel |
| 4 | `lta_extra_stats.py` | numpy | `lta_extra_stats.json`: hands-off tracking, driver torque and cuts, band split, before-press, EPS step rates, handback |
| 5 | `lta_stock_camera_census.py LOGS` | OPENPILOT | `lta_stock_camera.npz` (the stock camera's bus-2 STEERING_LTA with driver torque); the PERCENTAGE bins live in `lta_extra_stats.json` |
| 6 | `lta_sharp_curve_decomposition.py` | an opendbc venv (VehicleModel) | `sharp_curve_decomposition.json` |
| 7 | `lta_eps_model.py` | numpy | `eps_model.json`: fitted EPS response, held-out validation |
| 8 | `lta_vm_replay.py` | an opendbc checkout with patches 00-02 (its venv, `PYTHONPATH` at the checkout) | `lta_vm_replay.json` (patch 1 + 2), or `lta_vm_replay_patch1_only.json` with `LTA_REPLAY_FOLLOW=0`: loss per limiter, torque-return steps, replay through the compiled safety |
| 9 | `lta_handback_return.py` | same as 8 | `lta_handback_return.json`: command-to-plan gap after torque returns |
| 10 | `lta_catchup_sim.py` | same as 8, plus `eps_model.json` | `catchup_sim.json`: simulated wheel after catch-ups, current / patch 1 / patch 1+2 |
| 11 | `lta_rate_cap_sweep.py` | same as 10 | `rate_cap_sweep.json`: `MAX_ANGLE_RATE` sweep |
| 12 | `lta_highway_steadiness.py` | same as 8 | `highway_steadiness.json` |
| 17 | `radard_dropout_figures.py [--out img]` | matplotlib | `img/radard_dropout_*.png` from `radard_dropout.json` (14) |
| 18 | `radard_lead_hold_test.py UNPATCHED PATCHED` | numpy | unit test of the radard 3 s lead hold on a radard.py pair (14) |
| 18a | `radard_lane_hold_test.py PATCHED` | numpy | unit test of the radard lane hold on a patched radard.py (14) |
| 18b | `radard_lane_hold_figures.py [--out img]` | matplotlib | `img/radard_lane_hold_*.png` from `radard_lane_hold.json` (14) |
| 19 | `lka_lowpass_figure.py [--out img]` | matplotlib | `img/lka_lowpass_options.png` from `lka_lowpass_and_settings.json` (15); the simulations themselves run on the private drives |
| 20 | `lka_error_lowpass_test.py` | a StarPilot 3296da63 checkout with patch 50 applied (its Python environment) | unit test of the LKA error low-pass (15) |
| 21 | `check_can_filter.py RLOG ... [--json OUT --label NAME]` | OPENPILOT (`LogReader`) | radar CAN filter check (16): board seen, radar left on, `0x343` blocked, firmware edit, heartbeat marker of patched boards, the radar-`0x343` mirror (`0x543`) of the mirror patch; `can_filter_check.json` |
| 22 | `can_filter_flash.py IMAGE [--dry-run]` | `panda` (on the comma, openpilot stopped, debug panda firmware) | reflash the radar CAN filter over CAN (16); refuses unless the board is seen and the car is stopped |
| 23 | `test_can_filter_flash.py` | none | `can_filter_flash.py` against a simulated board (CI) |
| 24 | `test_check_can_filter.py` | none | `check_can_filter.py`'s analysis on synthetic bus data (CI) |
| 25 | `closing_lead_figure.py [--out img]` | matplotlib | `img/closing_lead_options.png` from `closing_lead.json` (17); the takeover census and closed-loop simulations run on the private drives |
| 16 | `lta_release_rule.py [GROUP ...]` | numpy | release-rule study for patch 4: fault share with LTA requested vs released, rule coverage and cost (`lta_release_rule.json`) |
| 15 | `lta_patch3_estimate.py` | numpy | `lta_patch3_estimate.json`: EPS torque fit; why patch 3 cannot be estimated offline |
| 14 | `lta_safety_fuzz.py --seeds 300 [...]` | an opendbc tree (PYTHONPATH) | controller + compiled safety fuzz; results in `lta_safety_fuzz.json` |
| 12d | `lta_misc_counts.py` | numpy | `lta_misc_counts.json`: catch-up episodes, transition shares, desired rates, curve overrides, engagement starts, real-time window, cut episodes, request-cut mismatch |
| 12c | `lta_baseline_faults.py` | numpy | `lta_baseline_faults.json`: LTA fault onsets vs wheel rate |
| 12b | `lta_offset_sensitivity.py` | numpy | `offset_sensitivity.json`: lateral-accel cap binding with an extra angle-offset error |
| 13 | `lta_limits_figure.py [--out DIR]` | matplotlib | all `img/lta_*.png` from the summary JSONs (`LTA_DATA=data/summaries` regenerates the published figures) |

Repo checks: `check_privacy.py` (run before every commit; CI too) and `check_links.py`.
