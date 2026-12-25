# RDK X5 Vision Arm

A 3D-printed, 5-servo desk arm on the D-Robotics **RDK X5**. A fixed IMX219 camera
watches the table (from a small stand in front of the arm since CAD rev 8, or from the
older overhead stand), YOLO11 runs on the BPU (YOLO11m in the live camera pipeline,
YOLO11n in the Stage 1 photo test), and the arm picks objects and drops
them into bins. Everything runs on the board, with no cloud.

**Demo video:** https://youtu.be/R2kNp5ab3H0

Entry for the **Robotics Dream Keeper Challenge 2026 Winter**. This repo holds the
**Stage 1 (Ignite)**, **Stage 2 (Build)** and **Stage 3 (Launch)** code, in two styles that
share one library:

- **Python scripts** in `stage1/`, `stage2/` and `stage3/`, each runs on its own from the terminal.
- **ROS 2 (TROS Humble) package** `rdk_arm` in `ros2_ws/`, with launch files.

Plus the **IrisArm** Android app (`android/IrisArmApp`): live camera with YOLO boxes and the
gripper ToF reading, joint sliders, a 3D arm with two thumb sticks and a grip slider, Pick,
poses, tasks and voice commands. Stage 3 documentation: `docs/stage3/technical.md`.

Everything here is run from **RDK Studio**: its Files view to upload, its Terminal to run.

---

## Quick start (from GitHub, in the RDK X5 terminal)

```bash
git clone https://github.com/vishal7439/rdk-x5-vision-arm.git ~/rdk-x5-vision-arm
cd ~/rdk-x5-vision-arm
bash install.sh                  # one time: scripts, smbus2, tools, self test
source setup_env.sh              # every new terminal
bash stage2/09_ros2_build.sh     # build the ROS 2 package (once, and after updates)
bash stage3/10_sort.sh           # launch: camera + YOLO11 + arm + ToF + app bridge + sorter
```

- **Stop:** Ctrl+C in the terminal, or **STOP** in the IrisArm app (releases every servo;
  hold the arm). The switch on the servo supply cuts the servos whatever the software does.
- **Start at power-on:** `bash stage3/autostart.sh install`, then open IrisArm and type the
  board's IP.
- **Recovery:** `pkill -INT -f "ros2 launch"`, then launch again; the full table is in
  `docs/stage3/technical.md`, section 7.
- First time on a new arm: wire it (section 2), calibrate the joints and the camera
  (sections 4 and 5), then sort.

## 1. Put the code on the board (RDK Studio only)

1. On your PC, unzip `rdk-x5-vision-arm.zip` (right-click > Extract All).
2. In RDK Studio, open your RDK X5 and go to **Files**. Open your home folder
   (`/home/sunrise`, or `/root` if you log in as root).
3. Drag the `rdk-x5-vision-arm` folder from your PC into the Files window
   (or use **Upload** and pick the folder).
4. Right-click the uploaded folder > **Open terminal here**.
5. One-time setup:

   ```bash
   bash install.sh
   ```

   It makes the scripts executable, installs `smbus2` (I2C), checks `i2c-tools` and
   `colcon`, and runs the hardware-free self test (`tests/test_armlib.py`, 41 checks).
6. In **every new terminal**:

   ```bash
   cd ~/rdk-x5-vision-arm && source setup_env.sh
   ```

> Windows unzip drops the "executable" flag, so this README always runs scripts with
> `bash ...` or `python3 ...`. That works either way.

**Updating to a new version.** `config/` on the board holds your servo setup, taught poses
and camera calibration, so save it before you upload a new ZIP:

```bash
cp -r ~/rdk-x5-vision-arm/config ~/config-backup        # before the upload
```

After the upload, put your files back and rebuild ROS 2:

```bash
cp -n ~/config-backup/poses/taught.json ~/rdk-x5-vision-arm/config/poses/ 2>/dev/null
cp -n ~/config-backup/table_calib.json ~/rdk-x5-vision-arm/config/ 2>/dev/null
cp ~/config-backup/arm.json ~/rdk-x5-vision-arm/config/  # only if you changed arm.json
cd ~/rdk-x5-vision-arm && bash stage2/09_ros2_build.sh
```

