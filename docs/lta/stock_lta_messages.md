# What Toyota's own camera sends on `STEERING_LTA`

The stock front camera computes its own `STEERING_LTA` (0x191) all the time. openpilot blocks it at the harness, but it
is logged on bus 2. When the camera's LTA is active it sets `STEER_REQUEST`, so the logs show how Toyota drives the EPS.
- **Data:** 77 logs from four cars with the camera's lane centering active; 19,127 frames with the request set, at 50 Hz.
  (The dash analysis in 07 uses 74 of them, the ones that also have openpilot's lead data.)
- **Numbers:** [`lta_extra_stats.json`](../../data/summaries/lta_extra_stats.json), key `stock_camera_percentage_vs_driver_torque`.
- **Script:** [`tools/lta_stock_camera_census.py`](../../tools/lta_stock_camera_census.py).

| field | stock camera while requesting | openpilot | |
|---|---|---|---|
| `TORQUE_WIND_DOWN` (47\|8) | 100 on 19,078 frames, 0 on 49 | 100, or 0 while driver ≥ 150 or EPS ≥ 1500 | ● |
| `PERCENTAGE` (39\|8) | 0-100, falls with driver torque (below) | always 100 | ● |
| `SETME_X3` (29\|2) | 1 on every frame | 1 on LTA cars | ● |
| `ANGLE` (55\|8, 0.5) | mostly 0, often ±0.5-3 | 0 | ● (meaning unknown) |

## `PERCENTAGE` against driver torque

| \|driver torque\| | frames | median `PERCENTAGE` (IQR) |
|---|---|---|
| 0-40 | 10,662 | 100 (96-100) |
| 40-50 | 1,182 | 94 (78-100) |
| 50-60 | 1,163 | 76 (61-91) |
| 60-70 | 994 | 60 (43-79) |
| 70-80 | 892 | 41 (28-58) |
| 80-90 | 801 | 28 (9-45) |
| 90-100 | 772 | 11 (0-28) |
| ≥ 100 | 2,607 | 0 |

The same holds in the 4,267 frames where the camera, not openpilot, was in control: median 100 below 50, 58 at 50-100, 0 above 100.

![stock PERCENTAGE](../../img/lta_stock_percentage.png)

## Reading

- **What the camera does.** It fades its request from full to nothing between about 40 and 100 units of driver torque. It
  keeps `TORQUE_WIND_DOWN` at 100 and uses `PERCENTAGE` for the blending, so stock LTA yields early and gradually.
- **What openpilot does.** It keeps full authority up to 150, then cuts with `TORQUE_WIND_DOWN` 0, which ramps torque off at
  the EPS rate.
- **The field name.** opendbc's DBC calls `PERCENTAGE` a driver-override percentage. This fits.
- **Not observed: what the EPS does with `PERCENTAGE` below 100.** openpilot never sends it, and the camera's frames never reach
  the EPS under openpilot. "openpilot is stronger than stock between 40 and 150" is therefore inferred (◐), from the request
  side only. The panda does not check `PERCENTAGE`.
- **Before using `PERCENTAGE` in openpilot:** a supervised injection test ([road test plan](road_test_plan.md)) would show whether it scales EPS torque or the
  internal rate limits. In a #28847 comment, sshane noted that varying `SETME_X64` (now `TORQUE_WIND_DOWN`) lowered both on his Camry.
