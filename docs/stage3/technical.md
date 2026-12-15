# Stage 3 technical documentation - RDK X5 Vision Arm

Stage 3 turns the arm into an autonomous sorter: the IMX219 camera and YOLO11m on the
RDK X5 BPU find objects, a calibration maps them onto the table, a tracker gives each
object an ID and waits until it is steady, the arm picks it, a VL53L0X time-of-flight
sensor on the gripper confirms the grab, the object goes into the bin for its class,
and the camera checks that it has left its spot.

This document covers the interfaces, calibration, safety, known issues and recovery.
Stage 2 documents (proposal, architecture, engineering plan) are in `docs/stage2/`.

## 1. How a sort works

```mermaid
flowchart TD
  W["Watch: arm at home, tracker clears,<br/>settle_s of camera frames"] --> C{"Steady object?<br/>(same ID, stable_frames in a row,<br/>moved < stable_mm)"}
  C -- no --> W
  C -- yes --> P["Plan the whole pick into the bin for its class<br/>(IK + safety check of every pose, before moving)"]
  P -- refused --> S["Skip that spot for skip_s"] --> W
  P -- ok --> D["Open, above, down, close, lift"]
  D --> T{"Gripper ToF:<br/>something between the fingers?"}
  T -- no --> R["Open, home, count a try<br/>(retry, then skip after max_attempts)"] --> W
  T -- yes / can't tell --> B["Carry to the bin, open, home"]
  B --> K{"Camera: gone from its spot?<br/>(half of confirm_s frames)"}
  K -- yes --> OK["Success, logged"] --> W
  K -- no --> R
```

The plan is the same one the IrisArm app's **Pick** button uses (`armlib/pickplan.py`),
so the sorter and the app move the arm the same way.

## 2. Interfaces

### ROS 2 topics and services

| Name | Type | From -> to | Meaning |
| --- | --- | --- | --- |
| `/hobot_dnn_detection` | ai_msgs/PerceptionTargets | YOLO11 (TROS) -> table_mapper | boxes in pixels, class, score |
| `/arm/table_targets_json` | std_msgs/String (JSON) | table_mapper -> sorter, app_bridge | `[{"class","score","x_mm","y_mm","u","v"}]` on the table |
| `/arm/joint_command` | sensor_msgs/JointState | sorter, app_bridge, reach -> arm_driver | target joint angles m1..m5 (radians) |
| `/arm/joint_states` | sensor_msgs/JointState | arm_driver -> everyone | commanded angles, 20 Hz |
| `/arm/status` | std_msgs/String | arm_driver -> sorter, app_bridge | moving / reached / refused: ... / released |
| `/arm/tof` | sensor_msgs/Range | tof -> sorter, app_bridge | gripper distance in metres, `inf` = nothing in range |
| `/arm/sorter_status` | std_msgs/String (JSON) | sorter -> anyone | current step, target, tracks with IDs, tries, success, last result |
| `/arm/home`, `/arm/release` | std_srvs/Trigger | app_bridge -> arm_driver | take control and go home / release every servo (STOP) |

### HTTP (IrisArm app, port 5001)

`GET /api/state` (joints, status, objects, ToF), `POST /api/joints`, `/api/gripper`,
`/api/home`, `/api/stop`, `/api/pose`, `/api/pick`, `/api/steps`, `/api/teach`.
The full list is at the top of `ros2_ws/src/rdk_arm/rdk_arm/app_bridge_node.py`.
The camera view in the app is the TROS web page on port 8000.

### Files

| File | What it holds | Written by |
| --- | --- | --- |
| `config/arm.json` | channels, servo calibration, limits, poses, safety rules | `stage2/00_calibrate_joints.py` (backups `arm.json.<time>.bak`) |
| `config/table_calib.json` | pixel -> table homography | `stage2/05_calibrate_camera.py` |
| `config/pick_object.json` | grip width and heights, reach ring, bin radius | by hand |
| `config/sorter.json` | class -> bin, bin positions, tracker and retry settings | by hand |
| `config/tof.json` | ToF bus, sensor offset, grab-check margin | by hand |
| `evidence/stage3/*_sort_log.jsonl` | one line per try + a summary line | sorter |
| `evidence/stage3/*_benchmark.txt` | raw tool output + the benchmark table | `stage3/01_benchmark.py` |

## 3. Running Stage 3