## 2. Wiring

| From | To | Note |
| --- | --- | --- |
| PCA9685 VCC | RDK X5 40-pin **pin 1** (3.3 V) | logic power only |
| PCA9685 GND | **pin 6** (GND) | |
| PCA9685 SDA | **pin 3** | I2C bus 5 on the RDK X5 |
| PCA9685 SCL | **pin 5** | |
| PCA9685 V+ / GND terminal | 5-6 V servo supply (10 A recommended) | never the board's 5 V pin |
| Stop button | in the **+** wire of the servo supply | cuts servo power, the board keeps running |
| M1 gripper | PCA9685 channel 0 | MG996R |
| M2 wrist roll | channel 1 | MG996R |
| M3 elbow | channel 2 | MG996R |
| M4 shoulder | channel 3 | Deao 20 kg |
| M5 base | channel 4 | MG996R |
| IMX219 ribbon | RDK X5 MIPI CSI port | power off while plugging it in |

The servo supply ground and the RDK X5 ground must meet (through the PCA9685 GND).

## 3. Stage 1 - Ignite: the arm can see

| Step | Command | Proof it gives |
| --- | --- | --- |
| Board, network, SSH, BPU | `bash stage1/01_board_check.sh` | log with OS image, IP, internet, SSH, TROS, BPU status |
| Camera photo (MIPI CSI) | `python3 stage1/02_camera_photo.py` | 1920x1080 photo of the table |
| Find the servo board (I2C) | `bash stage1/03_i2c_scan.sh` | `i2cdetect` table with `40` on bus 5 |
| First motion | `python3 stage1/04_gripper_test.py` | gripper opens and closes 3 times |
| First AI (Python) | `python3 stage1/05_yolo_photo.py` | YOLO11n on the BPU, result picture + log |
| First AI (ROS 2, live) | `bash stage1/06_tros_yolo_live.sh` | live boxes at `http://<board IP>:8000/TogetheROS/` |
| ROS 2 proof | `bash stage1/07_tros_proof.sh` (2nd terminal) | topics, detection rate, one message, BPU load |

Every script saves its output in `evidence/stage1/` with a time stamp. Download what you
need from RDK Studio Files. **Before posting, hide Wi-Fi passwords, tokens, keys and
device serials.** If the camera does not open from Python, `02_camera_photo.py` prints
the fallback with the official dump sample and `stage1/yuv_to_jpg.py`.

**Stage 1 deliverables map:** flash + SSH = RDK Studio flashing screenshot + `01` log;
sensor = `02` photo + `03`/`04` (clip of the gripper); AI = `05` result picture or the
`06` web view; repo = this README; community post and showcase PR = `projects/`.

## 4. Servo setup (`config/arm.json`)

Angles everywhere are **CAD angles in degrees**, the same numbers as the 3D viewer.

| Field | Meaning |
| --- | --- |
| `channel` | PCA9685 output (0-15) |
| `min_us`, `max_us`, `travel_deg` | pulse for servo angle 0 and for `travel_deg` (default 500-2500 us over 180 deg) |
| `servo_center_deg` | servo angle at the middle (90) |
| `cad_at_center` | CAD angle the joint has at the servo middle (M4 = 40, the rest 0) |
| `direction` | `1` or `-1`: flip it if the joint moves the wrong way |
| `limits` | software limits in CAD degrees |
| `max_speed_dps` | top speed for that joint |
| `rules` | the CAD safety rules (camera stand, forearm level, table, base) |

- **Easiest:** `python3 stage2/00_calibrate_joints.py` measures `direction`, `cad_at_center` and
  (with its optional pose B) `travel_deg` for every joint, with the horns already fitted.
- **Direction check:** run `python3 stage2/02_jog.py`, pick a joint, press UP. M4 UP must
  lift the upper arm, M3 UP must lift the forearm, M5 UP must turn the arm to its left,
  M1 UP must open the fingers. If not, change that joint's `direction` to `-1` (or `1`).
