# 14 radard lead dropouts, and a lead-hold fix to test

openpilot's `radard` can drop a radar-tracked lead car that is still clearly there, whenever the driving camera becomes
unsure for more than a moment. The planner then stops braking for it, and once the lead comes back it can have to brake late.
This page shows how often it happened on one RAV4, why, and a small fix testers can try. Numbers:
[`radard_dropout.json`](../data/summaries/radard_dropout.json); figures: `tools/radard_dropout_figures.py`; unit test:
`tools/radard_lead_hold_test.py`; diffs: [`patches/radard/`](../patches/radard/).

## Who this affects

Not only StarPilot. The lead logic involved is upstream openpilot's, and these forks share it:

| software (checked 2026-11-29) | lead check in `radard.get_lead` | diff to test |
|---|---|---|
| openpilot master (d95aef46) | filtered camera prob > 0.5 | [`radard_lead_hold_openpilot_master_d95aef46.patch`](../patches/radard/radard_lead_hold_openpilot_master_d95aef46.patch) (unit test 11/11) |
| sunnypilot master (1d8788e9) | same (plus a Hyundai-only yRel tweak; `get_lead` also takes `CP`, `CP_SP`) | [`radard_lead_hold_sunnypilot_master_1d8788e9.patch`](../patches/radard/radard_lead_hold_sunnypilot_master_1d8788e9.patch) (same hold block; applies cleanly; the unit test was not run on this signature) |
| StarPilot 7.0 / 7.0.3 (3296da63) | same | [`radard_lead_hold_starpilot_3296da63.patch`](../patches/radard/radard_lead_hold_starpilot_3296da63.patch) (unit test 11/11; replayed on this car's drives) |
| FrogPilot (c26a2600) | **raw** camera prob > `lead_detection_probability`, a user setting | none. Its existing setting is the lever: lowering the threshold is what the older StarPilot builds did (0.35), with far fewer dropouts (below) |

It matters when openpilot controls speed (openpilot longitudinal) and the car's radar interface gives `radard` radar tracks.
With stock ACC, or on vision-only cars, there is no radar lead to drop.

**Scope of the evidence.** Every measurement here is from one RAV4 whose ARS510 radar gives `radard` a single, stable,
high-confidence track. The mechanism (the camera gate) is the same on every fork in the table. How often it happens, and how
the hold behaves, can differ on cars whose radars report many raw points: track IDs change more often and false matches are
more likely. That is untested.

## Setup (where the numbers come from)

- **Car:** RAV4 Hybrid (2022 platform) with openpilot longitudinal control. Its radar is a Continental ARS510, which gives
  `radard` a single high-confidence "ACC target" track.
- **Software:** older StarPilot builds and StarPilot 7.0 / 7.0.3. 7.0 uses upstream openpilot's `radard`, and openpilot
  master has the same lead logic.
- **What counts as a dropout:** openpilot longitudinal active, faster than 5 m/s, the radar's ACC target in the path within
  60 m, and no `radard` lead, for at least 0.5 s.

## How `radard` picks the lead

`radard` matches a radar track to the lead only while the camera's lead probability is above 0.5. Since
[openpilot #37879](https://github.com/commaai/openpilot/pull/37879) (May 2026) that probability is filtered: it jumps up at
once and decays with a 0.2 s time constant. That fixed short flickers. A camera that stays unsure for longer still drops the
radar lead, even though the same radar track is right there.

## How often (●, observed in logs; rates derived)

![rates](../img/radard_dropout_rates.png)

| software | long-control hours | dropouts ≥ 0.5 s per h | ≥ 1 s per h |
|---|---|---|---|
| older StarPilot builds (gate 0.35) | 3.60 | 1.1 [0.3, 2.0] | 0 (90 % upper bound 0.83) |
| StarPilot 7.0, first drives | 0.82 | 6.1 [2.3, 10.6] | 3.7 |
| StarPilot 7.0-family, later drives only (out of sample) | 0.63 | 6.4 [1.6, 11.8] | 3.2 [0, 7.3] |
| all StarPilot 7.0-family | 1.45 | 6.2 [3.3, 10.0] | 3.4 [1.3, 6.3] |

90 % segment-block bootstrap intervals.
- **On 7.0, a dropout every ~10 minutes of openpilot longitudinal** (6.2 per hour, ≥ 0.5 s). About half of them last at
  least a second, and most of those happen while the car ahead is closing.
- **The older builds used a 0.35 gate** and had far fewer.
- **Every 7.0 dropout is the camera gate.** Rebuilding `radard`'s filtered probability from the logs matches the logged
  value to within 1e-8, and during every dropout it stayed at or below 0.5 (event medians 0.02-0.33).

## What it looks like

![event A](../img/radard_dropout_event_A.png)

**Event A (StarPilot 7.0), the worst case:**
1. The car ahead slows; the radar keeps tracking it the whole time (top panel).
2. The camera's confidence falls to about 0.2 for 2.8 s (second panel), so `radard` reports no lead (third panel).
3. The planner releases the brake it had started (bottom panel, orange), while the gap closes at 5-6 m/s.
4. When the lead comes back, it has to brake at −3.0 m/s².

With the fix (green), `radard` keeps the radar track. Braking continues smoothly and reaches −2.3 m/s² 0.8 s sooner, with a
slightly lower peak (−2.8 instead of −3.0 m/s²).

![event B](../img/radard_dropout_event_B.png)

**Event B (StarPilot 7.0.3):**
1. A radar lead closes at up to 6 m/s at 50 → 44 m.
2. The camera's confidence drops from 1.0 to almost 0 for 1.6 s, and `radard` has no lead.
3. The planner accelerates (up to +0.70 m/s²) until the driver brakes, 1.6 s in.

With the fix (green), `radard` holds the radar lead for 1.7 s and the planner brakes instead, down to −1.6 m/s², about
1.1 s before the driver did. Current `radard` (orange) accelerates at up to +0.9 m/s² toward the closing car.

## The fix: hold the matched radar lead while the camera is unsure (◐, replay)

While the camera's (filtered) lead probability is below 0.7, `radard` keeps the radar track it followed on the previous
frame, if all of these hold:
- the same track still exists;
- it is within 2 m laterally;
- at most 3 s have passed.

A confident camera lead (≥ 0.7) always wins, so a car that really cuts out is still released. Lead one only. About 15 lines
in `get_lead()`; no car, panda or safety code changes.

**Evidence** (open-loop replay through unchanged openpilot `radard` + planner code on this car's logs):
- **Unit test, 11/11:**
  - holds through a camera dip;
  - a confident camera on another object wins;
  - no hold at 2.5 m lateral;
  - expires at 3 s;
  - ends when the track disappears;
  - no hold at exactly 0.70;
  - lead two is never held.

  It passes on both the StarPilot 7.0.3 port and the openpilot-master diff.
- **Event A:** 0.5 s into the dropout it requests −1.61 vs −0.10 m/s²; the peak is −2.8 vs −3.0.
- **18 h of test drives** (scored against a hindsight reference):
  - hard, mild and missed braking unchanged;
  - lead-source switching −4.1 per hour;
  - cost: +0.10 s per hour of unnecessary braking [0, +0.33], i.e. 1.7 s more in 18 h, mostly gentle.
- **Later 7.0 drives** (0.38 h, out of sample):
  - dropouts ≥ 1 s go from 3 to 1;
  - one 0.5 s stretch changed, braking −1.06 instead of −0.38 m/s² for a car slowing at 30 m (the logged drive then braked
    −1.17).
  - Four of six dropouts broke while the camera was still at 0.71-0.99. The fix leaves those to the camera by design.
- **First StarPilot 7.0.3 drives** (0.82 moving h, 68 segments):
  - the only changed stretch is event B (above);
  - lead-one drops of any kind go from 14 to 13 (≥ 0.5 s) and from 7 to 6 (≥ 1 s);
  - the other 13 happened with the camera at 0.85-1.00, cars the camera saw leave, and are left alone by design. That
    includes the set's hardest request (−3.45 m/s²).

  This replay counts every lead-one drop, a broader definition than the dropout table above.

**Why the 0.7 limit and the narrow hold.** comma closed a broader radar-matching change
([openpilot #35079](https://github.com/commaai/openpilot/pull/35079)) for "too many false positives". A hold on any lost
match failed in our replay for the same reason: it braked for cars that had genuinely cut out, where the camera was ≥ 0.89
confident. Limiting it to the same track, a weak camera, 2 m and 3 s keeps that case out.

**Limits:**
- Open-loop replay only, one car and one radar type.
- The ACC target is a radar-internal track, a dependent witness rather than ground truth.
- The 0.7 / 2 m / 3 s values were set by inspection, not swept. A higher limit would have caught three of the four
  remaining later dropouts, but is untested.
- No road test with the fix on 7.0.3 yet.
- On radars that report many raw points, false matches are more likely than with the ARS510's single ACC target.

## Testing it

Pick the diff for your software from "Who this affects" above. Each has apply / revert instructions in its header. A fork
whose `get_lead` matches openpilot master's can use the master diff with `patch -p1` from its openpilot root. Check
`--dry-run` first; if it doesn't apply cleanly, don't force it.

On the device, parked, from `/data/openpilot`: `patch -p1 < <file>.patch`; undo with `patch -R -p1 < <file>.patch`.
`radard` is Python, so no rebuild is needed; the next drive uses it, and a software update removes it. Report fewer late
brakes behind a car that was clearly there, and any brake for a car that had already left the lane (bookmark it), with the
route and build.
