# Toyota RAV4 (TSS 2 / 2.5) openpilot research

Research notes, data summaries, figures, tools and patches for openpilot on the Toyota RAV4 outside the radar. The radar
(Continental ARS510) work lives in its own repository, [`ds-sebastian/ars510-radar`](https://github.com/ds-sebastian/ars510-radar).

Confidence marks used throughout: **●** confirmed (observed on the car or in logs at the stated scope), **◐** likely
(derived, or inferred with strong support), **○** candidate (plausible, untested). Every number traces to a summary JSON in
[`data/summaries/`](data/README.md) and a script in [`tools/`](tools/README.md).

## Topics at a glance

| Topic | Summary | Confidence | Docs | Patches / Tools |
|---|---|---|---|---|
| **LTA lateral control** (`STEERING_LTA`, RAV4 2023+) | What limits LTA vs LKA, EPS speed and faults, vehicle-model limits (two-PR upstream stack), optional feel/release experiments, and tester/upstreaming guides | ● logs / ◐ replay & sim | [docs/lta/](docs/lta/README.md) | [patches/lta/](patches/README.md#lta-lateral-control-rav4-2023) |
| **LKA & StarPilot settings** (torque steering, RAV4 2022) | 1 Hz LKA error low-pass looked good in sim but caused a 0.5-0.7 Hz weave on the road (**do not use**); which StarPilot 7.0.3 settings actually help | ● road (patch) / ◐ sim (settings) | [starpilot_lowpass_and_settings.md](docs/lka/starpilot_lowpass_and_settings.md) | [patches/lka/](patches/README.md#lka-lateral-control-rav4-2022) (record only) |
| **Longitudinal control** (`radard` & following) | `radard` drops radar-tracked leads when camera confidence dips (~6.2 / h on openpilot master / sunnypilot / StarPilot 7.0); two hold patches to test; why drivers brake while closing on a slower lead and why Relaxed helps | ● logs / ◐ replay & sim | [docs/longitudinal/](docs/longitudinal/README.md) | [patches/radard/](patches/README.md#longitudinal-radard-holds) |
| **Radar CAN filter** (`ocelot Pro` + `smart_dsu`) | Build, patch, wire, flash over CAN from the comma, and verify the board that keeps stock PCS / AEB and radar leads with openpilot longitudinal | ● logs (2 cars) + source | [guide.md](docs/radar-can-filter/guide.md) | [patches/can_filter/](patches/README.md#radar-can-filter-ocelot-pro--smart_dsu), [`check_can_filter.py`](tools/check_can_filter.py), [`can_filter_flash.py`](tools/can_filter_flash.py) |
| **Dash display** (`0x412` `LKAS_HUD`) | Green LTA icon (`LKAS_STATUS` 2), lane-line highlight (`BARRIERS`), and the "follow-up" three-dots bit (bit 38) | ● on the dash | [lta_display.md](docs/dash/lta_display.md) | [patches/dash/](patches/README.md#dash-display-0x412-lkas_hud) |

## Quick links by goal

- **I want to build, flash, or verify a radar CAN filter:** start with the [radar CAN filter guide](docs/radar-can-filter/guide.md)
  and [`tools/check_can_filter.py`](tools/check_can_filter.py) / [`tools/can_filter_flash.py`](tools/can_filter_flash.py).
- **I want to test the LTA steering patches on a RAV4 2023+:** read the [LTA overview](docs/lta/README.md) and the
  [tester guide](docs/lta/tester_guide.md) (note: Patch 1 changes panda safety — read the
  [fork policy & risks](docs/lta/tester_guide.md#before-you-test-commas-fork-policy-and-the-risks) first).
- **I want to reduce `radard` lead dropouts under openpilot longitudinal:** read
  [radard lead dropouts](docs/longitudinal/radard_lead_dropouts.md) and pick one hold from [`patches/radard/`](patches/README.md#longitudinal-radard-holds).
- **I want practical settings for StarPilot 7.x on a RAV4 2022:** see
  [LKA & StarPilot settings](docs/lka/starpilot_lowpass_and_settings.md) and
  [closing on a slower lead](docs/longitudinal/closing_on_a_slower_lead.md).
- **I want to review the upstream LTA PRs and evidence:** see the [PR evidence pack](docs/lta/pr_evidence.md) and
  [getting LTA changes merged upstream](docs/lta/upstreaming.md).
- **I want the green LTA icon and follow-up dots on the cluster:** see [dash LTA display](docs/dash/lta_display.md).

## Repository layout

| Directory | Contents |
|---|---|
| [`docs/`](docs/README.md) | Research notes and guides, grouped by topic (`lta/`, `lka/`, `longitudinal/`, `radar-can-filter/`, `dash/`). |
| [`patches/`](patches/README.md) | All patches and diffs, grouped by topic and target fork (`lta/`, `radard/`, `can_filter/`, `dash/`, `lka/`). |
| [`tools/`](tools/README.md) | Analysis, safety replay, simulation, figure generation, CAN filter utilities, and repo checks. |
| [`data/`](data/README.md) | Anonymised JSON summaries (`data/summaries/`) behind every published number and figure. Raw logs stay private. |
| `img/` | Figures generated from `data/summaries/` plus dash photos. |

## Privacy and contributing

Raw drives stay private and are referred to only by anonymised groups (see [LTA data & methods](docs/lta/data_and_methods.md)).
Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). Run `python tools/check_privacy.py` and `python tools/check_links.py`
before every commit; CI runs both.

## Credits

The LTA vehicle-model limits work (Patch 1) started from [smasher816](https://github.com/smasher816) (Rowan), with
PureElectricityS pointing to comma's 0.9.9 plan — see [LTA overview: Credits](docs/lta/README.md#credits) for the full
breakdown.
