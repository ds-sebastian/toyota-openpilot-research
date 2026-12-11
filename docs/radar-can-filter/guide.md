# Radar CAN filter: openpilot longitudinal with the radar left on

A step-by-step guide to building, flashing, wiring and checking a radar CAN filter (an ocelot Pro running RetroPilot's
`smart_dsu` firmware) on a radar-ACC Toyota. It replaces a forum guide written years ago. Its claims are rechecked against the
current firmware and fork source, and against logs from two cars. Check results:
[`can_filter_check.json`](../../data/summaries/can_filter_check.json); check tool: [`tools/check_can_filter.py`](../../tools/check_can_filter.py).

Confidence marks: ● confirmed (logs or source), ◐ likely, ○ untested. Where a step was only read from a project's docs and
not repeated here, it says so.

## Why a filter

On the radar-ACC Toyotas (RAV4 / RAV4 Hybrid 2022-25, C-HR TSS2 2021-22, non-US Yaris) the front radar is also the car's
cruise-control computer. It sends the ACC command (`0x343`) and the Pre-Collision System (PCS / AEB) messages, and the comma
harness at the camera cannot block them. There are two ways to give openpilot control of speed:

| | openpilot's radar disable (stock openpilot) | radar CAN filter (this guide) |
|---|---|---|
| how | at start-up openpilot tells the radar over UDS to stop transmitting on the car bus | a small board between the radar and the car drops only the radar's `0x343` while openpilot sends its own; everything else passes |
| stock PCS / AEB | **off** (PCS OFF lamp, the radar's brake request is gone) | **kept** |
| radar leads for openpilot | none from the car bus; a parser of the radar's private bus can still add them | the radar's ACC target (e.g. the [`acc` profile](https://github.com/ds-sebastian/ars510-radar)) |
| follow-distance wheel button | lost | reported by the board (StarPilot / FrogPilot use it) |
| hardware | none | board + two connectors |

More on the messages involved: ars510-radar [docs/13](https://github.com/ds-sebastian/ars510-radar/blob/main/docs/13_car_bus_messages.md#openpilot-longitudinal-filter-or-disable).

## Which software uses it

The board announces itself with a status message (`0x2FF`, about 50 times a second). Software that knows the board looks
for it when the car starts and then skips the radar disable:

| software (source checked) | uses the board | what to set |
|---|---|---|
| openpilot (upstream, opendbc of 2026-09-23) | **no** ●: with the longitudinal toggle on, it always disables the radar, board or not, and that command passes through the board. The board then only costs you stock AEB | – |
| sunnypilot (opendbc master, 2026-12) | yes ● | turn on the openpilot longitudinal (alpha) toggle; the board alone does not enable it |
| StarPilot (2026-09 and 7.0) | yes ● | same; StarPilot 7.0 also turns on the ARS510 `acc` radar profile on RAV4 2022 / 2023 |
| FrogPilot | yes ◐ (board detection read in source; the disable skip was not rechecked) | same |

Two consequences:
- **The board must be powered and talking when the car starts.** If the fork does not see `0x2FF` at start-up, it falls
  back to the radar disable (the longitudinal toggle is on), and you lose AEB for that drive. The check below shows which happened.
- **The follow-distance button** reaches StarPilot and FrogPilot through the board (they step the driving personality).
  sunnypilot does not read it on radar-ACC cars yet (fix proposed in sunnypilot/opendbc PR 533, open).

## Parts

- **RetroPilot ocelot Pro** (devkit, from the RetroPilot shop). A white or grey comma panda running the older `smart_dsu`
  panda branch is the original build (eFiniLan's `radar_acc_filter`). It is not covered here.
- **Connectors:** Toyota `90980-12520` (plugs into the radar) and `90980-12519` (takes the car's radar plug), with their
  terminals. Search by part number; listings change.
- Wire: two twisted pairs for CAN, plus power, ground and two pass-through wires. Also heat shrink, a soldering iron and a multimeter.
- A Linux PC with Docker and `dfu-util`, and a USB-C data cable.
- Optional: a small enclosure. The board sits behind the grille in the airflow.

## 1. Patch and flash the firmware

```bash
git clone https://github.com/RetroPilot/ocelot.git
cd ocelot
git apply /path/to/toyota-openpilot-research/patches/can_filter/smart_dsu_heartbeat_marker_ocelot_94efc67.patch
```

The patch ([`smart_dsu_heartbeat_marker_ocelot_94efc67.patch`](../../patches/can_filter/smart_dsu_heartbeat_marker_ocelot_94efc67.patch),
made on ocelot `94efc67`, 2025-11-13) does two things:
- **The 2022 RAV4 edit becomes a switch.** `PASS_RADAR_ACC_BITS 1` (the default) relays the radar's ACC frame with its own
  `ACC_TYPE` and `PERMIT_BRAKING` bits, instead of commenting out lines by hand. `0` keeps the original behaviour.
- **The board reports what it runs.** Byte 1 of its `0x2FF` heartbeat now carries a marker, which the check tool in step 5 reads from
  any drive log: bit 2 is the switch, bits 3-7 the marker version (1). openpilot and its forks do not read byte 1 (opendbc defines
  only the button and `STATE` in that message), and bits 0-1 keep their old meaning.

Both settings of the switch build with the project's `-Werror` flags (Ubuntu 20.04 toolchain, 2026-12-06). The patched board
(switch on) has been driven once on case A's car ●: the check tool read marker version 2 with the switch on, and
`PERMIT_BRAKING` passed through untouched.

**Why the switch matters (●):**
- The original firmware forces `ACC_TYPE` and `PERMIT_BRAKING` to 1 on every radar ACC frame it passes. That is meant for older
  DSU cars.
- This radar sets `PERMIT_BRAKING` itself: 1 when it wants the friction brakes, 0 for regeneration and drag only.
- The rewrite only matters while openpilot is not sending: stock cruise with the board fitted, the first half second after
  start-up, or openpilot off. Then it gives the car friction-brake permission the radar did not give.
- Passing the bits, the board relays the radar's frames untouched (case A below). A forcing board shows up as case B.

**Optional second patch: log the radar's own ACC frame while openpilot drives.** Once openpilot takes over, the board
drops the radar's `0x343`, so its ACC command, lead bit and fault bits (`ACC_MALFUNCTION`, `RADAR_DIRTY`) never reach a log.
[`smart_dsu_radar_acc_mirror_ocelot_94efc67.patch`](../../patches/can_filter/smart_dsu_radar_acc_mirror_ocelot_94efc67.patch)
copies every valid radar `0x343` to the car side as `0x543`, unmodified, whether or not openpilot has taken over.
Apply it after the first patch:

```bash
git apply /path/to/toyota-openpilot-research/patches/can_filter/smart_dsu_radar_acc_mirror_ocelot_94efc67.patch
```

- What the copy is for: stock ACC's command next to openpilot's on every drive, and radar faults that are otherwise
  invisible under openpilot longitudinal. No car ECU is known to use this id, and openpilot and the forks checked
  (sunnypilot, StarPilot) do not read it.
- The marker version becomes 2, so the heartbeat says which build runs. `MIRROR_RADAR_ACC 0` builds it without the copy
  (marker version 1).
- Why `0x543`: no radar-ACC Toyota sent it on any bus in 580 logs (two owners' cars over many drives, other owners' cars,
  comma's test and fleet logs), and no Toyota DBC defines it. The idea is borrowed from [Smartype/canfilter](https://github.com/Smartype/canfilter), which mirrors the same
  frame as `0x2AA`. That id is avoided on purpose: sunnypilot and StarPilot treat a `0x2AA` sender on these cars as that
  other filter and then stop reading the follow-distance button from `0x2FF`.
- It adds about 33 frames a second to the car bus. The board sends its car-side frames one at a time, in order, so each copy
  is queued right after the radar frame it copies and can hold the next relayed frame back by about one frame time. After
  the first drive with it, check that `board_seen` still reads about 51 Hz and the radar's `0x344` about 20 Hz (case A:
  50.9 Hz and 1,737 frames in 87 s).

Built with both settings (`-Werror`, 2026-12-07). Flashed over CAN on case A's car (2026-12-07, below) and driven once ●
(2026-12-09, 10 min, every step 5 check PASS):
- The mirror ran at 33.3 Hz with every checksum valid. The radar frames relayed before openpilot took over (306) each had a
  matching copy, and the copy kept coming while openpilot sent `0x343`, with no radar `0x343` reaching the car.
- During that time it carried the radar's own commands: `ACCEL_CMD` from −0.60 to +0.98 m/s², the lead flag in 1,814 frames,
  `PERMIT_BRAKING` set by the radar in 2,791 frames, and no fault bits.
- The heartbeat stayed at 50.6 Hz and the radar's `0x344` at 20 Hz.

**Without the patch:** in `firmware/smart_dsu/main.c`, `CAN3_RX0_IRQ_Handler`, case `DSU_ACC_CONTROL`, comment out the three
lines that rewrite the radar's ACC frame. Leave the `dat[7] = toyota_checksum(...)` line below them; it then recomputes the same
checksum. This is the edit the ocelot README describes, but the board then cannot report it.

```c
          if(dat[7] == toyota_checksum(address, dat, 8)) {
            // add permit_braking and recompute the checksum
            // dat[2] &= 0x3F; // mask off the top 2 bits
            // dat[2] |= (1 << 6U); // SET_ME_X01
            // dat[3] |= (1 << 6U); // permit_braking
```

**Build and flash.** The repository's recommended route is Docker. Its build image is Ubuntu 20.04, so the host's Ubuntu
version does not matter. (The old advice was "use Ubuntu 20.04 or the flash corrupts". It came from building on newer
toolchains; Docker sidesteps it.)

```bash
sudo apt install docker.io dfu-util      # or your distribution's packages
./build_container.sh                     # once: builds the ocelot-builder image
```

Put the board in DFU mode: plug it into the PC by USB-C, hold **BOOT**, press and release **RESET**, then release BOOT.
`lsusb` should list `0483:df11`. Then:

```bash
./flash_docker.sh smart_dsu              # builds smart_dsu in Docker, then runs ./recover.sh smart_dsu (dfu-util) on the host
```

If `dfu-util` reports a permission error, run `sudo ./recover.sh smart_dsu` (the build is already done). These commands are from
the ocelot README and scripts as of 2026-12. They were not re-run for this guide.

Notes on the old instructions:
- `firmware/smart_dsu/` no longer has a `recover.sh`. It is at the repository root and takes the project name.
- Without Docker, `./get_sdk.sh` installs the toolchain, but it asks for `python-pip` (use `python3-pip`) and does not install
  `dfu-util`.

### Later updates over CAN, without removing the board

Once the board is in the car, it can be reflashed over the car bus from the comma with
[`tools/can_filter_flash.py`](../../tools/can_filter_flash.py) ●. It worked on case A's car (ocelot Pro flashed in 2022 with the
forum guide, comma 3X on StarPilot) on 2026-12-07: the dry run passed, then the board took the image and came back with marker
`0x14` (step 1 + mirror patch) in under a minute, no USB. The protocol is also tested against a simulated board
(`tools/test_can_filter_flash.py`, in CI). How it works:
- smart_dsu reboots into its loader on CAN id `0xF0` with a fixed key.
- The ocelot bootloader then takes the new image over CAN (ids `0x1` / `0x2`) with the same commands as USB flashing. It erases
  only the app sector (sector 1); the bootloader itself (sector 0) is never erased, so it **cannot be updated over CAN**.
- smart_dsu builds have put this CAN loader in the bootloader since the first ocelot release (2022, read from the build
  configuration), so a board flashed over USB from that repository has it.

What it needs:
- **A bootloader that accepts the image's signature.** `scons` signs the image with the repository's debug key. Bootloaders built
  without `RELEASE`, which includes every board flashed with ocelot's `recover.sh` / `flash_docker.sh`, accept it. A board
  flashed with a release-signed build would refuse it (the flash then fails at the entry step, with nothing erased).
- **An image from the same ocelot era as the board's bootloader.** The bootloader and the app share the linker script, the
  signing and the CAN loader. ocelot reorganised its build after commit `34896bb` (2025-02): if the board was flashed before
  2025-04 (the forum guide's `firmware/smart_dsu/recover.sh`), build from `34896bb` with `cd firmware && GATEWAY=1 SDSU=1
  scons -u` (image `firmware/obj/panda.bin.signed`). Both patches apply there unchanged. Everything the bootloader and app share
  is identical from the first ocelot release up to `34896bb`, so one build serves all boards of that era. Boards flashed later
  use the current repository and `firmware/obj/smart_dsu.bin.signed`.
- **A debug build of the comma's panda firmware.** Only that build can send ids other than openpilot's own. A release build
  refuses, and the script stops before sending anything (`--dry-run` tells you which you have). Development builds of the forks
  (for example StarPilot's dev mode) are debug builds: `/data/openpilot/panda/board/obj/gitversion.h` ends in `DEBUG`.
- **openpilot stopped** (`sudo systemctl stop comma`). Reboot the device afterwards.
- **The car parked, ignition on.** The script listens first and refuses unless the board's heartbeat is present and the car's
  speed (`0xB4`) is 0. Only then does it switch the panda to all-output, which also disconnects the camera from the car bus until
  the script switches back. Finally it asks you to type `FLASH`.
- While the board is in its loader, the radar is cut off from the car: expect PCS and cruise warnings until the car is restarted.

Copy the script and the signed image to the device, for example to `/data/tmp/`, check the image's `sha256sum` against the one
you built, then over SSH:

```bash
sudo systemctl stop comma                                   # wait about 10 s for openpilot to release the panda
cd /data/openpilot                                          # so `panda` imports
PY=/usr/local/venv/bin/python                               # plain `python` may not exist in an SSH shell
PYTHONPATH=/data/openpilot $PY /data/tmp/can_filter_flash.py /data/tmp/smart_dsu.bin.signed --dry-run   # checks only, sends nothing
PYTHONPATH=/data/openpilot setsid nohup $PY /data/tmp/can_filter_flash.py --yes /data/tmp/smart_dsu.bin.signed > /data/tmp/flash.log 2>&1
cat /data/tmp/flash.log
sudo reboot
```

`setsid nohup` keeps the flash running if the SSH connection drops midway. Without it a dropped connection would kill the script
between erase and write (recoverable with `--resume`, but avoidable). `--yes` skips the typed confirmation, which a detached
run cannot answer. Run the dry run first and only then the real flash. On case A's car the real flash printed:

```
bus 0: 3994 frames in 2.0 s, board heartbeats 137, marker 0x0, speed frames 112, max speed 0.0 km/h
About to flash. The radar is cut off from the car until the board restarts; PCS / cruise warnings are expected.
flasher answered
erased sectors [1]
wrote 14824 bytes
done: heartbeat back, marker 0x14. Restart the car to clear warnings, reboot the comma, then run tools/check_can_filter.py on the next drive
```

The first listen reads more heartbeats than 50 Hz gives (about 70 Hz here) because the panda hands over frames it buffered while
openpilot was stopping. The marker after the flash says what runs: `0xc` for step 1's patch alone, `0x14` with the mirror, `0x0`
for a build without the marker. Then restart the car and drive once with openpilot engaged, and check the log (step 5).

If something goes wrong:

| what the script says | the board | what to do |
|---|---|---|
| `REFUSED: …` | untouched | fix what it names |
| `FAILED: … Nothing was erased.` | old firmware intact; it may sit in its loader | switch the car off and on: it boots its old firmware |
| `FAILED: … erased or incomplete` / no heartbeat after the reset | waits in its loader, no heartbeat, radar cut off | rerun with `--resume` (skips the entry step), or flash over USB |

## 2. Wire it

Use eFiniLan's diagram for the connector cavities:
[radar_acc_filter.png](https://github.com/eFiniLan/radar_acc_filter/blob/master/assets/radar_acc_filter.png).
It shows a panda; the ocelot Pro equivalents are:

| signal | `90980-12519` (car side) | ocelot Pro | `90980-12520` (radar side) |
|---|---|---|---|
| car CAN H / L | CAN H / L | **CAN1 H / L** | – |
| radar CAN H / L | – | **CAN3 H / L** | CAN H / L |
| switched +12 V (`IGB`) | `IGB` | **12V** (this pin is the board's 12 V *input*) | `IGB` |
| ground (`SGND`) | `SGND` | **GND** | `SGND` |
| the two "direct" wires | straight through | – | straight through |

- **CAN1 faces the car, CAN3 faces the radar ●.** The board blocks the radar's `0x343` once openpilot's `0x343` arrives on
  CAN1. Swap them and nothing is blocked: the check reports `radar_0x343_blocked FAIL`.
- **Terminate CAN3 ●:** bridge the `JL2` pads on the back of the board with solder (built-in resistor). The panda build used a
  120 Ω resistor across CAN3 H / L instead.
- **Power:** use the `12V` input pin. `IGN_OUT` is a switched 12 V *output*. The panda diagram's `IGNITION` wire has no
  ocelot equivalent; leave it out.
- **Never plug the comma's OBD-C cable into the ocelot's USB-C port.** The ocelot README warns it can burn the 5 V rail. USB-C is
  only for flashing and debugging.
- Twist each CAN pair. Before going to the car, check every pass-through wire end to end, and that CAN H / L do not short to
  12 V or ground.

## 3. Install

With the car off:
1. Lift or remove the plastic air-guide cover at the front, under the hood. Pry up the centre of each clip with a small
   screwdriver, then pull the clip. There may be two bolts to the frame.
2. The radar sits behind the Toyota emblem. Its connector latch is stiff: press the tab firmly and pull the plug straight off.
3. Plug the adapter in between: `90980-12520` into the radar, the car's plug into `90980-12519`.
4. Secure the board and wires away from hot or moving parts. Protect the board from water (enclosure or heat shrink).

## 4. Software

Install a fork from the table above and turn on its openpilot longitudinal toggle (the name varies: "openpilot
longitudinal", "alpha longitudinal"). Restart the car so the fork sees the board at start-up. With openpilot longitudinal
active, the fork's experimental mode becomes available.

## 5. Check it worked

You do not need to open anything. The comma records the car bus, and the board's behaviour shows in the logs.

1. Drive (or just start the car and let openpilot start; the handover happens at start-up).
2. Get the `rlog` of segment 0 of that drive, from comma connect or over SSH. A qlog is not enough.
3. Run (needs an openpilot checkout for its `LogReader`):

```bash
OPENPILOT=/path/to/openpilot python tools/check_can_filter.py rlog.zst
```

| check | PASS means | if not |
|---|---|---|
| `board_seen` | `0x2FF` present, about 50 Hz, valid checksums: the fork can detect the board | board unpowered, not flashed, or CAN1 not on the car side |
| `radar_left_on` | openpilot sent no "stop transmitting" command to the radar; the radar's PCS messages keep coming. Other UDS frames are openpilot's normal start-up firmware query | the fork did not see the board at start-up and disabled the radar |
| `radar_0x343_blocked` | while openpilot sends `0x343`, none of the radar's reach the car | CAN1 / CAN3 swapped, or not smart_dsu firmware |
| `permit_braking_edit` | the board passed the radar's `PERMIT_BRAKING` 0: the edit is in | WARN: likely unedited firmware (see step 1) |
| `firmware_marker` | PASS with `marker_version` and `pass_radar_acc_bits`: a board flashed with the patch, and its setting | INFO: a build without the marker (every board flashed before it, cases A and B) |
| `radar_acc_mirror` | `0x543` present with valid checksums, matching the frames relayed before the takeover and still coming while openpilot sends; summarises the radar's `ACCEL_CMD`, lead and fault bits from it | SKIP: no mirror patch. FAIL: a version-2 board with no copy, or a copy that stops or does not match |

When valid heartbeats consistently report a mirror build with pass-through enabled, `radar_acc_mirror` also compares
all seven payload bytes of the relayed frames with their copies. The checksums use different CAN IDs. The
`relayed_payload` counts distinguish exact matches, paired frames with different `ACC_TYPE` or `PERMIT_BRAKING` bits,
and unpaired frames. A bit mismatch fails the check. Unpaired frames use the existing match-rate allowance.
The field is omitted when the marker is inconclusive or the segment has no relayed `0x343` to compare.

Four logs, checked with the tool ([`can_filter_check.json`](../../data/summaries/can_filter_check.json)):

| case | board | blocked | radar left on | edit |
|---|---|---|---|---|
| A: ocelot Pro, edited, StarPilot openpilot long (2026-12-06) | ● 4,435 frames, 50.9 Hz | ● radar's last `0x343` 0.027 s before openpilot's first, 0 after | ● 0 disable commands, 1,737 radar `0x344` frames | ● `PERMIT_BRAKING` 0 on 379 / 379 relayed |
| B: pre-built board, sunnypilot openpilot long | ● | ● 0 radar frames after takeover | ● | WARN: `PERMIT_BRAKING` 1 on 329 / 329 |
| B: same board, stock cruise | ● | (openpilot not sending) | ● | WARN: 1 on 2,031 / 2,031 |
| no board, stock cruise | FAIL | – | ● | – |

**The board's status byte reads 5 most of the time. That is normal ●.** `STATE` is 0 while the board passes the radar's
`0x343`. About 0.5 s after it last passed one (openpilot took over), it reads 5, which opendbc names `FAULT_TIMEOUT`. It reads
3 for a moment at power-up. A fork that treated 5 as a fault would flag every openpilot-longitudinal drive.

## How the board works

From `firmware/smart_dsu/main.c` (●, matches the logs above):
- **Frames both ways are relayed unchanged** except two. The radar's `0x343` is dropped from the moment a `0x343` arrives from
  the car side (openpilot). After 0.1 s without one, the radar's is passed again, so stock cruise comes back. The radar's
  `0x344` is changed only if something sends the board's AEB override frame (`0xF11`). openpilot does not.
- **`0x2FF` heartbeat**, sent on every other timer tick (about 50 Hz in the logs), 4 bytes:
  - byte 0 bit 7: the follow-distance button, copied from the radar's own `0x343` `DISTANCE` bit on the radar side, so it
    still works while that frame is blocked;
  - byte 1: bits 0-1 the board's optional override modes (`0xF10` ACC, `0xF11` AEB), always 0 with openpilot; bits 2-7 the
    marker from step 1's patch (0 on unpatched builds);
  - byte 2: `STATE` (high nibble) and a counter;
  - byte 3: Toyota checksum.
- **With the mirror patch, `0x543`**: the radar's `0x343` bytes 0-6 as received, byte 7 the Toyota checksum for the
  new id, about 33 Hz, queued right after the relayed (or dropped) original.
- A UDS request passes the board like any other frame. The radar answered openpilot's firmware query through it in case A. So
  a radar disable sent by stock openpilot reaches the radar too.

## Scope

- Logs: one RAV4 Hybrid 2022 (radar firmware `8821F0R03100`, ocelot Pro, edited) and one RAV4 Hybrid 2025 (pre-built
  smartDSU-type board, unedited, and later without it). Other radar-ACC Toyotas use the same message layout in opendbc but
  are not observed here ○.
- Wiring and connector cavities: from eFiniLan's diagram and the ocelot Pro hardware README; not re-measured here.
- Flashing: USB flashing from the ocelot repository, not re-run here. Flashing over CAN was run once, on case A's car
  (2026-12-07, marker `0x14`); the patched firmware (switch on, mirror on) has been driven once there (2026-12-09).
- Credits: the original forum guide, wocsor's `smart_dsu`, RetroPilot's ocelot, and eFiniLan's `radar_acc_filter`.
