# Longitudinal control (`radard` & following)

Studies of openpilot longitudinal control on a Toyota RAV4 Hybrid (2022 platform) paired with the Continental ARS510 radar's
ACC-target profile. Both pages cover behaviour upstream in `radard` / `longitudinal_planner` and in forks (sunnypilot,
StarPilot, FrogPilot).

| Study | Core finding | Confidence | Where | Patches |
|---|---|---|---|---|
| **radard lead dropouts** | `radard` drops a radar-tracked lead whenever filtered camera probability dips ≤ 0.5: 6.2 dropouts ≥ 0.5 s per long-control hour [3.3, 10.0], some on leads leaving the lane. Two holds to test: a fixed 3 s lead hold (driven) and a lane hold that bridges ~2× the in-lane dropout time without holding more on cars that left (replay) | ● logs / ◐ holds (replay) | [radard_lead_dropouts.md](radard_lead_dropouts.md) | [`patches/radard/`](../../patches/README.md#longitudinal-radard-holds) (apply one, not both) |
| **Closing on a slower lead** | Driver brake takeovers while closing are mostly anticipation (plan and model both asked ~−0.2 m/s², driver −1.3). A throttle gate does nothing (and `allow_throttle` is gone upstream, #39097). **Relaxed** (1.75 s on StarPilot) is the one setting that helps (+2.2 m at takeover, 10-15 % less hard braking); upstream removed the longer Relaxed gap in #39440 | ◐ logs & sim | [closing_on_a_slower_lead.md](closing_on_a_slower_lead.md) | settings only (no patch) |

**Scope note:** Measurements are from one RAV4 Hybrid whose ARS510 radar gives `radard` a single stable ACC-target track.
Radars that publish many raw points are untested. See each page for full methodology and bounds.