- **270 deg servo?** Some 20 kg servos turn 270 deg. Then set `travel_deg` to 270 for M4.
- **Fine-tune the middle:** if a joint is a few degrees off at home, change its
  `cad_at_center` a little (for example 40 -> 42) instead of refitting the horn.
- **More lift close to the base:** the elbow stops at M3 = -90 (servo end). Fitting M3's
  horn with the forearm bent 30 deg down and setting `cad_at_center: -30`,
  `limits: [-110, 60]` gives more room. Only do this together, and re-run `03_sweep_test.py`.

## 5. Stage 2 - Build: the arm gets a body

### Python scripts

| Step | Command | What happens |
| --- | --- | --- |
| Centre the servos | `python3 stage2/01_center_servos.py` | **horns off**: every servo to its middle, then fit the horns |
| Calibrate the joints | `python3 stage2/00_calibrate_joints.py` | **horns on**: one joint at a time, wiggle + arrow keys to poses you can see; writes `direction`, `cad_at_center` (and `travel_deg` with pose B) to `config/arm.json` after you say yes |
| Jog and teach | `python3 stage2/02_jog.py` | keys move each joint; `t` saves a named pose |
| Sweep test | `python3 stage2/03_sweep_test.py` | each joint as far as the rules allow, table of safe ranges |
| Taught pick and place | `python3 stage2/04_replay.py --loops 3` | plays `config/poses/pick_place.json` |
| Camera calibration | `python3 stage2/05_calibrate_camera.py` | ArUco markers > `config/table_calib.json` |
| Check calibration | `python3 stage2/06_pixel_to_table.py --aruco` | table position of test marker ID 4 |
| Camera > arm | `python3 stage2/07_reach_point.py --aruco 4 --touch` | finds the marker, IK, points the gripper at it |
| Kinematics report | `python3 stage2/08_kinematics_report.py` | poses, IK for the marks, reach map (no hardware) |

Add `--dry-run` to any moving script to try it without hardware.

**Markers:** print `assets/aruco_markers_A4.pdf` at 100 % (the bar must measure 50 mm).

