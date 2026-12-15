# Stage 3 submission: showcase PR steps (Vishal + junior)

Robotics Dream Keeper Challenge 2026 Winter. **Final submissions close on December 15, 2026.**
Do the parts in order. Every link below must open without signing in.

| Part | What | Who |
| --- | --- | --- |
| A | Upload the demo video | Vishal |
| B | Open the showcase PR | Junior (signed in to the **vishal7439** account if possible) or Vishal |
| C | Post the final announcement on Discord | Vishal |
| D | Add the video and Discord links to the PR | Whoever is signed in as **vishal7439** |
| E | Check everything, answer reviews | Both |

Already done, nothing to do here:

- All Stage 1, 2, 3 code: https://github.com/vishal7439/rdk-x5-vision-arm (public, MIT)
- The showcase file, ready on its own branch of the fork:
  https://github.com/vishal7439/Robotics-Dream-Keeper-Challenge-Winter/blob/showcase/vishal7439-stage3/projects/VishalBharti-Project-RDKX5VisionArm.md

---

## Part A: Demo video (Vishal)

The rules: **3 to 7 minutes**, 1080p if possible, show the hardware and the screen output, and
**at least 30 seconds of continuous AI** (the camera detecting and the arm working, without a cut).

A simple order that covers everything:

1. **About 20 s:** you and the arm: "RDK X5 Vision Arm, it sorts objects on its own."
2. **About 40 s:** the hardware: RDK X5, IMX219 camera on the front stand, PCA9685, the 5 servos,
   the ToF sensor on the gripper, and the servo power switch (emergency stop).
3. **About 40 s:** the IrisArm app: type the board IP, it connects, tap **Home**, show the Live
   camera with YOLO boxes and the ToF distance, and move a joint.
4. **At least 60 s, no cut:** the sorter running (`bash stage3/10_sort.sh`) with 2 or 3 objects:
   it finds an object, picks it, checks the grab, and drops it in its bin. Keep the camera web view
   with the boxes visible on a screen at the same time if you can.
5. **About 30 s:** the benchmark numbers (YOLO11m on the BPU: 34.6 ms, 28.9 FPS; 30.7
   detections/s live; BPU 100 % while live).
6. **About 15 s:** safety: press **STOP** in the app and the arm releases.
7. **About 15 s:** the GitHub repo link on screen, and thanks.

