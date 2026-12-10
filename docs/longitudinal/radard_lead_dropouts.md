# radard lead dropouts, and two holds to test

openpilot's `radard` drops a radar-tracked lead whenever the driving camera becomes unsure for more than a moment. Often the
car is still in the lane, and the planner then stops braking for it. Sometimes the camera is right and the car is leaving
the lane. A fix has to tell those two apart. This page shows how often dropouts happened on one RAV4, why, and two holds
testers can try: the **3 s lead hold** (option 1: fixed 0.7 / 2 m / 3 s limits; the one that has been driven) and the
**lane hold** (option 2, an alternative to investigate: it keeps the radar lead only while that car stays in ego's lane as
the driving model sees it, with no constants of its own). Use one or the other, not both. Numbers:
[`radard_dropout.json`](../../data/summaries/radard_dropout.json), [`radard_lane_hold.json`](../../data/summaries/radard_lane_hold.json);
figures: `tools/radard_dropout_figures.py`, `tools/radard_lane_hold_figures.py`; unit tests: `tools/radard_lead_hold_test.py`,
`tools/radard_lane_hold_test.py`;
diffs: [`patches/radard/`](../../patches/radard/).

## Who this affects

Not only StarPilot. The lead logic involved is upstream openpilot's, and these forks share it:

| software (checked 2026-11-29) | lead check in `radard.get_lead` | option 1: 3 s lead hold | option 2: lane hold |
|---|---|---|---|
| openpilot master (d95aef46) | filtered camera prob > 0.5 | [`radard_lead_hold_openpilot_master_d95aef46.patch`](../../patches/radard/radard_lead_hold_openpilot_master_d95aef46.patch) (unit test 11/11) | [`radard_lane_hold_openpilot_master_d95aef46.patch`](../../patches/radard/radard_lane_hold_openpilot_master_d95aef46.patch) (unit test 9/9) |
| sunnypilot master (1d8788e9) | same (plus a Hyundai-only yRel tweak; `get_lead` also takes `CP`, `CP_SP`) | [`radard_lead_hold_sunnypilot_master_1d8788e9.patch`](../../patches/radard/radard_lead_hold_sunnypilot_master_1d8788e9.patch) (same hold block; applies cleanly; the unit test was not run on this signature) | not ported yet: the same three edits apply, by hand |
| StarPilot 7.0 / 7.0.3 (3296da63) | same | [`radard_lead_hold_starpilot_3296da63.patch`](../../patches/radard/radard_lead_hold_starpilot_3296da63.patch) (unit test 11/11; replayed on this car's drives) | [`radard_lane_hold_starpilot_3296da63.patch`](../../patches/radard/radard_lane_hold_starpilot_3296da63.patch) (unit test 9/9; the replayed rule) |
| FrogPilot (c26a2600) | **raw** camera prob > `lead_detection_probability`, a user setting | none | none. Its existing setting is the lever: lowering the threshold is what the older StarPilot builds did (0.35), with far fewer dropouts (below) |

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

![rates](../../img/radard_dropout_rates.png)

| software | long-control hours | dropouts ≥ 0.5 s per h | ≥ 1 s per h |
|---|---|---|---|
| older StarPilot builds (gate 0.35) | 3.60 | 1.1 [0.3, 2.0] | 0 (90 % upper bound 0.83) |
| StarPilot 7.0, first drives | 0.82 | 6.1 [2.3, 10.6] | 3.7 | 3.7 |
| StarPilot 7.0-family, later drives only (out of sample) | 0.63 | 6.4 [1.6, 11.8] | 3.2 [0, 7.3] | 3.2 [0, 7.3] |
| all StarPilot 7.0-family | 1.45 | 6.2 [3.3, 10.0] | 3.4 [1.3, 6.3] |

90 % segment-block bootstrap intervals.
- **On 7.0, a dropout every ~10 minutes of openpilot longitudinal** (6.2 per hour, ≥ 0.5 s). About half of them last at
  least a second, and most of those happen while the car ahead is closing.
- **The older builds used a 0.35 gate** and had far fewer.
- **Every 7.0 dropout is the camera gate.** Rebuilding `radard`'s filtered probability from the logs matches the logged
  value to within 1e-8, and during every dropout it stayed at or below 0.5 (event medians 0.02-0.33).
- **Not every dropout is a car still in the lane (◐, replay with a lane label).** On the 7.0-family drives, 41 of the
  120 s of dropouts (≥ 0.5 s) involved a car that had moved out of ego's lane, and 64 s a car still in it (the rest is
  ambiguous or unlabelled). The two cases with the hardest outcome, events A and B below, are leads moving 3.3 m off ego's path (A is a
  lane change on video; B has no video).