**Front camera stand (CAD rev 8).** The RDK X5 stands upright on its own foot about 40 cm in
front of the arm, joined to the base by the link bar, with the camera on top looking back
at the work area. After you build or move it, re-run `05_calibrate_camera.py`. The thin
link bar runs under the middle of the sheet; the markers sit clear of it. The camera sees
objects from the side, so the box centre of a tall object maps too far away (up to 5 cm
for a 7 cm tall one). `table_mapper` therefore fits an upright object to the whole box
(`point:=solid`, the default), using the lens position in `config/camera.json`; in tests
on a model of this camera it lands within 1 mm. With the old overhead stand, set
`"mount": "overhead"` there and run `11_ros2_vision.sh point:=center`.
Tape IDs 0-3 flat with their centres at x/y = (180, 100), (180, -100), (260, -100),
(260, 100) mm from the centre of the base disc (x forward, y to the arm's left):

```
           far (x = 260)
     ID 3 (260, 100)     ID 2 (260, -100)
     ID 0 (180, 100)     ID 1 (180, -100)
           near (x = 180)
   left (+y)          base          right (-y)
```

**Where the arm reaches:** table points 180-285 mm from the base centre. Lifting room is
smallest near 180 mm (about 15 mm) and grows with distance (about 75 mm at 225 mm, over
100 mm from 240 mm). Put things to pick 230-285 mm out. Run `08_kinematics_report.py` for
the full map.

### ROS 2 (TROS Humble)

```bash
bash stage2/09_ros2_build.sh          # once, builds ros2_ws
source setup_env.sh                   # in every terminal
```

| Terminal | Command | What runs |
| --- | --- | --- |
| 1 | `bash stage2/10_ros2_arm.sh` (`dry_run:=true` to test) | `arm_driver` (PCA9685, safety, smoothing) + `reach` (IK) |
| 2 | `bash stage2/11_ros2_vision.sh` | MIPI camera + YOLO11 on the BPU + web view :8000/TogetheROS/ + `table_mapper` |
| 3 | `ros2 run rdk_arm arm_teleop` | keyboard control through ROS 2 |
| 3 | `ros2 run rdk_arm pick_place --ros-args -p loops:=3` | taught pick and place through ROS 2 |
| 4 | `bash stage2/12_ros2_proof.sh` | saves nodes, topics, rates and sample messages |

Useful commands:

```bash
ros2 topic pub --once /arm/goal_point geometry_msgs/msg/PointStamped "{point: {x: 0.25, y: -0.06, z: 0.06}}"
ros2 service call /arm/home std_srvs/srv/Trigger
ros2 service call /arm/release std_srvs/srv/Trigger
ros2 topic echo /arm/table_targets_json
bash stage2/11_ros2_vision.sh follow_class:=cup     # the arm hovers over a detected cup
```

The camera can be used by one program at a time: stop the ROS 2 vision launch before
running the Python camera scripts, and the other way round.

### Gripper ToF sensor (VL53L0X)

The GY-530 VL53L0X on the gripper looks along the fingers. Wiring: VIN 3.3 V, GND, SDA pin 27,
SCL pin 28 (I2C bus 0, address 0x29). Test it alone with `python3 stage1/08_tof_test.py`.
`ros2 launch rdk_arm app.launch.py` starts the `tof` node (`/arm/tof`, sensor_msgs/Range); the
app bridge fuses it with the joint angles (`armlib/tof_fusion.py`): object height under the
gripper and a grab check after a lift, shown in the IrisArm app. Settings: `config/tof.json`
(measure `sensor_behind_tcp_mm` on your gripper).

### IrisArm app (new)

`android/IrisArmApp` is the newer phone app: live camera with the gripper ToF readout,
manual control, teach and tasks, and pre-programmed voice commands (no AI model).
See `android/IrisArmApp/README.md`. The RDK Arm app below still works as before.

### Android app

`android/RdkArmApp` is an Android Studio project (Kotlin + Jetpack Compose, landscape):
joint sliders, gripper, Home and STOP, the live camera with YOLO boxes, poses and the
pick-and-place sequence, and a list of detected objects you can send the arm above, or
**Pick**: the arm picks that object and drops it in the bin (asks first; grip width and
height sliders; bin position in `config/pick_object.json`). Every pick is checked from start
to end before the arm moves (`armlib/pickplan.py`).
It talks to the `app_bridge` node on port 5001. Build steps are in
`android/RdkArmApp/README.md`. On the board:

| Terminal | Command | What runs |
| --- | --- | --- |
| 1 | `bash stage2/13_ros2_app.sh` (instead of `10_ros2_arm.sh`) | driver + IK + app bridge; prints the IP to type in the app |
| 2 | `bash stage2/11_ros2_vision.sh` | camera, YOLO and objects for the app |

If the board still has the earlier upload of this repo, upload this version and run
`bash stage2/09_ros2_build.sh` again, so the new `app_bridge` node gets built.

## 5b. Stage 3 - Launch: the arm sorts on its own

```bash
bash stage2/09_ros2_build.sh                # once after updating (adds the sorter node)
bash stage3/10_sort.sh                      # camera + YOLO11 + arm + ToF + app bridge + sorter
bash stage3/10_sort.sh max_picks:=20        # the 20-try test: summary at the end
python3 stage3/01_benchmark.py              # BPU latency/FPS, live rate, BPU load, temperature
```

The sorter watches with the arm at home, gives every object an ID (tracker), picks a steady
one, checks the grab with the gripper ToF after the lift, drops it in the bin for its class
(`config/sorter.json`), and checks with the camera that it left its spot. Every try is logged
to `evidence/stage3/`. Needs the camera calibration (`config/table_calib.json`).
Details, safety, known issues and recovery: `docs/stage3/technical.md`.

**Start at power-on:** `bash stage3/autostart.sh install` (once). Every boot then starts the
servo driver (limp until Home in the app), the IrisArm app bridge and the camera, so the app
just connects. `bash stage3/autostart.sh stop | start | restart | status | logs`. Stop it before
running calibration or test scripts that use the servos, camera or ToF directly (they tell you).

## 6. Safety

- Every command, and every step on the way, is checked against the joint limits and the
  CAD rules: M4 at most 50 deg (overhead camera stand), M4 + M3 at most 0 (forearm never above
  level), finger tips at least 3 mm above the table, grip point at least 150 mm from the
  base centre. Unsafe targets are refused with the reason.
- **Stop button** in the servo supply: cuts servo power at once. **Software stop:**
  `r` in the jog/teleop tools, `ros2 service call /arm/release std_srvs/srv/Trigger`, or
  Ctrl+C in any script. All of them release the servos (the arm sags, so keep it low).
- At start-up the arm jumps to the home pose. Hold it near home before you start.
- `01_center_servos.py` only runs after you type `HORNS OFF`.

## 7. Troubleshooting

| Problem | Fix |
| --- | --- |
| `No PCA9685 found at 0x40` | Check the 4 logic wires and 3.3 V; run `bash stage1/03_i2c_scan.sh`. |
| Permission denied on `/dev/i2c-5` | Run as root, or `sudo usermod -aG i2c $USER` and log in again. |
| Servos twitch or the board resets | Servo supply too weak, or grounds not joined. Use 5-6 V, 10 A, and join the grounds. |
| A joint moves the wrong way | Flip its `direction` in `config/arm.json`. |
| Camera will not open | Stop ROS 2 camera launches; reseat the ribbon with power off; `sudo dmesg \| grep -i imx219`. |
| `No module named hobot_vio` | Update to the latest RDK OS image with RDK Studio. |
| `armlib not found` in ROS 2 | `source setup_env.sh` in that terminal. |
| `colcon: command not found` | `sudo apt install python3-colcon-common-extensions` |
| `config/yolov11workconfig.json` not found | Run vision through `stage2/11_ros2_vision.sh` (it copies TROS's config folder into `run/`). |
| "no safe solution for target" | The point is outside the reach ring or too high there; see section 5. |
| App says "Not connected" | Same Wi-Fi for phone and board; use the IP `13_ros2_app.sh` prints; test with `curl http://localhost:5001/api/state` on the board. |
| App camera panel is blank | Start `stage2/11_ros2_vision.sh`, then tap Reload in the app. |
| Calibration error over 3 mm | Re-measure the marker centres, flatten them, re-run `05`. |

## 8. Repo layout

```
armlib/            shared library: PCA9685 driver, servo mapping, safety, kinematics (IK), camera, calibration, pick planner
stage1/            Stage 1 scripts (board, camera, I2C, gripper, YOLO on the BPU, TROS live)
stage2/            Stage 2 scripts (centre, jog/teach, sweep, replay, calibration, reach, ROS 2 helpers)
ros2_ws/src/rdk_arm  ROS 2 package: arm_driver, arm_teleop, reach, pick_place, table_mapper, app_bridge + launch files
android/RdkArmApp  Android Studio project for the phone app
android/IrisArmApp Android Studio project for IrisArm: camera + ToF, control, teach and tasks, pre-programmed voice
config/            arm.json (servos and rules), poses/, table_calib.json (made by stage2/05),
                   pick_object.json (bin and grip defaults for the app's Pick button)
assets/            printable ArUco marker sheet
docs/stage2/       proposal, architecture (data flow + ROS 2 graph), engineering plan (BOM, risks)
models/            custom YOLO model for Stage 3 goes here
projects/          showcase file for the challenge repository PR
tests/             hardware-free self test
evidence/          logs and pictures the scripts save (not committed)
```

## 9. Dependencies

RDK OS 3.x for the RDK X5 (Ubuntu 22.04) with TROS Humble, Python 3.10, numpy, OpenCV,
`hobot_vio`, the official samples in `/app/pydev_demo`, and `smbus2` (installed by
`install.sh`). The kinematics, safety rules and reach numbers come from the arm's CAD
(OpenSCAD rev 7).

## License

MIT, see `LICENSE`.
