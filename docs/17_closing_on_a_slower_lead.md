# 17 Closing on a slower lead: what helps, and what upstream openpilot already decided

Drivers on openpilot longitudinal sometimes brake themselves while the car closes on a slower lead at a normal following
distance. This page looks at those takeovers on one RAV4 and tests the obvious fixes in closed-loop simulation. The fixes are a
"gas gate" (no throttle while closing near the follow distance), StarPilot's Lead Approach Buffer, a stiffer MPC response, and the
personalities. Numbers: [`closing_lead.json`](../data/summaries/closing_lead.json); figure: `tools/closing_lead_figure.py`.

**Scope.** One RAV4 Hybrid (2022 platform), one driver, openpilot longitudinal with the ARS510 ACC-target radar profile:
- **Drives:** StarPilot 7.x, 2.55 h engaged, 1.75 h following a lead outside experimental mode.
- **Simulation:** the device build (StarPilot `testing` 18c647e1) with an earlier 3 s radard lead hold (fixed 2 m limit; see [14](14_radard_lead_dropouts.md) for the lane hold that replaces it),
  run closed loop against a first-order car model, without the driver's pedals.
- **Confidence:** everything below is ◐ (logs and simulation) or ○ (candidate). No change has been driven.

## Summary

| option | what it does on this car | verdict |
|---|---|---|
| Gas gate (`allow_throttle = False` while closing inside 1.2 × follow time) | `allow_throttle` only caps the cruise target at "coast" (about −0.3 m/s²), and the planner takes the lowest of cruise and the lead MPC. In the logs, the plan was already at or below that cap about half the time the gate's condition held; the sim confirms it changes nothing (+0.1 m closest gap) | ◐ no effect; not possible upstream (field removed) |
| Lead Approach Buffer (StarPilot setting) | +0.2 m gap when the driver braked, +0.3-0.5 m closest gap, a little less hard braking | ◐ near-free, small |
| Jerk factor 0.5-0.7 with the Standard gap | command at the takeover ≤ 0.05 m/s² firmer, +0.2-0.4 m closest gap | ◐ too small alone |
| **Relaxed personality (1.75 s in StarPilot)** | **+2.2 m gap when the driver braked, +2.6-3.5 m closest gap, 10-15 % less time braking at ≤ −2 m/s²; gives up about 4 m of distance per simulated window (20-50 s)** | **◐ the one setting that helps** |
| Relaxed + Lead Approach Buffer, or Relaxed + jerk 0.5 | a further +0.4-0.8 m; Relaxed + jerk 0.5 has the least hard braking (−17 to −26 %) | ○ candidates; the jerk sliders need StarPilot's custom personalities |
| Aggressive (1.25 s, jerk 0.5) | −1.7 m when the driver braked, +9-19 % hard braking | ◐ the wrong direction |

![options](../img/closing_lead_options.png)

## The takeovers (◐ logs)

There were 40 brake takeovers behind a radar lead (openpilot longitudinal active, not experimental, above 5 m/s). The classes are
rule-based:

| class | n | speed | time gap | closing | lead accel | plan | model | driver (2 s after) |
|---|---|---|---|---|---|---|---|---|
| closing on a slower lead | 13 | 20.0 m/s | 2.07 s | 1.38 m/s | −0.50 | −0.22 | −0.22 | −1.31 |
| turn or exit (blinker or wheel) | 10 | 19.0 | 2.20 | 0.19 | −0.05 | −0.05 | −0.11 | −1.35 |
| not closing | 9 | 20.6 | 1.81 | −0.38 | −0.09 | +0.15 | +0.02 | −1.17 |
| stop ahead | 4 | 8.8 | 3.59 | −0.14 | +0.29 | +0.63 | +0.29 | −2.38 |
| lead braking hard | 4 | 13.7 | 2.66 | 4.31 | −3.05 | −2.07 | −0.68 | −3.16 |

All values are medians. Accelerations are in m/s², taken one tick before the press. "Plan" is the logged planner target; "model"
is the driving model's own `desiredAcceleration`.

In the closing class the planner and the driving model agreed: both asked for about −0.2 m/s², at a time gap above the 1.45 s
target, while the driver braked to −1.3.

Without the driver, the simulated planner reached −1 m/s² in 7 of the 13, about 1 s after the press. It reached the driver's own
peak in 3. In 6 of the 13 the lead slowed by 3 m/s or more within 8 s, so the driver was early but right. In the others the lead
barely slowed and the gap stayed 25-47 m. Two cases came closer than 4 s to collision.

So the takeovers are mostly anticipation: the driver reads a slowdown a second before the radar lead shows it. They are not the
planner refusing to brake.

## What upstream openpilot already changed (● code, master 8201ea4179, 2026-12-08)

- **[#39097](https://github.com/commaai/openpilot/pull/39097) "Remove obsolete Chill mode code" (2026-10-16).** It removed
  `allow_throttle`, its coast cap and the separate experimental path. The planner now always takes
  `min(lead MPC, cruise, model desiredAcceleration)`. A gas gate has nothing to hook into upstream.
- **[#39440](https://github.com/commaai/openpilot/pull/39440) (2026-11-23).** It gave Relaxed the same 1.45 s follow time as
  Standard and moved the personalities' difference to acceleration. The one setting that helped here is the longer gap, which
  upstream has just taken out.
- **[#39445](https://github.com/commaai/openpilot/pull/39445) (2026-11-28).** The lead MPC now uses the model's predicted lead
  trajectory, upstream's mechanism for a lead that is about to slow. StarPilot 18c647e1 carries the same idea, and the simulation
  includes it. In these takeovers the model's lead and action were no firmer than the plan.

Upstream PR outlook: comma's direction is the driving model, not MPC knobs. The only lever with an effect here, a longer gap,
was removed on purpose a few weeks ago. A PR from one car and one driver would not be accepted. It would take multi-car
takeover data showing the 1.45 s gap causes them.

## How to try it (StarPilot)

1. **Personality → Relaxed.** On StarPilot with custom personalities off (the default), that is the built-in 1.75 s. With
   custom personalities on, check `RelaxedFollow`, which may be set lower.
2. Optionally turn on **Lead Approach Buffer** ([15](15_lka_lowpass_and_starpilot_settings.md#lead-approach-buffer--sim)).
3. Leave throttle gating alone. Experimental mode was not judged here: its model plan cannot be replayed closed loop.

## Method notes

- **Takeover windows:** each runs from the press −10.5 s to +8.5 s, with the loop closed 7.5 s before the press.
- **Following windows:** 93 where the Lead Approach Buffer would act and 52 random, over 1.45 long-control hours.
- **Scoring:** paired against the device build, with segment-block bootstrap 90 % intervals.
- **Fidelity:** the device build replayed open loop against plans logged by earlier 7.x builds gives |aTarget difference| median
  0.03-0.04 m/s².
- **Relaxed's gains are a lower bound.** Each window starts from the logged state and has only a few seconds to open the gap. At
  steady state, Relaxed adds 0.3 s × speed (about 6 m at 20 m/s).
- **Not tested:** other cars, other drivers, upstream master itself, and experimental mode (its numbers are not used).
