# Engineering plan - RDK X5 Vision Arm

## Bill of materials

| Qty | Item | Supplier / SKU | Voltage / interface | Note |
| --- | --- | --- | --- | --- |
| 1 | RDK X5 in the official metal case | D-Robotics | 5 V USB-C (its own adapter) | runs everything |
| 1 | microSD card, 16 GB or more | any | - | RDK OS, flashed with RDK Studio |
| 1 | IMX219 camera module | any RDK-compatible | MIPI CSI | on the front camera stand (CAD rev 8), 20-25 cm 22-pin ribbon |
| 1 | PCA9685 16-channel servo driver | generic | 3.3 V logic, I2C 0x40; V+ 5-6 V | pins 1, 3, 5, 6 |
| 4 | TowerPro MG996R servo | TowerPro | 4.8-7.2 V, PWM | M1 gripper, M2 wrist, M3 elbow, M5 base |
| 1 | Deao 20 kg digital servo | Deao | PWM (check 180 or 270 deg travel) | M4 shoulder |
| 5 | round servo horns, 25T | with the servos | - | M2 self-tapping screws |
| 1 | DC supply 5-6 V, 10 A | any | servo power | never from the board |
| 1 | latching stop button | any | in the servo supply + wire | hardware stop |
| 1 | capacitor 1000 uF, 16 V | any | across PCA9685 V+ | steadies the servo supply |
| 1 set | printed parts, rev 7 | own design, PLA on a Bambu Lab A1 mini | - | 28 parts incl. turntable rod |
| 1 set | M3 screws, nyloc nuts, washers | any | - | per the CAD header list |
| 1 set | jumper wires; 16 AWG wire for servo power | any | - | |
| 1 | A4 sheet with ArUco markers | `assets/aruco_markers_A4.pdf` | - | camera calibration |

## Schedule to the final demo

| Date | Milestone |
| --- | --- |
| Dec 9 | Stage 1 done: flash, SSH, camera, I2C, gripper, YOLO11n on the BPU; Stage 1 posts |
| Dec 10 | Arm printed and assembled, servos centred, all five joints moving safely (sweep test) |
| Dec 11 | Taught pick and place, camera calibration, Stage 2 docs and posts |
| Dec 12 | Own dataset (about 200 photos, 3 classes), YOLO11n trained and converted for the BPU |
| Dec 13 | Sorter node: detection -> table -> IK -> pick -> bin, tracker confirms picks |
| Dec 14 | 20-try test, benchmark table, demo video, technical docs |
| Dec 15 | Final posts, showcase PR, check every link |

## Top five risks

| # | Risk | Trigger | Mitigation | Fallback |
| --- | --- | --- | --- | --- |
| 1 | Servo supply sags: twitching, board resets | twitch when 2+ servos move, RDK reboots | separate 5-6 V 10 A supply, grounds joined, 1000 uF capacitor, speed limits | move one joint at a time, lower speed |
| 2 | Shoulder overload or printed part breaks | M4 stalls or gets hot, cracks at the fork | rev 7 parts checked for fit, 45 deg/s shoulder limit, light objects only | reprint with more walls/infill, shorten reach |
| 3 | Camera-to-table error too large to grasp | test marker more than 5 mm off | flat ArUco markers, re-calibrate after any camera move | open the gripper wider, approach from higher, second look before closing |
| 4 | Detection unreliable on own objects | under 80 % correct in tests | train YOLO11n on own photos under the same light | sort by colour with OpenCV, or use COCO classes |
| 5 | Not enough time before Dec 15 | arm not moving by Dec 11 | dry-run mode for all code, teach-mode pick and place first | demo taught sorting plus live vision mapping |

## Repository structure

| Planned folder | In this repo |
| --- | --- |
| `src/` | `armlib/` (library) and `ros2_ws/src/rdk_arm/` (ROS 2 nodes) |
| `launch/` | `ros2_ws/src/rdk_arm/launch/` |
| `models/` | `models/` (custom YOLO11n for Stage 3) |
| `config/` | `config/` (servos, rules, poses, calibration) |
| `docs/` | `docs/` (this plan, proposal, architecture) |
| `tests/` | `tests/` (hardware-free self test) |
