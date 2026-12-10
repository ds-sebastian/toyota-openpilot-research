# Documentation index

Every document is grouped by topic. Start from the root [README](../README.md) for a high-level summary, or jump straight
into a topic below.

## LTA lateral control (`STEERING_LTA`, RAV4 2023+)

Start at [`lta/README.md`](lta/README.md) for the full status table, patch map, safety warning, and reading order.

- **Findings & models**
  - [What limits LTA steering](lta/what_limits_it.md)
  - [LTA vs LKA](lta/lta_vs_lka.md)
  - [EPS model and closed-loop simulation](lta/eps_model_and_simulation.md)
  - [What Toyota's own camera sends on `STEERING_LTA`](lta/stock_lta_messages.md)
- **Patches & road testing**
  - [LTA patches](lta/patches.md)
  - [Tester guide (sunnypilot)](lta/tester_guide.md)
  - [Road test plan](lta/road_test_plan.md)
- **Upstreaming & reference**
  - [Getting LTA changes merged upstream](lta/upstreaming.md)
  - [PR evidence pack (patch 1)](lta/pr_evidence.md)
  - [comma precedents and Toyota LTA history](lta/comma_precedents_and_history.md)
  - [How comma and the forks drive Toyota LTA](lta/how_forks_drive_lta.md)
  - [Data and methods](lta/data_and_methods.md)

## LKA lateral control & StarPilot settings (RAV4 2022)

- [LKA on StarPilot 7.0.3: a low-pass steering patch that failed on the road, and which settings help this car](lka/starpilot_lowpass_and_settings.md)

## Longitudinal control (`radard` & following)

Start at [`longitudinal/README.md`](longitudinal/README.md) for a combined summary.

- [radard lead dropouts, and two holds to test](longitudinal/radard_lead_dropouts.md)
- [Closing on a slower lead: what helps, and what upstream openpilot already decided](longitudinal/closing_on_a_slower_lead.md)

## Radar CAN filter (`ocelot Pro` + `smart_dsu`)

- [Radar CAN filter: openpilot longitudinal with the radar left on](radar-can-filter/guide.md)

## Dash display (`0x412` `LKAS_HUD`)

- [Dash: LTA icon, lane-line highlight and follow-up dots](dash/lta_display.md)