## What it looks like

![event A](../../img/radard_lane_hold_event_A.png)

**Event A (StarPilot 7.0), the worst case:**
1. The lead is in ego's lane until about 2 s before the dropout. It then moves 3.3 m to the left, into the next lane (top
   panel; video frames agree). The model's path and the path ego actually drove give the same offset.
2. The camera's confidence falls to about 0.2 for 2.8 s and `radard` reports no lead. The planner releases the brake it had
   started.
3. The car now ahead in ego's lane is slower. The radar's ACC target does not switch to it until 4.4 s in, and the planner
   then brakes at −3.0 m/s².

A hold without a lane test (orange) keeps following the car that left and brakes earlier, but for the wrong car: it helps
here only because the new lead happened to be slower. The lane hold (blue, dotted) releases the departing car, like current
`radard`. No radar hold can fix this event on this radar, because it had no track on the new lead until 4.4 s in.

![event A, full](../../img/radard_dropout_event_A.png)

![event B](../../img/radard_dropout_event_B.png)

**Event B (StarPilot 7.0.3):**
1. The lead slows and closes at up to 6 m/s at 50 → 44 m.
2. From 1 s before the dropout it moves to the right: 3.3 m off ego's path by 1.4 s in, and gone from the radar at 1.9 s.
3. The camera's confidence drops from 1.0 to almost 0, `radard` has no lead, and the planner accelerates (up to
   +0.70 m/s²) until the driver brakes, 1.6 s in.

The camera was right that this car left ego's path. A hold without a lane test would have braked for it; the lane hold does not.
What the driver braked for is not known (no video of this drive).

## Option 1: the 3 s lead hold (◐, replay; driven)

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
- **Event A:** 0.5 s into the dropout it requests −1.61 vs −0.10 m/s²; the peak is −2.8 vs −3.0. It does so by following the
  car that moved into the next lane (see above): it helps there only because the new lead happened to be slower.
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
  - the only changed stretch is event B (above), where it brakes for a car that was leaving ego's path;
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
- Driven on this car (StarPilot 7.0.3 and later builds): no problem seen, it rarely acts, and no benefit has been
  measured on the road yet.
- On radars that report many raw points, false matches are more likely than with the ARS510's single ACC target.

## Option 2: the lane hold, an alternative to investigate (◐, replay)

This replaces option 1's fixed limits with what the model already knows. While the camera has no confident lead (its
filtered probability is at or below radard's own 0.5 gate), `radard` keeps the
radar track it followed on the previous frame, as long as:
- the same track still exists;
- it lies within half a lane of the driving model's planned path at that range, with the half width read from the model's
  own lane lines at that range; and
- `radard` did not pick it through its low-speed override (ego below 4 m/s and a point within 1 m sideways, upstream's
  `Track.potential_low_speed_lead`). Without this, a near point the override published while ego was pulling away was held
  after ego passed 4 m/s, and the replay braked to −2.6 m/s² while ego was accelerating away from a stop (one case, below).

```python
def in_ego_lane(track, model):   # within half a lane of the model's planned path at the track's range
  x = track.dRel + RADAR_TO_CAMERA
  half_lane = (interp(x, laneLines[2]) - interp(x, laneLines[1])) / 2
  return abs(-track.yRel - interp(x, model.position)) < half_lane
```

There is no time limit and no new constant: the probability gate is the one `radard` already has, and the lane width and
curve come from the model on every frame. A confident camera lead always wins. Lead one only. 23 changed lines (a helper,
five lines in `RadarD.update`, two in `get_lead`); no car, panda or safety code changes.

**Why the planned path and not a fixed lateral limit.** The radar's own lateral offset is measured straight ahead, so a car
in ego's lane in a curve sits several metres to the side. Each test was scored as a classifier against a lane label built
without the camera: where the car was relative to the path ego drove afterwards, dead-reckoned from wheel speed and yaw
rate (in lane ≤ 1.2 m, out of lane ≥ 2.4 m).

