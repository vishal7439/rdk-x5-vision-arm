# Architecture - RDK X5 Vision Arm

The camera image becomes a list of objects (BPU), each object becomes a position on the
table (calibration), each position becomes joint angles (IK), and every joint command is
checked and smoothed before it reaches the servos.

## Data flow

```mermaid
flowchart LR
  CAM["IMX219 camera<br/>MIPI CSI"] --> MIPI["mipi_cam<br/>NV12 1920x1080"]
  MIPI -->|/hbmem_img| YOLO["YOLO11m detector<br/>BPU (dnn_node_example)"]
  MIPI --> WEB["websocket<br/>web view :8000"]
  YOLO -->|/hobot_dnn_detection| WEB
  YOLO -->|/hobot_dnn_detection| MAP["table_mapper<br/>pixel -> mm"]
  MAP -->|/arm/table_targets| PLAN["sorter (Stage 3)<br/>choose, pick, place"]
  MAP -->|/arm/goal_point| REACH["reach<br/>inverse kinematics"]
  PLAN --> REACH
  REACH -->|/arm/joint_command| DRV["arm_driver<br/>safety + smoothing"]
  TELE["arm_teleop"] -->|/arm/joint_command| DRV
  PP["pick_place"] -->|/arm/joint_command| DRV
  DRV -->|I2C 0x40| PCA["PCA9685"]
  PCA -->|PWM 50 Hz| SERVO["M1-M5 servos"]
  STOP["stop button"] -.->|cuts servo power| SERVO
  APP["Android app<br/>phone, landscape"] -->|HTTP :5001| BRIDGE["app_bridge<br/>HTTP to ROS 2"]
  BRIDGE -->|/arm/joint_command| DRV
  BRIDGE -->|/arm/goal_point| REACH
  MAP -->|/arm/table_targets_json| BRIDGE
  WEB -->|camera + boxes :8000| APP
```

## Modules

