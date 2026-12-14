# IrisArm - Android app

The phone app for the RDK X5 vision arm, in the NIMO style (Kotlin + Jetpack Compose, landscape).
It is a new app; the older `android/RdkArmApp` stays as it is and still works.

## Pages

A rail on the left switches pages. The top bar is always there: connection status,
**Speak**, **Home** and a big red **STOP** (releases every servo and cancels any task).

| Page | What it does |
| --- | --- |
| **Live** | Live camera with YOLO11 boxes (the board's TROS web view, port 8000). On top of it, the **gripper ToF readout**: distance below the gripper, the object's height, and "holding" / "grab missed" after a lift. On the right: every object the camera sees, as table positions in mm, with **Pick** (asks first) and **Sort all into the bin**. |
| **Control** | Two views (switch at the top). **3D arm** (new, fills the page; **Full screen** puts the remote on the whole phone screen with STOP on it): **Remote** (default) - two floating thumb sticks, put a thumb anywhere on each half of the screen: left stick left/right = M5 base, up/down = M4 shoulder; right stick up/down = M3 elbow, left/right = M2 wrist roll; a **GRIP** button toggles M1. With the board connected, Remote asks once and then the arm follows live; without it, the 3D arm is a simulation. **Touch parts**: your real printed parts in 3D, a solid arm (the real one) and a see-through **ghost** you move with your fingers - 1 finger on the column / upper arm / forearm turns M5 / M4 / M3, 1 finger on the gripper or the amber ball drags the grip point (inverse kinematics), 2 fingers on the gripper twist the wrist (M2) and pinch the gripper (M1), 1 or 2 fingers on empty space turn and zoom the view. The ghost turns red when a pose breaks a safety rule. **Ghost** mode: tap **Go to the ghost** (asks first). **Live** mode (asks first): the real arm follows while you drag; STOP turns Live off. **Sliders**: every joint with **- / +** buttons (step 1, 5 or 10 deg) and a slider; open/close gripper; the poses; the board's sequence files. |
| **Tasks** | **Teach a pose**: move the arm, type a name, Save (stored on the board). **Tasks**: build a job from steps (pose, open, close, grip width, wait, pick an object by name or the nearest one), reorder or remove steps, then run it 1, 3, 5 or 10 times. Tasks are kept on the phone. Two examples to start with: `sort` and `wave`. |
| **Voice** | Big **Speak** button, what you said, what IrisArm answered, voice speed, the conversation, and the full **voice manual**. |
| **Connect** | Board IP, Connect, and what has to run on the board. |

## Voice (pre-programmed, no AI model)

Tap **Speak** and talk within 5 seconds. The phone's own speech recognizer turns the voice
into words and IrisArm matches them against a fixed list of commands, then answers out loud
with the phone's text-to-speech. Nothing goes to Gemini or any other model.

- **Never asks first:** `stop`, `halt`, `freeze` (releases every servo), `cancel task`.
- **Asks "Shall I ...?" first** (say yes or no, or tap the button): `go home`, `park`,
  `open / close the gripper`, `go to pose above bin`, `base left 20`, `turn right`,
  `shoulder up`, `elbow down 15`, `wrist right 30`, `pick the bottle`, `pick up the phone`,
  `pick anything`, `sort everything`, `sort all the cups`, `run task sort 5 times`.
- **Answers:** `how far` (ToF), `what do you see`, `status`, `help`.
- **Teach:** `save pose above bin`.

For speech without internet, install the offline English pack on the phone
(Settings > Google > speech / "Offline speech recognition", the menu name differs by phone).

## Build and install (Android Studio)

1. Unzip, then in Android Studio: **File > Open** and pick the `android/IrisArmApp` folder.
2. Wait for **Gradle sync** (first time needs internet). Accept if Studio offers to install
   a missing SDK platform.
3. On the phone: Developer options > **USB debugging** on, connect the cable, allow the PC.
4. Pick the phone and press **Run**. On the first **Speak**, allow the microphone.

Project: `com.irisrobonium.irisarm`, minSdk 26, targetSdk 35, AGP 8.7, Kotlin 2.0,
Compose BOM 2024.12. No third-party libraries; the 3D view uses three.js r128 (MIT) bundled in
`app/src/main/assets/arm3d/` with the CAD rev 8 parts, so it works offline.

## What it needs from the board

Everything the RDK Arm app used already works (`/api/state`, joints, gripper, home, stop,
poses, sequences, pick). IrisArm also uses four additions to `app_bridge` on the board:

| Board API | Used for | Until it exists |
| --- | --- | --- |
| `POST /api/steps {"name","steps":[...],"loops"}` | running task steps | Run shows "unknown path /api/steps" |
| `POST /api/teach {"name"}` | Save pose | Save shows the same kind of message |
| `POST /api/teach/delete {"name"}` | removing a taught pose | same |
| `"tof"` in `/api/state`: `{"ok","mm","object_height_mm","holding"}` | the ToF readout and "how far" | Live shows "not connected yet" |

`steps` use the same format as `config/poses/*.json` (`pose`, `gripper`, `grip_width_mm`,
`wait`, `xyz`), so the board's sequence runner does the moving and its safety checks still apply.
