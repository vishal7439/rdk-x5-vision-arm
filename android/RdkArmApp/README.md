# RDK Arm - Android app

Landscape controller for the RDK X5 vision arm (Kotlin + Jetpack Compose).

- **Top bar:** board IP, Connect, connection status, Home and a big red **STOP**
  (releases every servo and cancels a running sequence).
- **Left:** live camera with the YOLO boxes (the board's TROS web view, port 8000).
- **Right, three tabs:**
  - **Joints:** a slider for each joint (M5 base to M1 gripper), open/close gripper,
    the grip point position. A joint moves when you let go of its slider.
  - **Poses:** home, photo, park and every pose you taught with `stage2/02_jog.py`;
    run the pick-and-place sequence 1, 3 or 5 times, with progress and Cancel.
  - **Objects:** what YOLO sees, as table positions in mm. Tap **Go above** and the arm
    hovers over that object (set the height with the slider). Objects outside the
    180-285 mm reach ring are marked "out of reach".
  - **Pick** (next to Go above): the app asks first, then the arm picks the object and
    drops it in the bin (x 240, y 120 mm, set in `config/pick_object.json` on the board).
    **Change** opens the grip sliders: width (how far the fingers close) and height above
    the table. The board checks the whole pick before the arm moves and refuses with the
    reason if any part is unsafe; near the base it comes down from a lower height. Objects
    already in the bin show "in bin". While it runs you see the step, and Cancel.

The arm's own safety rules still apply: the driver refuses unsafe moves, and the reason
shows at the bottom of the control panel.

## Build and install (Android Studio)

1. Unzip, then in Android Studio: **File > Open** and pick the `android/RdkArmApp` folder.
2. Wait for **Gradle sync** (first time needs internet). If Studio offers to install a
   missing SDK platform or to upgrade the Android Gradle plugin, accept.
3. On the phone: Settings > About phone > tap Build number 7 times, then turn on
   **USB debugging** in Developer options. Connect the USB cable and allow the PC.
4. Pick the phone in the device list and press **Run**.

Project: `com.irisrobonium.rdkarm`, minSdk 26, targetSdk 35, AGP 8.7, Kotlin 2.0,
Compose BOM 2024.12. No third-party libraries.

## Use it with the arm

On the RDK X5 (RDK Studio terminal). Run `bash stage2/09_ros2_build.sh` once after you
upload this version of the repo, so the `app_bridge` node is built:

```bash
cd ~/rdk-x5-vision-arm && source setup_env.sh
bash stage2/13_ros2_app.sh        # terminal 1: driver + IK + app bridge (prints the IP to type)
bash stage2/11_ros2_vision.sh     # terminal 2: camera + YOLO + objects (optional)
```

Phone and board must be on the same Wi-Fi (or the board on the phone's hotspot). Type
the IP that `13_ros2_app.sh` prints (port 5001 is the default, or type `IP:port`) and
tap **Connect**. If the board joins a phone hotspot, check its IP again after you
restart the hotspot.

## Board endpoints (app_bridge, port 5001)

| Method | Path | Body |
| --- | --- | --- |
| GET | `/api/state` | - |
| POST | `/api/joints` | `{"m4": 10, "m3": -50}` (degrees, any joints) |
| POST | `/api/gripper` | `{"action": "open"}` or `{"deg": 12}` |
| POST | `/api/home`, `/api/stop`, `/api/sequence/cancel` | `{}` |
| POST | `/api/pose` | `{"name": "home"}` |
| POST | `/api/sequence` | `{"name": "pick_place", "loops": 1}` |
| POST | `/api/goto` | `{"x_mm": 250, "y_mm": -60, "z_mm": 60}` |
| POST | `/api/pick` | `{"x_mm": 250, "y_mm": -60, "label": "cup", "grip_width_mm": 25, "grip_z_mm": 15, "hover_z_mm": 60}` |

Quick test from the board itself: `curl http://localhost:5001/api/state`