```bash
cd ~/rdk-x5-vision-arm
bash stage2/09_ros2_build.sh                 # once after an update (new sorter node)
bash stage3/10_sort.sh                       # sort until Ctrl+C
bash stage3/10_sort.sh max_picks:=20         # the 20-try test, summary at the end
python3 stage3/01_benchmark.py               # benchmark (once with the camera off, once on)
```

`stage3/10_sort.sh` starts everything: servo driver, reach, gripper ToF, the app bridge
(so the IrisArm app shows the arm and its STOP works), camera + YOLO11 + table_mapper,
and the sorter. Web view: `http://<board IP>:8000/TogetheROS/` (port 8000 on its own is TROS's
start page; its **Web Display** link opens the same view).

Which objects go where is set in `config/sorter.json`. With the pretrained YOLO11m
(COCO), objects must be COCO classes (bottle, cup, cell phone, scissors, remote, mouse,
apple, orange, sports ball, ...). Classes that are not listed go to `default_bin`;
`ignore_classes` (person, tv, keyboard, ...) are never picked.

### Start at power-on (rdk-arm service)

`bash stage3/autostart.sh install` once. From then on every power-on starts the servo driver
(limp until **Home** in the app), the app bridge on port 5001 and the camera with YOLO11 on
port 8000 (plus table_mapper once `config/table_calib.json` exists). Open IrisArm: it remembers
the address and connects by itself. `bash stage3/autostart.sh stop | start | restart | status | logs`.
Scripts that drive the servos, camera or ToF directly refuse to start while the service runs and
tell you to stop it first. `stage3/10_sort.sh` then starts only the sorter. After a new camera
calibration: `bash stage3/autostart.sh restart`.

## 4. Calibration

