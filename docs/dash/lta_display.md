# Dash: LTA icon, lane-line highlight and follow-up dots

The front camera's 0x412 `LKAS_HUD` draws part of the meter's driving display. openpilot replaces it with its own whenever
it controls steering. That is why openpilot drives show a white LTA icon and never the "follow-up" dots, even while
openpilot steers behind a car. Numbers: [`lta_follow_up_display.json`](../../data/summaries/lta_follow_up_display.json).

## The three fields

| field | reading | |
|---|---|---|
| `LKAS_STATUS` (7\|2) | 2 = LTA (lane centering) indicator **green**, 1 = white / grey. The camera sends 2 while its lane centering runs; openpilot always sends 1. | ● on the dash |
| `BARRIERS` (1\|2) | 1 = blue lane-line highlight on, 0 = off. The camera clears it while it follows the vehicle ahead; openpilot sends 1 while steering. | ● on the dash |
| byte 4 bit 6 (start bit 38, unnamed in upstream opendbc) | **LTA follow-up cruising display**: three dots on the distance bars under the lead car, shown when lane centering steers along the vehicle ahead (Toyota RAV4 quick reference guide: "Follow-up cruising display") | ● on the dash |

## Evidence

- **Camera side.** 74 logs from four cars had the camera's lane centering active. The camera set bit 38 in 21 episodes:
  - always with a lead (906 of 906 samples; 0 of 509 without one);
  - always with `LKAS_STATUS` 2 and `BARRIERS` 0;
  - never in lane-line mode (`BARRIERS` 1, 1,758 samples);
  - more often with weak lane lines: 205 of 304 lead samples where the weaker line's probability is below 0.2, against 224 of
    1,162 above 0.8.
- **Why openpilot never shows the dots.** The camera keeps setting the bit while openpilot steers, but openpilot blocks the
  camera's frame and sends its own, with `LKAS_STATUS` 1, `BARRIERS` 1 and bit 38 = 0.
- **Dash tests on the LKA car** (openpilot sending camera-style frames):
  - Parked, `LKAS_STATUS` 2: LTA icon green. `LKAS_STATUS` 1: white. No dots in either case, because the distance-bar
    display only appears with cruise set.
  - Driving behind a lead, bit 38 + `BARRIERS` 0 + `LKAS_STATUS` 2: lead car, distance bars **with** three dots, green icon.
  - Driving behind a lead, `BARRIERS` 0 + `LKAS_STATUS` 2, bit 38 clear (about 5.5 min, checked in the drive's log): green
    icon, **no** dots, lane-line highlight off.
  - So bit 38 draws the dots, and `BARRIERS` 0 removes the highlight.
  - Not tested: bit 38 with `LKAS_STATUS` 1 and `BARRIERS` 1.

| bit 38 set | bit 38 clear |
|---|---|
| ![Bit 38 set: lead car, distance bars with three dots, green LTA icon](../../img/dash_follow_up_dots.jpg) | ![Bit 38 clear: lead car, distance bars without dots, plain lane lines, green LTA icon](../../img/dash_follow_up_no_dots.jpg) |

## Proposed openpilot mapping

openpilot steers with one learned model that uses lane lines, road edges and the lead together, with no separate lane or
follow-the-lead mode. So each dash element should show something openpilot actually knows:

| dash element | stock camera | openpilot (proposed) |
|---|---|---|
| LTA icon (`LKAS_STATUS`) | green while lane centering runs | green (2) while openpilot steers, white (1) otherwise |
| lane lines (`LEFT_LINE` / `RIGHT_LINE`) | lines the camera sees | lines the driving model sees (lane-line probability, 0.55 on / 0.40 off hysteresis) |
| lane-line highlight (`BARRIERS`) | on while steering by the lines | on while steering, off while the dots show |
| three dots (`LTA_FOLLOW_UP`) | steering along the vehicle ahead | steering with a lead while the model sees at most one lane line (held 1 s) |

Patches:
- [`patches/dash/10_opendbc_lta_dash_icons.patch`](../../patches/dash/10_opendbc_lta_dash_icons.patch): the DBC names start bit 38
  `LTA_FOLLOW_UP` and comments `LKAS_STATUS` / `BARRIERS`. `create_ui_command` sends the icon, highlight and dots as in the
  table, and `carcontroller.py` computes `follow_up` from `latActive`, `hud_control.leadVisible` and the lane-visibility flags.
  Packer frames: steering with both lines `95 04 0c 00 00 2c 38 02`; follow-up `a4 04 0c 00 40 2c 38 02`. These match the
  camera's own frames.
- [`patches/dash/10b_opendbc_lta_dash_icons_on_top_of_00_02.patch`](../../patches/dash/10b_opendbc_lta_dash_icons_on_top_of_00_02.patch):
  the same change rebased onto the LTA patches 00-02, which touch the same constructor. Toyota tests pass on the
  stacked tree.
- [`patches/dash/11_starpilot_toyota_lane_visibility.patch`](../../patches/dash/11_starpilot_toyota_lane_visibility.patch): upstream
  openpilot hard-codes `hudControl.leftLaneVisible` / `rightLaneVisible` to True in `controlsd.py`.
  - With the opendbc patch alone the icon turns green, but the dots never show. On a 20 min drive both flags were True
    throughout, while the model rated a line below 0.5 on 44 % of samples.
  - The patch fills the flags from `modelV2.laneLineProbs` on Toyota, reusing StarPilot's lane-line hysteresis.
  - Upstream openpilot would need the same few lines.
- **Replayed on that drive,** the rule shows steering with both lines 51 % of the time, a line missing 18 %, the dots 16 %, and
  not steering 14 %.
- **On the road.** The full mapping has run on the LKA car since 2026-11-23, and the driver was happy with it after driving.
  The StarPilot commit is on `ds-sebastian/starpilot` branch `starpilot-toyota-dash-icons`.

## Upstreaming

- **opendbc:** a DBC naming PR (`LTA_FOLLOW_UP`, field comments) is low-risk and needs a route showing the bit.
- **Behaviour:** the icon and dots change in `create_ui_command` together with openpilot's lane-visibility flags. Every
  element is tied to openpilot's own state, not copied from the camera, so the display never claims a mode openpilot does
  not have.