![gates](../../img/radard_lane_hold_gates.png)

| drives | labelled observations | accepts a car outside ego's lane: fixed 2 m / lane lines / **path** | rejects a car in ego's lane: fixed 2 m / lane lines / **path** |
|---|---|---|---|
| StarPilot 7.0-family (design) | 14,495 | 35.1 / 27.6 / **10.8 %** | 15.3 / 1.1 / **0.2 %** |
| development drives | 99,900 | 30.9 / 35.3 / **25.9 %** | 5.6 / 0.8 / **0.3 %** |
| test drives (held out) | 116,603 | 38.1 / 43.8 / **24.0 %** | 7.5 / 1.0 / **0.3 %** |

**What it does to dropouts** (dropouts ≥ 0.5 s split by the same lane label; replayed lead choice; route-block bootstrap
95 %). It is compared with option 1 (the "fixed hold": 3 s, 2 m, probability below 0.7).

![dropouts](../../img/radard_lane_hold_dropouts.png)

| drives | car in ego's lane: dropout s bridged, fixed hold / lane hold | difference | car outside ego's lane: s held, fixed hold / lane hold | difference |
|---|---|---|---|---|
| StarPilot 7.0-family (9 routes) | 20 / 41 of 64 | +22 [+4, +46] | 8 / 0 of 41 | −8 [−15, −3] |
| development (32 routes) | 41 / 71 of 266 | +30 [+4, +70] | 9 / 9 of 122 | 0 [−4, +5] |
| test, held out (70 routes) | 20 / 40 of 193 | +20 [+4, +38] | 18 / 8 of 214 | −9 [−22, +2] |
| fresh 7.0.3 drives (8 routes) | 0 / 3 of 5 | +3 [0, +9] | 0.2 / 0 of 18 | −0.2 [−0.5, 0] |

- It bridges about twice as much in-lane dropout time on every set. Off-lane hold time is lower or equal on every set
  (point estimates; on the test drives the interval, −22 to +2 s, includes no difference).
- Its longest holds are highway leads the camera lost at 100-130 m for 6-9 s, which a 3 s limit cuts off.
- Most in-lane dropout time is still not bridged. On the development and test drives, 61-67 % of it has a confident
  camera lead (> 0.5) that does not match the radar track, so `radard` publishes the camera's lead instead of none. The
  hold leaves that case to the camera.

**Braking, against current `radard`** (frozen scoreboard, hindsight reference, route-block bootstrap 95 % per moving hour):

| drives | hard | mild | missed | unnecessary braking | lead-source flips |
|---|---|---|---|---|---|
| development, 12.7 h | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] | +0.18 s/h [0, +0.60] | +0.2 /h |
| test, held out, 18.2 h | 0 [0, 0] | +0.06 /h [0, +0.19] | 0 [0, 0] | +0.19 s/h [0, +0.55] | +0.4 /h |

Hard braking and missed braking do not change. The cost is a little more braking that the hindsight reference calls
unnecessary: about 3 s more in 18 hours of test drives. The upper end of its interval is above the +0.2 s/h limit this
project uses for "no worse", so the lane hold is a small trade, not a proven free change. The 3 s fixed hold has the same
kind of cost (+0.10 s/h [0, +0.33]) for half the in-lane bridging; against it directly the lane hold adds +0.09 s/h
[0, +0.24] of that braking and 4.6 lead-source flips per hour.

Where the requests differ from current `radard` on the test drives (> 0.3 m/s² for ≥ 0.3 s; 6 stretches, 7 s):
- three are leads in ego's lane, where the lane hold brakes earlier and the reference agrees (−1.07 where it wanted −1.50);
- one brakes less than current `radard` for 0.35 s (−0.60 vs −1.73): the hold kept the radar lead at 49 m while current
  `radard` had moved to a nearer camera lead;
- two follow a car about 2 m off ego's path, one with a −0.90 m/s² request where the reference wanted −0.61.

On the StarPilot 7.0-family drives the lane hold changes no braking at all, while the 3 s fixed hold brakes harder in 5
stretches, each time for a car 2.6-3.6 m off ego's path.