| What | How | When to redo |
| --- | --- | --- |
| Joints | `stage2/00_calibrate_joints.py`: wiggle (direction), pose A, pose B (travel). Type **y** to accept a pose; Enter alone does nothing (RDK Studio's terminal sends keys with Enter). | after refitting a horn or a gear |
| Camera to table | ArUco IDs 0-3 (40 mm) taped at (180, +-100) and (260, +-100) mm from the base centre; `stage2/05_calibrate_camera.py`; fit error must be under 3 mm | whenever the camera or its stand moves |
| Gripper ToF | `config/tof.json`: `sensor_behind_tcp_mm` = sensor window to the grip point along the fingers | after moving the sensor |

Status on Dec 15: M5 (base) calibrated: forward at servo 140 deg, so it turns 40 deg left
and 140 deg right. M4-M1 use the horn-fitting values (servos centred with the arm in the
horn pose). Camera-to-table calibration done with the camera on the front stand
(`config/table_calib.json` on the board; redo it whenever the stand moves).

## 5. Safety

- **Every pose is checked before it is sent**: joint limits, forearm never above level,
  finger tips at least 3 mm above the table, grip point at least 150 mm from the base,
  camera-stand clearance. The sorter plans the whole pick first, so a pick runs to the end
  or is refused before anything moves.
- **arm_driver is the only program on the PCA9685**. It glides every move and checks each
  step on the way, and it refuses unsafe targets with the reason in `/arm/status`.
- **STOP**: the app's STOP (or `/arm/release`) releases every servo. The sorter sees
  `released` and stops at once; tap Home, then start the sorter again. Hold the arm when you
  press STOP: the shoulder drops.
- **Physical stop**: a switch on the + line of the 5-6 V servo supply cuts the servos
  whatever the software does.
- **Grab check**: if the ToF sees nothing between the fingers after the lift, the arm
  opens and goes home instead of carrying nothing (or swinging a half-held object).
- **Hands clear** of the table while `stage3/10_sort.sh` runs. The sorter picks only steady
  objects inside the reach ring (180-285 mm) and never inside a bin.

## 6. Known issues

| Issue | Effect | Workaround / plan |
| --- | --- | --- |
| M5 turns only 40 deg left (gears meshed about 3 teeth off) | left side of the table is reachable only to 40 deg | config: M5 limits `[-90, 40]`, photo pose turns right (`m5: -90`); for a full +-90 re-mesh the base gear 3 teeth and recalibrate M5 |
| M4-M1 not measured | picks can land a few mm off | redo `00_calibrate_joints.py` slowly, one key press at a time, **y** at the pose |
| ToF jumper wires on the moving gripper | `Errno 121 Remote I/O error` now and then | the tof node reopens the sensor by itself; reseat or solder the wires |
| App ToF card says "grab missed" when idle | display only: it judges whenever the fingers are fairly closed | ignore unless a pick is running |
| App Live page stayed black while Chrome showed the camera | the WebView had no height, and port 8000 alone is only TROS's start page | fixed on Dec 15: the WebView fills its box and opens `/TogetheROS/` directly; fallback: `http://<board IP>:8000/TogetheROS/` in Chrome |
| Refused moves show as OK in the app | the driver refuses, the app says "M3 to 0 degrees" | watch the board log for `refused:` |
| Control opens the 3D arm in Ghost mode | sticks move only the 3D arm | Options -> Live |
| Pretrained COCO model | only COCO classes are found; COCO is trained on upright photos | a custom YOLO11 on your own objects (`models/README.md`) |
| Camera aim | the calibration needs the table and all 4 markers in view | camera on the front stand, 40 deg tilt, looking back at the arm |

## 7. Recovery

| Symptom | Cause | Fix |
| --- | --- | --- |
| `process has died` for arm_driver, arm limp | an unreachable angle or a crash | hold the arm; `pkill -INT -f "ros2 launch"`; start again; check the log above the traceback |
| `refused: ...` in the log | safety rule (the reason is in the text) | move the object into 180-285 mm, away from the bins |
| sorter: `nothing to sort` | no steady object of a sorted class | check the web view: object detected? score above `min_score`? |
| sorter: `grab missed (ToF)` every time | grip too wide or too high, or ToF unplugged | `grip_width_mm` / `grip_z_mm` in `config/pick_object.json`; `bash stage1/03_i2c_scan.sh` must show 0x29 on bus 0 |
| sorter stopped: STOP was pressed | STOP in the app | tap Home, run `stage3/10_sort.sh` again |
| `Run stage2/05_calibrate_camera.py first` | no `config/table_calib.json` | do the camera calibration |
| camera not found / launch fails | another program holds the camera, or the ribbon | `pkill -INT -f "ros2 launch"`, one camera user at a time; power off before reseating the ribbon |
| bad joint values saved | wrong pose accepted during calibration | `cp config/arm.json.<time>.bak config/arm.json` |
| `Errno 121` on the ToF | loose jumper | reseat the 4 wires with the board off; rescan |

## 8. Benchmark

Fill in from `python3 stage3/01_benchmark.py` (the script prints this table):

| Model | Input | BPU latency 1 thread | BPU FPS 1 thread | BPU FPS 2 threads | Live detections | BPU load (live) | CPU load | SoC temp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| yolo11m_detect_bayese_640x640_nv12_modified.bin | 640x640 NV12 | 34.6 ms | 28.9 | 31.3 | 30.7 /s | 100 % | - | 47.5 C idle, about 60 C live |
| yolo11n_detect_bayese_640x640_nv12.bin | 640x640 NV12 | (run with --model) | | | | | | |

Measured on Dec 14 with `hrt_model_exec perf` (pure BPU, no camera): YOLO11m 640x640 NV12,
34.6 ms average latency and 28.9 FPS on one thread, 31.3 FPS with two threads; BPU idle
(ratio 0) when nothing runs. Live in the TROS web view: 30 fps camera pipeline, `ai_delay`
90-96 ms (camera -> detection, including pre- and post-processing), SoC 59-67 C.
The live pipeline uses YOLO11m (TROS's YOLO11 config on RDK OS 3.5); the Stage 1 photo
test uses YOLO11n.

Measured on Dec 14 with the camera pipeline running (`stage3/01_benchmark.py` while the live
launch runs): 30.7 detections per second on `/hobot_dnn_detection`, BPU ratio 100 % in
`hrut_somstatus`, SoC about 60 C. The same `hrt_model_exec perf` test then drops to 97 ms and
10.3 FPS, because the live YOLO11m already keeps the BPU busy. This is the BPU-path proof: the
`.bin` model runs only on the BPU, and the BPU goes from idle (ratio 0) to full load when the
live detector starts.

Concurrent workloads during a sort: YOLO11m detection on the BPU, and on the CPU the
table_mapper (pixels to table mm), the sorter's tracker (IDs, steady-object check), the
VL53L0X ToF node, the arm driver's glided moves and the app bridge for the phone.
