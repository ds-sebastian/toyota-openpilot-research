# Tester guide: LTA patch on a RAV4 2023+ (sunnypilot)

For an LTA car, a RAV4 2023+ that openpilot steers with Lane Tracing Assist. Supervised testing only: hands on or near
the wheel and ready to take over at all times. A fault or odd behaviour is a reason to disengage, note the time and
report, not to keep going.

## Before you test: comma's fork policy and the risks

**What comma's policy says.** comma's [SAFETY.md](https://github.com/commaai/openpilot/blob/master/docs/SAFETY.md) ("Forks
of openpilot") sets the rules for forks, checked 2026-11-28:
- do not disable or weaken driver monitoring;
- do not disable or weaken the excessive-actuation checks;
- a fork that changes anything in `opendbc/safety/` cannot use the openpilot name, and must keep the full safety test
  suite with every test passing, including new tests for its own changes.

Breaking these "will get you and your users banned from comma.ai servers", meaning comma connect and uploads. The device
and the car keep working. comma also "strongly discourages" forks whose safety code does not meet the rules. comma has
published no description of how it detects or enforces this. The ban reports we found come from fork authors, not comma.

**How this test compares.**
- Patch 1 changes the panda safety code (`toyota.h`). That is why the panda must be rebuilt.
- The full safety test suite is kept and passes, with new lateral-accel and lateral-jerk tests, 100 % line and branch
  coverage, every mutant killed, and clean MISRA ([PR evidence](pr_evidence.md)).
- Driver monitoring and openpilot's excessive-actuation checks are not touched.
- The test runs on sunnypilot, which does not use the openpilot name and already carries its own safety changes.
- Patch 0 and the optional patches 2 and 3 change only the Python controller, not the safety code.

**The grey area.** Whether a change "weakens" safety is comma's judgement, not a test result. Patch 1 does make the
panda's limits looser than today's Toyota table:
- about 10 °/frame at 5 m/s, against 0.36;
- 1.7-2.8× larger wind-up steps at 20-35 m/s.

These are comma's own vehicle-model limits, the ones Tesla and BYD use, and comma's 0.9.9 notes said the RAV4 2023+ would
move to them ([comma precedents](comma_precedents_and_history.md)). Until comma merges them for Toyota, a reviewer could still call this loosening. Our reading is that a
ban is unlikely under the written rules, but not ruled out.

**Ways to lower the account risk.**
- **Turn off uploads.** Disable uploading in the device settings (or keep the device off Wi-Fi) while the patched build
  is installed. Send the logs from the device over SSH or USB instead (see "What to send back").
- **Wait for comma.** We open the opendbc pull request as a draft and ask comma first. If comma agrees with the change,
  the grey area goes away.

**The bigger risk is on the road.** Patch 1 lets openpilot turn the wheel at up to 50 °/s at low speed. How the EPS
reacts to that has not been seen on a car yet: there has been no road drive and no injection test.
- Recorded LTA faults all followed wheel rates of 100 °/s or more ([what limits LTA](what_limits_it.md)).
- The panda still enforces the lateral-accel and lateral-jerk limits.
- The driver must stay ready to take over: brake, cancel or steering override.

Test only if you accept both risks. Revert as described under Install.

## What changes

Phase 1 is patches 0 + 1 (`patches/lta/sunnypilot-master/30` + `31` on sunnypilot master; already included in the prepared test
branch). It replaces the
angle-rate table with comma's vehicle-model limits ([patches](patches.md)):
- **Below about 15 m/s (35 mph)** openpilot may turn the wheel up to 50 °/s instead of 12-15 °/s.
- **Above 20 m/s** almost nothing changes.

You should notice:
- quicker settling after you engage or let go of the wheel, especially in turns, roundabouts and curvy roads at
  city speed;
- no change in highway lane keeping.

Phase 2 is optional, after phase 1 looks good, in order:
- **2a, `patches/lta/sunnypilot-master/32` (follow the wheel while you override), against phase 1:** the wheel should not pull back when you
  let go.
- **2b, `patches/lta/sunnypilot-master/33` (gradual yield), on top of 32, against 2a:** LTA should give way gently when you rest a hand on the
  wheel instead of fighting, then going limp at the cut. 33 does not apply without 32.

## Install

**The panda firmware must be rebuilt.** Patch 1 changes the panda's safety code as well as the Python controller.
- **What goes wrong without a rebuild:** the device keeps the old safety in the panda, which blocks the faster commands.
  You would see "Controls mismatch" or "CAN error", or LTA dropping out at low speed.
- **Only `master` rebuilds.** sunnypilot's `dev`, `staging` and release branches (`release-tizi` …) are prebuilt: they
  have a `/data/openpilot/prebuilt` file and no build files. sunnypilot `master` has the build files and builds on the
  device (checked 2026-11-28; its opendbc is synced to the same upstream commit the patches were made on).

**Step 0 (always, after installing the branch and before applying anything): make sure it builds on the device.** Over
SSH:

```bash
if [ -e /data/openpilot/prebuilt ]; then echo "PREBUILT: stop, this branch cannot rebuild the panda"; else echo "OK: builds on device"; fi
```

If it prints PREBUILT, stop and install a building branch first (path A or B).

**Path A (preferred): the prepared test branch.** The maintainer gives you an installer URL for a branch of sunnypilot
`master` that already contains patches 30 + 31.
- Install it from the device's software settings, then the ARS510 `acc` profile with the ARS510 installer as usual.
- The baseline for comparison is sunnypilot `master` at the same commit without the two patches (the maintainer names it),
  with the same ARS510 `acc` install.
- Revert: install your previous branch again from the software settings.

**Path B: sunnypilot `master` plus the patches.** Install `master` (installer URL `installer.comma.ai/sunnypilot/master`),
then the ARS510 `acc` profile, then:

```bash
cd /data/openpilot/opendbc_repo
git apply --check /data/30_sunnypilot_master_lta_request_cut_follows_wheel.patch /data/31_sunnypilot_master_lta_vehicle_model_limits.patch && \
  git apply /data/30_sunnypilot_master_lta_request_cut_follows_wheel.patch /data/31_sunnypilot_master_lta_vehicle_model_limits.patch
sudo reboot
```

- Copy the two patches from `patches/lta/sunnypilot-master/` to `/data/` first (for example with `scp`).
- If `--check` fails, stop. sunnypilot `master` has moved; send the output of `git log -1` in
  `/data/openpilot/opendbc_repo`.
- The baseline is the same `master` before applying.
- Revert: `cd /data/openpilot/opendbc_repo && git checkout -- opendbc`, then run the ARS510 installer again (the checkout
  also removes its hook), then `sudo reboot`. The panda is reflashed with the stock safety on that boot.

**Both paths: after the first boot.**
1. **Let the build finish.** The first boot rebuilds openpilot and the panda firmware (10-20 min on the device). pandad
   then reflashes the panda because its firmware signature changed. Look for "Flashing panda" in the manager output
   (`tmux a`).
2. **Before driving:**
   - the car fingerprints as RAV4 2023 (angle control);
   - no "Controls mismatch" / "CAN error";
   - in an empty parking lot, engage and let openpilot steer at walking speed for a minute.

   If anything shows an error or LTA drops out, revert.
3. **After that first session, send the route.** We check `pandaStates.safetyTxBlocked` (must stay 0 while engaged) and
   the panda firmware version before any longer drive.

**Updates:** turn off automatic updates during the test; an update removes the patch (path B) or the branch (path A).

## Drives

1. **Baseline:** one normal drive of 30+ min on the unpatched build, on roads you know (some city turns, a roundabout or
   curvy road at 15-35 mph, some highway).
2. **Phase 1:** the same roads, 2 h or more in total, including:
   - engaging on a straight road (not mid-curve for the first drive);
   - turns and roundabouts at 15-35 mph with hands resting lightly;
   - a few deliberate overrides: steer a little, let go mid-curve;
   - highway lane keeping and gentle highway curves.
3. **If comfortable:** engage once in a gentle curve at 25-35 mph.
   - Expected: steering starts normally.
   - By design: in a tight curve at speed, LTA does not start steering until the wheel is back within the lateral-accel
     limit. Steer yourself until then, and note the time if it takes long.
4. **Optional, comma-style evidence:** the lateral maneuvers tool (`tools/lateral_maneuvers`) at 20 and 30 mph on an empty road,
   on both builds, if your fork exposes it.

## What to watch for, and what it means

| what you see or feel | what it means | what to do |
|---|---|---|
| dash LTA / steering fault, "steering temporarily unavailable", PCS or LTA warning light | the EPS dropped LTA. Today this already happens about 16 times per engaged hour, always when the wheel turns faster than ~100 °/s at low speed, usually because you turned it quickly yourself. New would be faults **without** a fast hand turn | take over, note the time and whether you were turning the wheel; report; revert if faults appear without a fast hand turn |
| openpilot "TAKE CONTROL" / steer-saturated alert more often than usual | the wheel is not reaching the plan | note time; report |
| wheel shakes or oscillates at low speed (parking lots, slow turns) | rate limit too high for this EPS at low speed | report with time; this is the main risk from comma's 2023 tuning notes |
| wheel snaps or yanks when you let go after steering | the handback step; phase 2a (`patches/lta/sunnypilot-master/32`) targets this | note it; compare with the baseline |
| turns at 15-35 mph feel more confident, less lag after engaging or letting go | expected improvement | note the places |
| highway feels the same | expected | |
| highway feels twitchier | not expected (replay shows the same command) | report with time |

## What to send back

- **Routes:** baseline and patched, with which build each is. Preferably rlogs copied from the device
  (the device's recordings folder, over SSH or USB) rather than uploads to comma connect while the patched build is installed
  (see "Before you test").
- **Events:** the times of anything odd (the bookmark / flag button on the device is ideal).
- **Feel:** a few sentences per drive. Low-speed turns, letting go, highway, and how often you felt the need to hold the
  wheel.

We run the repo's tools on the routes:
- `tools/lta_limit_census.py` and `tools/lta_extra_stats.py`: catch-up losses, torque-cut share, driver pressing in curves,
  handback steps;
- EPS fault and `steerFaultTemporary` counts;
- panda TX blocks (`pandaStates.safetyTxBlocked`).

These numbers are what an upstream PR needs ([upstreaming](upstreaming.md)).

## Pass criteria (phase 1)

- no new EPS / LTA faults and no panda TX blocks in normal driving;
- no low-speed oscillation;
- catch-up after engaging and after overrides measurably shorter than baseline (expected: the wheel's error to the plan
  1 s after the event roughly halves at 3-15 m/s, from the [EPS-model simulation](eps_model_and_simulation.md));
- highway unchanged.

## For the maintainer: building the test branch

- **Branches ready, not pushed:**
  - `toyota-lta-sunnypilot-master`: four commits (patches 30-33) on sunnypilot opendbc `master` `6ae14e59` (2026-11-27),
    which is what sunnypilot `master` pins. It is in the local sunnypilot opendbc repository.
  - `toyota-lta-vm-limits-sunnypilot`: the same on our ARS510 `acc` opendbc branch (patches 19-22). Use it only if the
    test branch should carry `acc` in opendbc instead of through the installer.
- **Your fork:** `ds-sebastian/sunnypilot` is from 2023.

```bash
# 1. publish the opendbc commits
git -C <sunnypilot opendbc repo> push https://github.com/ds-sebastian/opendbc toyota-lta-sunnypilot-master

# 2. a sunnypilot master branch whose opendbc_repo points at patch 31 (phase 1)
git clone --filter=blob:none https://github.com/sunnypilot/sunnypilot sp-lta && cd sp-lta
git checkout -b lta-vm-limits-test origin/master
git submodule update --init --filter=blob:none opendbc_repo
git -C opendbc_repo fetch https://github.com/ds-sebastian/opendbc toyota-lta-sunnypilot-master
git -C opendbc_repo checkout <sha of "Toyota: vehicle model lateral limits for LTA (sunnypilot master port)">
git add opendbc_repo && git commit -m "opendbc: Toyota LTA vehicle model limits (test)"
git remote add mine https://github.com/ds-sebastian/sunnypilot && git push mine lta-vm-limits-test
```

- **Tester install:** `installer.comma.ai/ds-sebastian/lta-vm-limits-test`, then the ARS510 installer.
- **Checked offline on 2026-11-28:** the ARS510 installer installs into a sunnypilot `master` tree carrying patches 30-31 and
  its `--check` is clean. The Toyota tests pass on that tree, and the controller + safety fuzz is clean (0 / 100). Not yet
  checked on a device: the on-device build and the panda reflash.
- **If sunnypilot `master` moves past `6ae14e59`:** rebase the four commits onto its new `opendbc_repo` commit and rerun the
  Toyota tests:
  `python -m unittest opendbc.car.toyota.tests.test_toyota` and `cd opendbc/safety/tests && python -m unittest test_toyota`.
