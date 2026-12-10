# Patches

All patches and diffs in this repository, grouped by topic and target tree. Before applying any patch that touches panda
safety code (LTA Patch 1), read the [fork policy and risks](../docs/lta/tester_guide.md#before-you-test-commas-fork-policy-and-the-risks).

## LTA lateral control (RAV4 2023+)

Full details and evidence: [`docs/lta/patches.md`](../docs/lta/patches.md). Tester install steps:
[`docs/lta/tester_guide.md`](../docs/lta/tester_guide.md).

### `lta/opendbc/` — opendbc `master` (`66b40028`)

`git format-patch` series. Apply with `git am patches/lta/opendbc/00_*.patch patches/lta/opendbc/01_*.patch` (then `02`, and
`03` on top of `02`, for the experiments).

| File | What | Status |
|---|---|---|
| [`00_opendbc_lta_request_cut_follows_wheel.patch`](lta/opendbc/00_opendbc_lta_request_cut_follows_wheel.patch) | Send measured angle while request is cut at ≥ 500 driver torque | Upstream PR 1 (bug fix) |
| [`01_opendbc_lta_vehicle_model_limits.patch`](lta/opendbc/01_opendbc_lta_vehicle_model_limits.patch) | Vehicle-model lateral limits + engage gate (changes panda safety) | Upstream PR 2 (needs road test) |
| [`02_opendbc_lta_follow_wheel_on_override.patch`](lta/opendbc/02_opendbc_lta_follow_wheel_on_override.patch) | Follow measured wheel while driver torque ≥ 150 | Optional feel experiment |
| [`03_opendbc_lta_driver_blend_EXPERIMENT.patch`](lta/opendbc/03_opendbc_lta_driver_blend_EXPERIMENT.patch) | Gradual yield from 40 to 150 driver torque (on top of `02`) | Road-test experiment |
| [`05_opendbc_lateral_clip_before_rate_limit_PROPOSAL.patch`](lta/opendbc/05_opendbc_lateral_clip_before_rate_limit_PROPOSAL.patch) | Shared helper: lateral-accel limit before jerk limit (fuzz finding) | Separate shared PR |

### `lta/sunnypilot-master/` — sunnypilot `master`'s opendbc (`6ae14e59`, for testers)

Same 0-3 stack ported to sunnypilot `master`. Use these with the [tester guide](../docs/lta/tester_guide.md).

| File | Maps to | Status |
|---|---|---|
| [`30_sunnypilot_master_lta_request_cut_follows_wheel.patch`](lta/sunnypilot-master/30_sunnypilot_master_lta_request_cut_follows_wheel.patch) | Patch 0 | Phase 1 (tester) |
| [`31_sunnypilot_master_lta_vehicle_model_limits.patch`](lta/sunnypilot-master/31_sunnypilot_master_lta_vehicle_model_limits.patch) | Patch 1 | Phase 1 (tester; rebuilds panda) |
| [`32_sunnypilot_master_lta_follow_wheel_OPTIONAL.patch`](lta/sunnypilot-master/32_sunnypilot_master_lta_follow_wheel_OPTIONAL.patch) | Patch 2 | Phase 2a (optional) |
| [`33_sunnypilot_master_lta_driver_blend_EXPERIMENT.patch`](lta/sunnypilot-master/33_sunnypilot_master_lta_driver_blend_EXPERIMENT.patch) | Patch 3 | Phase 2b (experiment, on top of `32`) |

### `lta/sunnypilot-ars510/` — sunnypilot opendbc branch carrying ARS510 `acc`

Same 0-3 stack ported to the sunnypilot opendbc branch with the ARS510 `acc` profile (`19` + `20` also apply to the August
2026 sunnypilot opendbc source).

| File | Maps to |
|---|---|
| [`19_sunnypilot_opendbc_lta_request_cut_follows_wheel.patch`](lta/sunnypilot-ars510/19_sunnypilot_opendbc_lta_request_cut_follows_wheel.patch) | Patch 0 |
| [`20_sunnypilot_opendbc_lta_vehicle_model_limits.patch`](lta/sunnypilot-ars510/20_sunnypilot_opendbc_lta_vehicle_model_limits.patch) | Patch 1 |
| [`21_sunnypilot_opendbc_lta_follow_wheel_OPTIONAL.patch`](lta/sunnypilot-ars510/21_sunnypilot_opendbc_lta_follow_wheel_OPTIONAL.patch) | Patch 2 |
| [`22_sunnypilot_opendbc_lta_driver_blend_EXPERIMENT.patch`](lta/sunnypilot-ars510/22_sunnypilot_opendbc_lta_driver_blend_EXPERIMENT.patch) | Patch 3 |

### `lta/starpilot/` — StarPilot `testing` (`29b703d2`)

Hand ports applied in order (`40` → `43`):

| File | Maps to | Status |
|---|---|---|
| [`40_starpilot_29b703d2_lta_patches_0_1.diff`](lta/starpilot/40_starpilot_29b703d2_lta_patches_0_1.diff) | Patches 0 + 1 (requires panda rebuild) | Tested on LKA car run on LTA |
| [`41_starpilot_29b703d2_lta_patches_2_3.diff`](lta/starpilot/41_starpilot_29b703d2_lta_patches_2_3.diff) | Patches 2 + 3 | Experiment |
| [`42_starpilot_29b703d2_lta_release_in_driver_turns_EXPERIMENT.diff`](lta/starpilot/42_starpilot_29b703d2_lta_release_in_driver_turns_EXPERIMENT.diff) | Patch 4 (release LTA in hard driver turns) | Experiment (1 short drive: 11 → 0 faults) |
| [`43_starpilot_29b703d2_lateral_clip_before_rate_limit.diff`](lta/starpilot/43_starpilot_29b703d2_lateral_clip_before_rate_limit.diff) | Patch 05 (shared helper reorder) | Fuzz fix |

## Longitudinal: `radard` holds

Full details and replay results: [`docs/longitudinal/radard_lead_dropouts.md`](../docs/longitudinal/radard_lead_dropouts.md).
**Apply one option at a time, not both** (they edit the same lines of `radard.py`). No rebuild required (`patch -p1 < file.patch`).

| Option | openpilot `master` (`d95aef46`) | sunnypilot `master` (`1d8788e9`) | StarPilot 7.0 / 7.0.3 (`3296da63`) | Status |
|---|---|---|---|---|
| **Option 1: 3 s lead hold** | [`radard_lead_hold_openpilot_master_d95aef46.patch`](radard/radard_lead_hold_openpilot_master_d95aef46.patch) | [`radard_lead_hold_sunnypilot_master_1d8788e9.patch`](radard/radard_lead_hold_sunnypilot_master_1d8788e9.patch) | [`radard_lead_hold_starpilot_3296da63.patch`](radard/radard_lead_hold_starpilot_3296da63.patch) | Driven (tester diff) |
| **Option 2: lane hold** | [`radard_lane_hold_openpilot_master_d95aef46.patch`](radard/radard_lane_hold_openpilot_master_d95aef46.patch) | — (port by hand) | [`radard_lane_hold_starpilot_3296da63.patch`](radard/radard_lane_hold_starpilot_3296da63.patch) | Alternative (replay only so far) |

## Radar CAN filter (`ocelot Pro` + `smart_dsu`)

Full build, flashing, and verification guide: [`docs/radar-can-filter/guide.md`](../docs/radar-can-filter/guide.md).
Both target RetroPilot `ocelot` commit `94efc67`:

| File | What | Status |
|---|---|---|
| [`smart_dsu_heartbeat_marker_ocelot_94efc67.patch`](can_filter/smart_dsu_heartbeat_marker_ocelot_94efc67.patch) | Turns the 2022 RAV4 `PERMIT_BRAKING` edit into a build switch + adds a version-1 marker in `0x2FF` byte 1 | Builds clean; verified by `check_can_filter.py` |
| [`smart_dsu_radar_acc_mirror_ocelot_94efc67.patch`](can_filter/smart_dsu_radar_acc_mirror_ocelot_94efc67.patch) | Optional (on top of heartbeat marker, version 2): mirrors the radar's own `0x343` to `0x543` so drive logs keep it | Built & reflashed over CAN; checked on logs |

## Dash display (`0x412` `LKAS_HUD`)

Full details and dash photos: [`docs/dash/lta_display.md`](../docs/dash/lta_display.md).

| File | Target | What |
|---|---|---|
| [`10_opendbc_lta_dash_icons.patch`](dash/10_opendbc_lta_dash_icons.patch) | opendbc `master` | DBC `LTA_FOLLOW_UP` bit 38 + green LTA icon, highlight and follow-up dots |
| [`10b_opendbc_lta_dash_icons_on_top_of_00_02.patch`](dash/10b_opendbc_lta_dash_icons_on_top_of_00_02.patch) | opendbc `master` + LTA `00`-`02` | Same change rebased onto LTA patches `00`-`02` |
| [`11_starpilot_toyota_lane_visibility.patch`](dash/11_starpilot_toyota_lane_visibility.patch) | StarPilot / openpilot `controlsd.py` | Populates `hudControl.leftLaneVisible` / `rightLaneVisible` from model lane-line probabilities |

## LKA lateral control (RAV4 2022)

| File | Target | Status |
|---|---|---|
| [`50_starpilot_3296da63_lka_error_lowpass.patch`](lka/50_starpilot_3296da63_lka_error_lowpass.patch) | StarPilot `testing` (`3296da63`) | **Do not use — kept as a negative record.** Looked good in sim, caused a 0.5-0.7 Hz weave on the road ([details](../docs/lka/starpilot_lowpass_and_settings.md)). |