| Module | Responsibility | Inputs | Outputs | Failure modes and handling |
| --- | --- | --- | --- | --- |
| mipi_cam (TROS) | camera capture | IMX219 over MIPI CSI | `/hbmem_img` NV12 frames | no frames: launch fails, web view blank; reseat ribbon, one camera user at a time |
| dnn_node_example (TROS) | YOLO11m on the BPU (TROS's YOLO11 config) | `/hbmem_img` | `/hobot_dnn_detection` boxes, classes, scores | model or config missing: launch error; low scores: raise light, retrain |
| table_mapper | pixels -> table mm (fits an upright object to each box: `point:=solid`) | detections, `config/table_calib.json`, `config/camera.json` (lens position) | `/arm/table_targets`, `/arm/table_targets_json`, optional `/arm/goal_point` | no calibration: refuses to start; wrong size: scales to the calibration size |
| reach | IK for a grip point | `/arm/goal_point`, `/arm/joint_states` | `/arm/joint_command` | unreachable or unsafe point: publishes `/arm/reach_status` and sends nothing |
| arm_driver | the only node on the PCA9685 | `/arm/joint_command`, services | `/arm/joint_states`, `/arm/tcp`, `/arm/status` | unsafe target or step: refused/stopped with the reason; released: ignores commands until `/arm/home` |
| arm_teleop | keyboard control | keys, `/arm/joint_states` | `/arm/joint_command`, service calls | no driver: warns, sends nothing |
| pick_place | taught sequence | `config/poses/*.json`, `/arm/joint_states` | `/arm/joint_command` | step not reached in 20 s: stops with the reason |
| armlib.safety | rules from the CAD | joint angles | list of problems | used by every node and script |
| armlib.pickplan | plan for the app's Pick button | object x, y; grip width and height; `config/pick_object.json` | sequence steps run by app_bridge | walks the whole plan with IK and the safety rules before moving; refuses with the reason; lowers the approach near the base |
| app_bridge | phone app link (HTTP on port 5001) | app requests, `/arm/joint_states`, `/arm/status`, `/arm/reach_status`, `/arm/table_targets_json` | `/arm/joint_command`, `/arm/goal_point`, service calls, `/api/state` JSON | driver missing: request answers with an error; unknown path: 404; bad JSON: 400; STOP cancels any sequence and releases the servos |

## Compute allocation

| Where | What runs | Why |
| --- | --- | --- |
| BPU (10 TOPS) | YOLO11m detection (live); Stage 3 stretch: TROS body/hand detector | the heavy neural networks, keeps the CPU free |
| CPU (8x Cortex-A55) | camera pipeline control, detection post-processing, table mapping, IK (numeric, a few ms), safety checks, 50 Hz servo loop, web view | light, latency-sensitive control |
| Off-board | nothing; a PC or phone browser only displays the web view | works without a network to the internet |
| Phone (Android app) | buttons, sliders, object list and the web view; sends HTTP requests to `app_bridge` | no planning or safety on the phone: the board checks every command |

## ROS 2 graph

```mermaid
flowchart LR
  mipi_cam -->|/hbmem_img| dnn_node_example
  dnn_node_example -->|/hobot_dnn_detection| websocket
  dnn_node_example -->|/hobot_dnn_detection| table_mapper
  table_mapper -->|/arm/goal_point| reach
  reach -->|/arm/joint_command| arm_driver
  arm_teleop -->|/arm/joint_command| arm_driver
  pick_place -->|/arm/joint_command| arm_driver
  arm_driver -->|/arm/joint_states| reach
  arm_driver -->|/arm/joint_states| arm_teleop
  arm_driver -->|/arm/joint_states| pick_place
  app_bridge -->|/arm/joint_command| arm_driver
  app_bridge -->|/arm/goal_point| reach
  arm_driver -->|/arm/joint_states| app_bridge
  table_mapper -->|/arm/table_targets_json| app_bridge
```

| Topic / service | Type | From -> to | Rate |
| --- | --- | --- | --- |
| `/hbmem_img` | hbm_img_msgs (shared memory) | mipi_cam -> dnn_node_example | 30 Hz |
| `/hobot_dnn_detection` | ai_msgs/msg/PerceptionTargets | dnn_node_example -> table_mapper, websocket | ~30 Hz (target) |
| `/arm/table_targets` | geometry_msgs/msg/PoseArray (m, frame `table`) | table_mapper -> sorter (Stage 3) | per detection frame |
| `/arm/table_targets_json` | std_msgs/msg/String (class, score, mm, pixel) | table_mapper -> logs, sorter | per detection frame |
| `/arm/goal_point` | geometry_msgs/msg/PointStamped (m) | table_mapper / user -> reach | on demand (every 3 s when following) |
| `/arm/joint_command` | sensor_msgs/msg/JointState (rad, names m1-m5) | reach, arm_teleop, pick_place -> arm_driver | on demand |
| `/arm/joint_states` | sensor_msgs/msg/JointState (rad, commanded) | arm_driver -> all | 20 Hz |
| `/arm/tcp` | geometry_msgs/msg/PointStamped (m) | arm_driver -> logs | 20 Hz |
| `/arm/status` | std_msgs/msg/String | arm_driver -> teleop, logs | on events |
| `/arm/home`, `/arm/release`, `/arm/gripper_open`, `/arm/gripper_close` | std_srvs/srv/Trigger | user / tools -> arm_driver | on demand |
| `/arm/joint_command`, `/arm/goal_point` (from the app) | same types as above | app_bridge -> arm_driver, reach | on demand |
| HTTP `/api/...` on port 5001 | JSON | Android app -> app_bridge | app polls `/api/state` every 0.5 s |

## Frames and units

- **Table frame:** origin on the table under the base axis, x forward, y to the arm's left,
  z up. Scripts use mm; ROS 2 messages use metres and radians.
- **Joint angles:** CAD angles (same as the 3D viewer). M5 0 = forward, M4 0 = upper arm level,
  M3 0 = forearm in line, M2 0 = gripper plate level, M1 0 = fingers closed.

## Timing approach (camera and servos)

There is one camera, so there is no sensor fusion yet. The camera, detector and mapper run
at the camera's rate; the servo loop runs at 50 Hz on its own timer. The arm only acts on a
detection while it is still (Stage 3), so a frame taken during motion is never used for a
grasp.
