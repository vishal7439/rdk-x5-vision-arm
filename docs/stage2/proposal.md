# Proposal - RDK X5 Vision Arm

**One line:** a 3D-printed, 5-servo desk arm that looks at the table through a fixed
overhead camera, finds objects with YOLO on the RDK X5's BPU, and sorts them into bins,
all on one board.

## Operating scenario and constraints

- A desk or lab bench, about 60 x 40 cm in front of the arm, indoor light.
- The arm reaches table points **180-285 mm** from its base centre. Lifting room grows with
  distance: about 15 mm at 180 mm, about 75 mm at 225 mm, over 100 mm from 240 mm.
- Small, light objects that fit a two-point gripper: blocks, caps, small parts up to about
  60 mm wide and 50 g.
- One RDK X5 does everything: camera, AI, planning, servo control. No cloud, no PC in the loop.
- Servos are hobby PWM servos (no position feedback), so safety comes from software limits,
  a slow, smoothed motion profile and a hardware stop button.

## Intended user and interaction model

- **Makers, students and small labs** who want a low-cost, open vision arm they can print
  and modify, and a teaching platform for edge AI and robotics.
- **Interaction:** place objects on the table, start the sorter, watch the live web view
  (boxes, IDs, the arm's current step) on any PC or phone browser. Teach poses with the
  keyboard tool, change the sort rules in a JSON file, stop at any time with the button
  or one command.

## Core capabilities

| Layer | Capability |
| --- | --- |
| Perception | IMX219 over MIPI CSI, YOLO11 detection on the BPU (YOLO11m live), ArUco-based camera-to-table calibration (pixel -> mm) |
| Decision | target choice per class, inverse kinematics from the CAD geometry, safety rules on every command, pick/place sequencing |
| Actuation | PCA9685 over I2C driving 5 servos (base, shoulder, elbow, wrist roll, gripper) with smoothed, speed-limited motion |

## Innovation compared with a stock demo

1. **Fixed camera with table calibration** instead of a camera on the arm: the whole table
   stays in view while the arm moves, and every detection becomes a position in mm. Since
   CAD rev 8 the camera sits on a small stand in front of the arm (the RDK X5 stands upright
   under it, so the short camera ribbon reaches). Because it sees objects from the side, the
   lens position from the CAD turns the calibration into a full camera model, and each YOLO
   box is fitted as an upright object, so tall objects map to their true middle.
2. **CAD-derived kinematics and safety:** link lengths, joint offsets and the safe-pose
   rules (camera stand, forearm level, table, base) come straight from the arm's OpenSCAD
   model, and are enforced on every command, even in manual jogging.
3. **Fully open, printable hardware:** all parts designed in OpenSCAD (rev 7), printed on a
   Bambu Lab A1 mini, with fit and clearance checks before printing.
4. **One library, two front ends:** the same Python code runs the standalone scripts and
   the ROS 2 nodes, so tests done in one carry over to the other.
5. **Stage 3:** a tracker confirms each pick by watching the object leave its spot; stretch
   goal, a hand detector on the BPU pauses the arm when a hand enters the table area.

## Measurable success targets

| Target | Goal | How it is measured |
| --- | --- | --- |
| Detection rate | about 30 FPS (the camera's rate), continuous | `ros2 topic hz /hobot_dnn_detection` |
| Camera-to-table error | at most 3 mm rms at the marks, test marker within 5 mm | `05_calibrate_camera.py`, `06_pixel_to_table.py --aruco` |
| Correct sorts | at least 80 % over 20 tries | logged test run, Stage 3 |
| Time per object | under 15 s from detection to drop | logged test run, Stage 3 |
| Servo command rate | 50 Hz, smoothed | `arm_driver` timer |
| Unsafe commands executed | 0 | every command goes through `armlib.safety` |
