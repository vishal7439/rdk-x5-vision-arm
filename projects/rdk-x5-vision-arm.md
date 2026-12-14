# RDK X5 Vision Arm

- **Author:** Vishal Kumar Bharti ([GitHub: vishal7439](https://github.com/vishal7439))
- **Board:** D-Robotics RDK X5
- **Repository:** [GitHub link]
- **Status:** Stage 1 and Stage 2

## What it is

A 3D-printed, 5-servo desk arm. A fixed IMX219 camera on a small stand in front of the arm watches the table, YOLO11m
runs on the RDK X5's BPU, and the arm picks objects and drops them into bins. Everything
runs on the board, with no cloud.

## Hardware

RDK X5 (metal case), IMX219 camera (MIPI CSI), PCA9685 servo driver (I2C), 4x MG996R and
1x Deao 20 kg servo, 5-6 V servo supply with a stop button, PLA parts designed in OpenSCAD
and printed on a Bambu Lab A1 mini.

## Stage 1 - Ignite

- Board bring-up: RDK OS flashed with RDK Studio, SSH over Wi-Fi - [evidence link]
- Sensor: IMX219 over MIPI CSI; PCA9685 over I2C (bus 5, 0x40) driving the gripper - [photo/clip link]
- AI: YOLO11m object detection on the BPU (34.6 ms, 28.9 FPS on one BPU thread) - [screenshot link]
- Community post: [Discord permalink]

## Stage 2 - Build

- Proposal: `docs/stage2/proposal.md`
- Architecture (data flow, modules, compute split, ROS 2 graph): `docs/stage2/architecture.md`
- Engineering plan (BOM, schedule, risks, repo layout): `docs/stage2/engineering_plan.md`
- Roadmap: `ROADMAP.md`
- Working: safe 5-joint motion, taught pick and place, camera-to-table calibration,
  camera -> IK -> arm - [clip link]
- Phone app (Android, Kotlin + Jetpack Compose): joint sliders, gripper, STOP, live camera
  with YOLO boxes, poses, "go above" a detected object, and "Pick": the arm picks it and
  drops it in the bin - `android/RdkArmApp` - [clip link]
- Community post: [permalink]

## Stage 3 - Launch

- Demo video: [link]
- Benchmarks: [link]
- Final post: [link]