Upload it to YouTube as **Public** or **Unlisted** (not Private: the reviewers can't open Private).
Copy the link, for example `https://youtu.be/xxxxxxxxxxx`.

Do not put the video file into GitHub. Only the link goes in.

---

## Part B: Open the PR (junior)

1. Sign in to GitHub. If possible use the **vishal7439** account: whoever opens the PR shows as its
   author, and the participant is Vishal.
2. Open this link:
   https://github.com/vishal7439/Robotics-Dream-Keeper-Challenge-Winter/pull/new/showcase/vishal7439-stage3
3. Check the bar at the top:
   - **base repository:** `D-Robotics/Robotics-Dream-Keeper-Challenge-Winter`, **base:** `main`
   - **head repository:** `vishal7439/Robotics-Dream-Keeper-Challenge-Winter`, **compare:** `showcase/vishal7439-stage3`
   - It should say **Able to merge**, and "1 file changed" further down.
4. In **Title**, paste:

   ```text
   [Showcase] VishalBharti — RDK X5 Vision Arm (Stage 3)
   ```

5. In the big description box, paste:

   ```markdown
   Stage 3 showcase for **RDK X5 Vision Arm**: a 3D-printed 5-servo arm that sorts objects with YOLO11m on the RDK X5 BPU, a VL53L0X ToF grab check on the gripper, a ROS 2 sorter node, and the IrisArm Android app.

   - Showcase file: `projects/VishalBharti-Project-RDKX5VisionArm.md`
   - Source: https://github.com/vishal7439/rdk-x5-vision-arm (MIT)

   The demo video and the community post permalink will be added to this PR as soon as they are posted.

   - [x] Participant name matches the filename
   - [x] Current stage is stated
   - [x] Source repository is public
   - [ ] Required evidence links are included (demo video and community post follow)
   - [ ] Demo link is stable (video follows)
   - [x] I agree that this showcase document may be used for program promotion, judging, and archives
   ```

   The last box means Vishal agrees that the organizers may use the document. The file has
   the same sentence, as the challenge template requires.

6. Click **Create pull request**.
7. Copy the PR's address from the browser, for example
   `https://github.com/D-Robotics/Robotics-Dream-Keeper-Challenge-Winter/pull/40`, and send it to Vishal.

If GitHub says the branch is not found, check that you opened the exact link in step 2.

---

## Part C: Discord announcement (Vishal)

Post this in your challenge thread on the official Discord, with the two links filled in:

```text
RDK X5 Vision Arm: Stage 3 final submission

A 3D-printed 5-servo arm on the RDK X5 that sorts objects by itself: YOLO11m on the BPU
(28.9 FPS, 30.7 detections/s live), a VL53L0X ToF grab check on the gripper, a ROS 2 sorter
node, and my IrisArm Android app to control it.

Code (MIT): https://github.com/vishal7439/rdk-x5-vision-arm
Demo video: <YouTube link from Part A>
Showcase PR: <PR link from Part B>
```

Then copy the post's permalink: on PC, right-click the message > **Copy Message Link**; on the
phone, long-press the message > **Copy Message Link**. It looks like
`https://discord.com/channels/.../.../...`.

---

## Part D: Add the video and Discord links to the PR

This edits the file on the PR branch, so it must be done while signed in as **vishal7439**
(another account can't change Vishal's fork). The PR updates by itself; there is no need to open a new one.

1. Open the file on the PR branch:
   https://github.com/vishal7439/Robotics-Dream-Keeper-Challenge-Winter/blob/showcase/vishal7439-stage3/projects/VishalBharti-Project-RDKX5VisionArm.md
2. Click the **pencil** icon (Edit this file), top right of the file.
3. Find the line that starts with `- **Demo video:**` and replace the **whole line** with:

   ```markdown
   - **Demo video:** https://youtu.be/xxxxxxxxxxx
   ```

4. Find the line that starts with `- **Community post:**` and replace the **whole line** with:

   ```markdown
   - **Community post:** https://discord.com/channels/xxx/xxx/xxx
   ```

5. Click **Commit changes...**, keep **Commit directly to the `showcase/vishal7439-stage3` branch**,
   write `Add demo video and community post links`, and click **Commit changes**.
6. Open the PR (link from Part B), click **...** > **Edit** on the description, tick the two boxes
   that were empty, and delete the sentence "The demo video and the community post permalink will be
   added...". Click **Update comment**.

Keep the copy in the code repo the same (optional): edit
https://github.com/vishal7439/rdk-x5-vision-arm/blob/main/projects/rdk-x5-vision-arm.md the same way.

---

## Part E: Final check (both)

- [ ] The video opens in a private/incognito browser window (no sign-in) and is 3 to 7 minutes
- [ ] The Discord link opens the right message
- [ ] The PR shows **1 file changed**: `projects/VishalBharti-Project-RDKX5VisionArm.md`
- [ ] The PR's description has all boxes ticked
- [ ] https://github.com/vishal7439/rdk-x5-vision-arm opens in a private window
- [ ] No passwords, tokens, Wi-Fi details or private screenshots anywhere

**After submitting:**

- **If a reviewer asks for changes:** edit the same file on the same branch (Part D, steps 1 to 5).
  The PR updates by itself. Reply to the reviewer in the PR.
- **Keep everything online** until at least **January 31, 2027**: judging runs Dec 16 to 31, the
  Show & Tell is on Jan 7, and the long-tail showcase runs to Jan 31. Do not delete or rename the
  repo, the fork, the branch or the video, and do not make them private.
- **Do not merge or close the PR yourself:** the organizers merge it.
