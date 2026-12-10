# Data summaries

All numbers and figures in `docs/` come from anonymised summary JSONs under `data/summaries/`. Raw drive recordings stay
private; drives are referred to only by anonymised groups (see [`docs/lta/data_and_methods.md`](../docs/lta/data_and_methods.md)).

## LTA lateral control

| File | Producer | Cited in |
|---|---|---|
| [`lta_limit_census.json`](summaries/lta_limit_census.json) | `tools/lta_limit_census.py` | [what_limits_it.md](../docs/lta/what_limits_it.md), [pr_evidence.md](../docs/lta/pr_evidence.md) |
| [`second_car_census.json`](summaries/second_car_census.json) | `tools/lta_limit_census.py` | [what_limits_it.md](../docs/lta/what_limits_it.md) |
| [`lta_vs_lka_metrics.json`](summaries/lta_vs_lka_metrics.json) | `tools/lta_vs_lka_metrics.py` | [lta_vs_lka.md](../docs/lta/lta_vs_lka.md) |
| [`lta_extra_stats.json`](summaries/lta_extra_stats.json) | `tools/lta_extra_stats.py`, `tools/lta_stock_camera_census.py` | [what_limits_it.md](../docs/lta/what_limits_it.md), [lta_vs_lka.md](../docs/lta/lta_vs_lka.md), [stock_lta_messages.md](../docs/lta/stock_lta_messages.md) |
| [`sharp_curve_decomposition.json`](summaries/sharp_curve_decomposition.json) | `tools/lta_sharp_curve_decomposition.py` | [what_limits_it.md](../docs/lta/what_limits_it.md) |
| [`eps_model.json`](summaries/eps_model.json) | `tools/lta_eps_model.py` | [eps_model_and_simulation.md](../docs/lta/eps_model_and_simulation.md) |
| [`lta_vm_replay.json`](summaries/lta_vm_replay.json) | `tools/lta_vm_replay.py` | [what_limits_it.md](../docs/lta/what_limits_it.md), [patches.md](../docs/lta/patches.md) |
| [`lta_vm_replay_patch1_only.json`](summaries/lta_vm_replay_patch1_only.json) | `tools/lta_vm_replay.py` (`LTA_REPLAY_FOLLOW=0`) | [patches.md](../docs/lta/patches.md) |
| [`lta_handback_return.json`](summaries/lta_handback_return.json) | `tools/lta_handback_return.py` | [what_limits_it.md](../docs/lta/what_limits_it.md), [patches.md](../docs/lta/patches.md) |
| [`catchup_sim.json`](summaries/catchup_sim.json) | `tools/lta_catchup_sim.py` | [eps_model_and_simulation.md](../docs/lta/eps_model_and_simulation.md) |
| [`rate_cap_sweep.json`](summaries/rate_cap_sweep.json) | `tools/lta_rate_cap_sweep.py` | [eps_model_and_simulation.md](../docs/lta/eps_model_and_simulation.md) |
| [`highway_steadiness.json`](summaries/highway_steadiness.json) | `tools/lta_highway_steadiness.py` | [what_limits_it.md](../docs/lta/what_limits_it.md) |
| [`offset_sensitivity.json`](summaries/offset_sensitivity.json) | `tools/lta_offset_sensitivity.py` | [what_limits_it.md](../docs/lta/what_limits_it.md) |
| [`lta_baseline_faults.json`](summaries/lta_baseline_faults.json) | `tools/lta_baseline_faults.py` | [what_limits_it.md](../docs/lta/what_limits_it.md) |
| [`lta_misc_counts.json`](summaries/lta_misc_counts.json) | `tools/lta_misc_counts.py` | [what_limits_it.md](../docs/lta/what_limits_it.md) |
| [`lta_patch3_estimate.json`](summaries/lta_patch3_estimate.json) | `tools/lta_patch3_estimate.py` | [patches.md](../docs/lta/patches.md) |
| [`lta_release_rule.json`](summaries/lta_release_rule.json) | `tools/lta_release_rule.py` | [patches.md](../docs/lta/patches.md) |
| [`lta_safety_fuzz.json`](summaries/lta_safety_fuzz.json) | `tools/lta_safety_fuzz.py` | [pr_evidence.md](../docs/lta/pr_evidence.md) |

## LKA & StarPilot settings

| File | Producer | Cited in |
|---|---|---|
| [`lka_lowpass_and_settings.json`](summaries/lka_lowpass_and_settings.json) | private-drive replay/sim; figure via `tools/lka_lowpass_figure.py` | [starpilot_lowpass_and_settings.md](../docs/lka/starpilot_lowpass_and_settings.md) |

## Longitudinal control

| File | Producer | Cited in |
|---|---|---|
| [`radard_dropout.json`](summaries/radard_dropout.json) | private-drive replay; figures via `tools/radard_dropout_figures.py` | [radard_lead_dropouts.md](../docs/longitudinal/radard_lead_dropouts.md) |
| [`radard_lane_hold.json`](summaries/radard_lane_hold.json) | private-drive replay; figures via `tools/radard_lane_hold_figures.py` | [radard_lead_dropouts.md](../docs/longitudinal/radard_lead_dropouts.md) |
| [`closing_lead.json`](summaries/closing_lead.json) | private-drive sim; figure via `tools/closing_lead_figure.py` | [closing_on_a_slower_lead.md](../docs/longitudinal/closing_on_a_slower_lead.md) |

## Radar CAN filter

| File | Producer | Cited in |
|---|---|---|
| [`can_filter_check.json`](summaries/can_filter_check.json) | `tools/check_can_filter.py --json` | [guide.md](../docs/radar-can-filter/guide.md) |

## Dash display

| File | Producer | Cited in |
|---|---|---|
| [`lta_follow_up_display.json`](summaries/lta_follow_up_display.json) | private-drive census | [lta_display.md](../docs/dash/lta_display.md) |