**Fresh drives** (about 3 h of StarPilot 7.0.3 driving, 1.9 h above 5 m/s, recorded after the rule was written and
not used to design or score it until this check; there is no hindsight reference for them). Against current `radard` the lane
hold changes no braking stretch (> 0.3 m/s² for ≥ 0.3 s); it bridges 3.0 of 5.2 s of in-lane dropouts (fixed hold 0.0) and
holds 0.0 of 18 s off-lane (fixed hold 0.2). The first version of the rule had one stretch here: pulling away from 2 to 5 m/s,
a stationary point straight ahead that the low-speed override had published was held past 4 m/s and the replay braked to
−2.6 m/s² while ego kept accelerating. The point's range and its radar speed disagree (by range it moved about 7 m
forward in 2.6 s; its speed read stationary), so what it was is unknown; the driver did not brake for it. The low-speed condition above removes it and changes nothing on
any other drive set: the dropout tables, changed stretches and braking counts are identical, the flip rate and
intervals differ in the second decimal (the table shows the final rule). That condition was added after seeing this case,
so these drives no longer count as untouched for it.

**What the extra "unnecessary" braking is.** Of the 3.5 s the reference calls unnecessary for the lane hold and not for
current `radard`, 2.7 s are one highway moment: a lead in ego's lane at 120 → 100 m, closing at 4.5 m/s. Current `radard`
and the reference's own replay keep switching to the camera lead, which carries no closing speed, and wait until 100 m to
brake to −0.58 m/s². The lane hold keeps the radar lead and eases off gradually from 5 s earlier. That is earlier, gentler
slowing for a real closing car; it counts against the hold only because the reference replay drops the lead the same way.
The other 0.85 s (0.05 s/h) is braking for a car about 2 m off ego's path, the one real cost found.

Against the original recordings (neither moment has a driver brake press): in the highway moment openpilot was driving and
the driver touched no pedal; the real car's acceleration averaged +0.05 m/s² over the scored stretch, the lane hold asked
−0.15, current `radard` +0.40 and the reference +0.36, and all of them then settled at about −0.5. So the lane hold was the
closest to what the car did and the driver accepted. In the 0.85 s case the driver pressed the gas right after, so that
braking was not wanted.

![unnecessary event](../../img/radard_lane_hold_unnecessary_event.png)

**Unit test, 9/9** (`tools/radard_lane_hold_test.py`, on both diffs):
- holds through a 5 s camera dip with the car in the lane;
- releases a car that cuts out once it leaves the lane;
- holds a car 5 m to the side in a curve when it is on the lane;
- a confident camera lead on another object wins;
- a confident camera lead with no radar match stays the camera's;
- releases when the track disappears;
- no hold without model lane lines;
- lead two is never held;
- a near point the low-speed override published while ego was slow is not held once ego passes 4 m/s.

**Limits:**
- Open-loop replay only, one car and one radar type. No road drive with the lane hold yet; option 1 stays the driven one.
- What the near point in the −2.6 m/s² case was is unknown: its range and radar speed disagree and no video was stored.
- The lane label is derived from ego's own path: an ego lane change, a turn, or ego's own position in the lane moves it.
- The planned path can cut a curve. On one road-test curve the lead sat centred between the lane lines but 1.3-2.1 m from
  the planned path, and the lane hold did not hold it (a 0.7 s dropout).
- On this radar `radard` sees one track, the ACC target. On radars that report many raw points, the lane test is what
  keeps a hold off a neighbouring point; that is untested.

## Testing it

Pick the diff for your software and option from "Who this affects" above. Each has apply / revert instructions in its
header. Apply one option at a time: both edit the same lines of `get_lead`, so revert one before applying the other. A fork
whose `get_lead` and `RadarD.update` match openpilot master's can use the master diff with `patch -p1` from its openpilot
root. Check `--dry-run` first; if it doesn't apply cleanly, don't force it.

On the device, parked, from `/data/openpilot`: `patch -p1 < <file>.patch`; undo with `patch -R -p1 < <file>.patch`.
`radard` is Python, so no rebuild is needed; the next drive uses it, and a software update removes it. Report fewer late
brakes behind a car that stayed in your lane, and any brake for a car that had already left the lane (bookmark it), with
the route and build.
