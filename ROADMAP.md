# Roadmap - RDK X5 Vision Arm

Final submissions close on **Dec 31, 2026**, extended from Dec 15 (check the time zone in the
rules; if it is 23:59 China time, GMT+8, that is 9:29 pm in India).

**Status on Dec 26, 2026:** Stages 1, 2 and 3 are built and working. The one open item is the
Stage 3 Discord post. Demo video: https://youtu.be/R2kNp5ab3H0

## Build plan, Dec 13-15 (printer is the critical path)

About 450 g of PLA, 25-38 h on the A1 mini, so the printer runs non-stop from Dec 13 while
the bench work happens in parallel. Times are India time (IST).

| When | Printer | Work |
| --- | --- | --- |
| Dec 13, 13:00-01:00 | Batch 1: base, leg x4, turntable_gear_rod, turntable_rod_short, base_pinion, column_socket, column | Bench (to 22:00): board check + SSH, camera photo, YOLO live, PCA9685 scan, servo centring, VL53L0X test, `install.sh` + ROS 2 build |
| Dec 14, 01:00-15:00 | Batch 2: forks, idlers, beams, caps, wrist_mount, gripper_base, fingers, pivot_spacer, clips, ToF mount | 08:00-22:00: base, turntable, column, arm; jog, sweep, teach poses |
| Dec 14 15:00 - Dec 15 03:00 | Batch 3: front_base, stand_post, front_top, cam_head_low, link_bar_a, link_bar_b | (sleep) |
| Dec 15, 07:00-12:00 | - | Stand + camera, calibration, reach and replay, full ROS 2 run, ToF check |
| Dec 15, 12:00-15:00 | - | Benchmarks, 20-try sorting test |
| Dec 15, 15:00-20:00 | - | Demo video, README + docs, GitHub public, community post, showcase PR |

Hardware: RDK X5 4 GB, IMX219 (MIPI CSI), PCA9685 (I2C5, 0x40), 4x MG996R + 1x Deao 20 kg
(channels M1 0, M2 1, M3 2, M4 3, M5 4), VL53L0X GY-530 on the gripper (I2C bus 0, 0x29).
Servo supply: 5-6 V, 5 A or more, with a switch on its + line (the physical emergency stop).

Fallback if printing runs late: skip the printed camera stand, put the RDK X5 and camera on a
box at the same spot and calibrate as normal.

## Stage 1 - Ignite: the arm can see

- [x] RDK OS flashed with RDK Studio, board on Wi-Fi, SSH working (`stage1/01_board_check.sh`)
- [x] IMX219 photo over MIPI CSI (`stage1/02_camera_photo.py`)
- [x] PCA9685 found on I2C bus 5 at 0x40 (`stage1/03_i2c_scan.sh`)
- [x] Gripper opens and closes (`stage1/04_gripper_test.py`)
- [x] VL53L0X ToF on the gripper reads distance (`stage1/08_tof_test.py`, bus 0, 0x29)
- [x] YOLO11 on the BPU: YOLO11n photo test (`stage1/05_yolo_photo.py`), YOLO11m live (`stage1/06_tros_yolo_live.sh`)
- [x] Stage 1 Discord check-in and LinkedIn post
- [x] Showcase PR: [#36](https://github.com/D-Robotics/Robotics-Dream-Keeper-Challenge-Winter/pull/36)

## Stage 2 - Build: the arm gets a body

- [x] Rev 7 parts printed, servos centred, horns fitted, arm assembled
- [x] Joints calibrated with the horns on (`stage2/00_calibrate_joints.py`); values and status in `docs/stage3/technical.md`, section 4
- [x] All five joints move through their safe ranges (IrisArm sliders; script: `stage2/03_sweep_test.py`)
- [x] Taught pick and place (`stage2/04_replay.py`, ROS 2 `pick_place`)
- [x] Camera-to-table calibration under 3 mm (`stage2/05_calibrate_camera.py`)
- [x] Camera -> table -> IK -> arm (`stage2/07_reach_point.py --aruco 4`)
- [x] ROS 2 graph running (`stage2/10_ros2_arm.sh`, `stage2/11_ros2_vision.sh`)
- [x] Phone app controls the arm over Wi-Fi (`android/IrisArmApp`, `stage2/13_ros2_app.sh`)
- [x] Pick a detected object from the app and drop it in the bin (Pick button)
- [x] Proposal, architecture, engineering plan in `docs/stage2/`
- [x] Stage 2 community post, showcase file updated

## Stage 3 - Launch: the arm sorts on its own

- [x] Sorter node: choose target -> pick -> bin, tracker confirms each pick
- [x] VL53L0X on the gripper: object height before the grab, grab confirmed after the lift (sensor fusion with the camera)
- [x] Live web view with the YOLO boxes (port 8000); IDs and the arm's current step on `/arm/sorter_status`
- [x] Benchmark table (model, input, FPS, latency, BPU load) with BPU-path proof
- [x] 20-try test: at least 80 % correct
- [x] Demo video: https://youtu.be/R2kNp5ab3H0
- [x] Technical docs: interfaces, calibration, safety, known issues, recovery
- [x] Showcase PR with every link: [#36](https://github.com/D-Robotics/Robotics-Dream-Keeper-Challenge-Winter/pull/36)
- [ ] Stage 3 Discord post

## Next steps, after the challenge

- [ ] Own dataset, and a custom YOLO11n for our own objects converted for the BPU (`models/`)
- [ ] Hand detector on the BPU that pauses the arm
