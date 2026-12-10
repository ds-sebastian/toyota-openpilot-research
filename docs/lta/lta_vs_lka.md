# LTA vs LKA

The RAV4 can be steered two ways:
- **LTA, angle control.** openpilot sends an angle, and the EPS holds it.
- **LKA, torque control.** openpilot sends a motor torque, and the driver's torque adds to it.

Upstream uses LTA on the RAV4 2023+ and LKA on the 2019-2022 platforms. Some 2023+ cars (Japanese-built hybrids, EPS
`8965B42371`) also accept LKA when set by hand to the 2022 platform. comma whitelisted that firmware for LKA in openpilot #29896,
then reverted it in #29978 because the stock camera steers with LTA. Numbers:
[`lta_extra_stats.json`](../../data/summaries/lta_extra_stats.json), [`lta_vs_lka_metrics.json`](../../data/summaries/lta_vs_lka_metrics.json).

The groups:

| group | car | control | engaged h (> 5 m/s) |
|---|---|---|---|
| LTA car | 2025 RAV4 Hybrid | LTA | 13.5 |
| LKA car | RAV4 Hybrid, EPS `8965B42371`, run as RAV4 2022 | LKA + NNLC | 19.6 |
| LKA car on LTA | the same car, fingerprinted as 2023 by one fork | LTA | 0.15 |

The first two differ in car, driver and roads. The third is the only same-car, same-driver LTA sample, and it is small. The
comparison is cross-car (◐) except where the third group is used.

## Tracking the plan

The metric is yaw-rate curvature against openpilot's desired curvature, above 10 m/s, with the best lag (0.32 s LTA, 0.28 s LKA).
These are frames where the driver is not pressing, so for LTA they exclude the 37 % of time the driver is pressing
(survivorship: these are LTA's easy frames).

| desired lateral accel | LTA car: achieved / desired | LKA car | minutes (LTA / LKA) |
|---|---|---|---|
| 0.5-1 m/s² | **0.997** | 0.956 | 34 / 74 |
| 1-1.5 | **0.978** | 0.959 | 5.6 / 21 |
| 1.5-2 | 0.944 | **1.008** | 1.0 / 4.9 |
| 2-3 | 0.872 | **0.949** | 0.2 / 0.8 |

- **Below 1 Hz,** the error that matters for holding the lane, the two are equal: 0.061 vs 0.063 m/s² RMS above 15 m/s.
- **Above 1 Hz,** LTA's error is higher (0.112 vs 0.092). The steering wheel jitters the same on both (0.22° RMS above 1 Hz),
  so that difference comes from the yaw signal or the body, not from steering.
- **Sharp curves.** In the 2-3 m/s² bin the EPS reaches 0.92 of the command. Hands-off sharp curves are rare: 12 s of 13.5 h.

## Driver workload

| | LTA car | LKA car on LTA | LKA car |
|---|---|---|---|
| driver pressing in curves ≥ 0.7 m/s² | 70 % | 90 % | 38 % |
| driver torque > 100, all engaged | 37 % | 49 % | 19 % |
| driver torque p50 / p90 | 66 / 171 | 99 / 187 | 38 / 135 |
| LTA torque cut (driver ≥ 150) | 15 % | 20 % | none |

An earlier same-car comparison on the LKA car (a separate study, its data not in this repo) found the same: drivers pressed in 82-96 % of curve time on LTA and 11-36 % on
LKA, with hand torque 168-199 against 30-76 into the turn.

## Why drivers press on LTA

Two explanations fit. Either LTA under-delivers and the driver reacts, or the driver's hands start the loop. The 1.5 s before
driver torque first crosses 100 in a curve tell them apart:

| | events | achieved / desired before the press (p25 / p50 / p75) | short by > 10 % |
|---|---|---|---|
| LTA car | 137 | 0.91 / **0.985** / 1.04 | 23 % |
| LKA car | 597 | 0.86 / 0.94 / 1.00 | 35 % |

On LTA the car is on the plan when the driver starts pressing. So the pressing is not mainly a reaction to LTA under-steering
(◐). The reading consistent with the data:
1. The EPS holds the commanded angle stiffly. A resting hand meets resistance, as it does not on LKA, where the driver's torque
   adds.
2. Once the hand reaches 150, openpilot cuts LTA torque completely.
3. The wheel then goes where the hand puts it (64 % past the command), and the driver carries the curve.
4. When the driver eases off, torque returns, often with a yank toward a stale angle, and the driver presses again (75-87 % within 1 s).

Toyota's own camera handles the same situation by fading authority from about 40 units of driver torque ([stock LTA messages](stock_lta_messages.md)). That is also
"limp", only gradual.

## What would make LTA beat LKA

- **Tracking:** already at LKA's level or better in the curves that make up nearly all driving. The sharp-curve gap
  (≥ 1.5 m/s²) is about 1 min of data. It mixes the EPS shortfall under load with vehicle-model error, and neither has a
  clean opendbc-side fix.
- **Workload:** needs the stiff-then-limp loop changed. Patch 3 ([patches](patches.md)) makes the angle command yield gradually to driver torque,
  so a resting hand moves the wheel a little instead of fighting it, and full torque stays on until the cut. Only a road test
  can show whether that lowers pressing time toward LKA's 38 %.
