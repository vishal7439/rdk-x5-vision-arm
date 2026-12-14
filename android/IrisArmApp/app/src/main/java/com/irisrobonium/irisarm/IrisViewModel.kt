package com.irisrobonium.irisarm

import android.app.Application
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.irisrobonium.irisarm.net.ArmApi
import com.irisrobonium.irisarm.net.ArmState
import com.irisrobonium.irisarm.net.Detection
import com.irisrobonium.irisarm.tasks.Labels
import com.irisrobonium.irisarm.tasks.Step
import com.irisrobonium.irisarm.tasks.Task
import com.irisrobonium.irisarm.tasks.TaskEnded
import com.irisrobonium.irisarm.tasks.TaskRunner
import com.irisrobonium.irisarm.tasks.TaskStore
import com.irisrobonium.irisarm.voice.CommandParser
import com.irisrobonium.irisarm.voice.VoiceCmd
import com.irisrobonium.irisarm.voice.VoiceIO
import com.irisrobonium.irisarm.voice.VoiceManual
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** A question waiting for yes or no (asked by voice, or a dialog after a button). */
data class Pending(val title: String, val detail: String, val byVoice: Boolean, val action: () -> Unit)

/**
 * IrisArm's brain on the phone: the board connection (polls /api/state twice a second),
 * every arm command, the tasks, and the pre-programmed voice (no AI model).
 */
class IrisViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("iris_arm", Context.MODE_PRIVATE)

    // ---- connection ----------------------------------------------------------------
    var address by mutableStateOf(prefs.getString("address", "") ?: "")
    var connected by mutableStateOf(false)
        private set
    var state by mutableStateOf<ArmState?>(null)
        private set
    var message by mutableStateOf("Type the board's IP address on the Connect page")
        private set
    var cameraReload by mutableIntStateOf(0)
        private set

    // ---- control, tasks ----------------------------------------------------------
    var jogStep by mutableFloatStateOf(prefs.getFloat("jog_step", 5f))
        private set
    var tasks by mutableStateOf(TaskStore.load(prefs))
        private set
    var selectedTask by mutableStateOf(tasks.firstOrNull()?.name ?: "")
    var taskRunning by mutableStateOf(false)
        private set
    var taskStatus by mutableStateOf("")
        private set

    // ---- voice ---------------------------------------------------------------------
    var micPermission by mutableStateOf(false)
    var listening by mutableStateOf(false)
        private set
    var micLevel by mutableFloatStateOf(0f)
        private set
    var heard by mutableStateOf("")
        private set
    var reply by mutableStateOf("Tap Speak and say \"help\".")
        private set
    var log by mutableStateOf(listOf<String>())
        private set
    var speechRate by mutableFloatStateOf(prefs.getFloat("speech_rate", 1.0f))
        private set
    var pending by mutableStateOf<Pending?>(null)
        private set

    // ---- 3D arm on the Control page --------------------------------------------------
    /** Live = the real arm follows the ghost while you drag; off = move the ghost, then Go. */
    var arm3dLive by mutableStateOf(false)
        private set
    /** The ghost's joint angles (from the 3D page), its safety check, and whether the page is up. */
    var ghost by mutableStateOf<Map<String, Double>?>(null)
        private set
    var ghostSafe by mutableStateOf(true)
        private set
    var ghostProblem by mutableStateOf("")
        private set
    var arm3dReady by mutableStateOf(false)
    /** Remote = two thumb sticks + grip slider on the 3D screen; off = touch the arm's parts. */
    var arm3dRemote by mutableStateOf(true)
        private set
    /** The 3D remote fills the whole screen (STOP stays on it). */
    var arm3dFull by mutableStateOf(false)
    private var liveBusy = false
    private var liveLastSent = 0L
    private var liveQueued: Map<String, Double>? = null

    private var api: ArmApi? = null
    private var poll: Job? = null
    private var taskJob: Job? = null
    private val voice = VoiceIO(app).also { v ->
        v.speechRate = prefs.getFloat("speech_rate", 1.0f)
        v.onListening = { on -> listening = on }
        v.onLevel = { db -> micLevel = ((db + 2f) / 12f).coerceIn(0f, 1f) }
    }

    init {
        // reconnect to the last board on start
        if (address.isNotBlank()) connect()
    }

    /** The TROS web page on the board: live camera with YOLO11 boxes. */
    val cameraUrl: String?
        get() {
            val a = api ?: return null
            val s = state ?: return null
            return a.cameraUrl(s.cameraPort)
        }

    val canMove: Boolean get() = connected && state?.driver == true

    // ================================================================================
    // connection
    // ================================================================================
    fun connect() {
        val a = try {
            ArmApi(address)
        } catch (e: IllegalArgumentException) {
            message = e.message ?: "Check the address"
            return
        }
        prefs.edit().putString("address", address.trim()).apply()
        api = a
        poll?.cancel()
        message = "Connecting to ${a.host}:${a.port} ..."
        poll = viewModelScope.launch {
            var fails = 0
            while (isActive) {
                try {
                    val s = withContext(Dispatchers.IO) { a.state() }
                    state = s
                    if (!connected) message = "Connected to ${s.robot}"
                    connected = true
                    fails = 0
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    fails++
                    if (fails >= 2) {
                        connected = false
                        message = "Not connected: ${e.message ?: e.javaClass.simpleName}"
                    }
                }
                delay(500)
            }
        }
    }

    fun disconnect() {
        poll?.cancel()
        poll = null
        taskJob?.cancel()
        api = null
        connected = false
        state = null
        message = "Disconnected"
    }

    fun reloadCamera() {
        cameraReload++
    }

    // ================================================================================
    // arm commands (buttons and voice both end up here)
    // ================================================================================
    private fun act(done: String, speakIt: Boolean = false, block: (ArmApi) -> Unit) {
        val a = api ?: run {
            say("I'm not connected to the arm. Open the Connect page first.", speakIt)
            return
        }
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { block(a) }
                say(done, speakIt)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                say("That didn't work: ${e.message ?: e.javaClass.simpleName}", speakIt)
            }
        }
    }

    /** STOP: cancels any task and releases every servo. Never asks first. */
    fun stop(speakIt: Boolean = false) {
        taskJob?.cancel()
        pending = null
        arm3dLive = false
        act("Stopped. All servos are released. Say or tap Home to take control again.", speakIt) { it.stop() }
    }

    fun home(speakIt: Boolean = false) = act("Going home.", speakIt) { it.home() }

    fun pose(name: String, speakIt: Boolean = false) =
        act("Going to the ${name.replace('_', ' ')} pose.", speakIt) { it.pose(name) }

    fun gripper(open: Boolean, speakIt: Boolean = false) =
        act(if (open) "Opening the gripper." else "Closing the gripper.", speakIt) { it.gripper(open) }

    /** A sequence file on the board (config/poses/<name>.json), run once. */
    fun runBoardSequence(name: String, loops: Int = 1) = act("Running $name.") { it.runSequence(name, loops) }

    fun setJoint(name: String, deg: Double, speakIt: Boolean = false) =
        act("${jointName(name)} to %.0f degrees.".format(deg), speakIt) { it.setJoints(mapOf(name to deg)) }

    /** Target for a jog of delta degrees, or null if it would pass the joint limit. */
    fun nudgeTarget(name: String, delta: Double): Double? {
        val s = state ?: return null
        val now = s.joints[name] ?: return null
        val lim = s.limits[name] ?: (-90.0..90.0)
        val t = now + delta
        return if (t < lim.start - 0.01 || t > lim.endInclusive + 0.01) null else t
    }

    fun jog(name: String, sign: Int) {
        val t = nudgeTarget(name, sign * jogStep.toDouble())
        if (t == null) {
            message = "${jointName(name)}: that would pass its limit"
            return
        }
        setJoint(name, t)
    }

    fun chooseJogStep(deg: Float) {
        jogStep = deg
        prefs.edit().putFloat("jog_step", deg).apply()
    }

    fun jointName(name: String): String = state?.labels?.get(name) ?: name.uppercase()

    fun teach(name: String, speakIt: Boolean = false) {
        val n = name.trim().replace(' ', '_')
        if (n.isEmpty()) {
            say("Give the pose a name first.", speakIt)
            return
        }
        act("Saved this position as the ${n.replace('_', ' ')} pose.", speakIt) { it.teach(n) }
    }

    fun forgetPose(name: String) = act("Removed the pose $name.") { it.forgetPose(name) }

    // ---- pick and sort ---------------------------------------------------------------
    /** Pick button on the Live page: ask first with a dialog. */
    fun askPick(d: Detection) {
        pending = Pending(
            "Pick the ${d.label}?",
            "It is at x %.0f, y %.0f mm. The arm picks it and drops it in the bin. Keep hands clear; STOP is at the top."
                .format(d.xMm, d.yMm),
            byVoice = false,
        ) { pickNow(d, false) }
    }

    private fun pickNow(d: Detection, speakIt: Boolean) {
        val a = api ?: return say("I'm not connected to the arm.", speakIt)
        val p = state?.pick ?: return say("No data from the board yet.", speakIt)
        viewModelScope.launch {
            try {
                val msg = withContext(Dispatchers.IO) { a.pick(d, p.gripWidthMm, p.gripZMm, p.hoverZMm) }
                say(if (speakIt) "Picking the ${d.label}." else msg, speakIt)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                say("I can't pick the ${d.label}: ${e.message}", speakIt)
            }
        }
    }

    /** Pick every matching object (label blank = everything) one by one, at most 20. */
    fun sortAll(label: String, speakIt: Boolean = false) {
        val name = if (label.isBlank()) "sort everything" else "sort the ${label}s"
        runTaskObject(Task(name, listOf(Step.Pick(label))), 20, speakIt)
    }

    // ---- tasks -----------------------------------------------------------------------
    fun runTask(name: String, loops: Int, speakIt: Boolean = false) {
        val t = tasks.firstOrNull { it.name == name } ?: return say("There is no task called $name.", speakIt)
        runTaskObject(t, loops, speakIt)
    }

    private fun runTaskObject(task: Task, loops: Int, speakIt: Boolean) {
        val a = api ?: return say("I'm not connected to the arm.", speakIt)
        if (taskRunning) return say("A task is already running. Say cancel task first.", speakIt)
        taskRunning = true
        taskStatus = "Starting ${task.name} ..."
        say("Starting ${task.name}" + if (loops > 1) ", $loops times." else ".", speakIt)
        taskJob = viewModelScope.launch {
            try {
                TaskRunner(a).run(task, loops) { p -> taskStatus = p }
                taskStatus = "${task.name}: done"
                say("${task.name} is done.", speakIt)
            } catch (e: TaskEnded) {
                taskStatus = "${task.name}: ${e.message}"
                say("${e.message}. ${task.name} has finished.", speakIt)
            } catch (e: CancellationException) {
                taskStatus = "${task.name}: cancelled"
                withContext(Dispatchers.IO + kotlinx.coroutines.NonCancellable) {
                    try {
                        a.cancelSequence()
                    } catch (ignored: Exception) {
                    }
                }
                throw e
            } catch (e: Exception) {
                taskStatus = "${task.name} stopped: ${e.message}"
                say("${task.name} stopped: ${e.message}", speakIt)
            } finally {
                taskRunning = false
            }
        }
    }

    fun cancelTask(speakIt: Boolean = false) {
        if (taskJob?.isActive == true) {
            taskJob?.cancel()
            say("Task cancelled.", speakIt)
        } else {
            act("Cancelled.", speakIt) { it.cancelSequence() }
        }
    }

    private fun saveTasks(list: List<Task>) {
        tasks = list
        TaskStore.save(prefs, list)
    }

    fun newTask(name: String) {
        val n = name.trim().lowercase().replace(' ', '_')
        if (n.isEmpty()) return
        if (tasks.any { it.name == n }) {
            selectedTask = n
            return
        }
        saveTasks(tasks + Task(n, listOf(Step.Pose("home"))))
        selectedTask = n
        message = "New task $n: add its steps on the right."
    }

    fun deleteTask(name: String) {
        saveTasks(tasks.filter { it.name != name })
        if (selectedTask == name) selectedTask = tasks.firstOrNull()?.name ?: ""
    }

    private fun editTask(name: String, change: (MutableList<Step>) -> Unit) {
        saveTasks(tasks.map { t ->
            if (t.name != name) t else Task(t.name, t.steps.toMutableList().also(change))
        })
    }

    fun addStep(name: String, step: Step) = editTask(name) { it.add(step) }

    fun removeStep(name: String, index: Int) = editTask(name) { if (index in it.indices) it.removeAt(index) }

    fun moveStep(name: String, index: Int, by: Int) = editTask(name) {
        val to = index + by
        if (index in it.indices && to in it.indices) {
            val s = it.removeAt(index)
            it.add(to, s)
        }
    }

    // ================================================================================
    // 3D arm: the page sends the ghost; Go (asks first) or Live sends it to the arm
    // ================================================================================
    fun onGhost(target: Map<String, Double>, safe: Boolean, problem: String, final: Boolean) {
        ghost = target
        ghostSafe = safe
        ghostProblem = problem
        if (arm3dLive) liveSend(target, safe, final)
    }

    /** Live mode: at most one command in flight, about 7 per second, and always the last one. */
    private fun liveSend(target: Map<String, Double>, safe: Boolean, final: Boolean) {
        val a = api ?: return
        if (!canMove || taskRunning) return
        if (!safe) {
            message = "Live: not sent, $ghostProblem"
            return
        }
        if (liveBusy) {
            if (final) liveQueued = target
            return
        }
        val now = System.currentTimeMillis()
        if (!final && now - liveLastSent < 150) return
        liveBusy = true
        liveLastSent = now
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { a.setJoints(target) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                message = "Live: ${e.message ?: e.javaClass.simpleName}"
            } finally {
                liveBusy = false
                val q = liveQueued
                liveQueued = null
                if (q != null && arm3dLive) liveSend(q, ghostSafe, true)
            }
        }
    }

    /** Ghost mode: Go asks first, then the arm glides to the ghost. */
    fun askGoGhost() {
        val g = ghost ?: run {
            message = "Move the ghost first"
            return
        }
        if (!canMove) {
            message = "Connect to the board and start the arm driver first"
            return
        }
        if (!ghostSafe) {
            message = "The ghost pose is not safe: $ghostProblem"
            return
        }
        val angles = listOf("m5", "m4", "m3", "m2", "m1").joinToString("   ") { k -> "${k.uppercase()} %.0f°".format(g[k] ?: 0.0) }
        pending = Pending(
            "Move the arm to the ghost?",
            "$angles\nThe arm glides there. Keep hands clear; STOP is at the top.",
            byVoice = false,
        ) { act("Moving to the ghost pose.") { it.setJoints(g) } }
    }

    /** Remote control on: like a real remote, the arm follows live (asks once when connected). */
    fun chooseRemote(on: Boolean) {
        arm3dRemote = on
        if (on && canMove && !arm3dLive) setLive(true)
        if (on && !canMove) message = "Remote: simulation only until you connect to the arm"
    }

    /** Turning Live on asks first. */
    fun setLive(on: Boolean) {
        if (!on) {
            arm3dLive = false
            message = "Ghost mode: move the ghost, then tap Go"
            return
        }
        if (arm3dLive) return
        pending = Pending(
            "Turn on Live mode?",
            "The real arm will follow the ghost while you drag it. Move slowly, keep hands clear, and keep STOP in reach.",
            byVoice = false,
        ) {
            arm3dLive = true
            message = "LIVE: the real arm follows the ghost"
        }
    }

    // ================================================================================
    // voice: tap Speak -> 5 s window -> CommandParser -> confirm -> act
    // ================================================================================
    fun setRate(rate: Float) {
        speechRate = rate
        voice.speechRate = rate
        prefs.edit().putFloat("speech_rate", rate).apply()
    }

    fun testVoice() = voice.speak("Hello, I am Iris Arm. Say help to hear what I can do.")

    private fun addLog(line: String) {
        log = (listOf(line) + log).take(30)
    }

    /** Shows a message; speaks it too when the request came by voice. */
    private fun say(text: String, speakIt: Boolean) {
        message = text
        if (speakIt) {
            reply = text
            addLog("IrisArm: $text")
            voice.speak(text)
        }
    }

    fun micTap() {
        if (!micPermission) {
            message = "Allow the microphone to use voice"
            return
        }
        if (listening) {
            voice.cancelListening()
            return
        }
        voice.stopSpeaking()
        heard = ""
        voice.listen(5000) { list, problem -> onHeard(list, problem) }
    }

    private fun onHeard(candidates: List<String>, problem: String?) {
        if (candidates.isEmpty()) {
            reply = problem ?: "I didn't catch that"
            message = reply
            if (pending?.byVoice == true) {
                reply = "Say yes or no, or tap a button."
                voice.speak(reply)
            }
            return
        }
        heard = candidates.first()
        addLog("You: ${candidates.first()}")

        // a question is open: stop wins, then yes / no
        val open = pending
        if (open != null) {
            if (candidates.any { CommandParser.parse(it, emptyList(), emptyList(), emptyList()) == VoiceCmd.Stop }) {
                stop(true)
                return
            }
            val answer = candidates.firstNotNullOfOrNull { CommandParser.yesNo(it) }
            when (answer) {
                VoiceCmd.Yes -> confirmPending()
                VoiceCmd.No -> cancelPending()
                else -> {
                    reply = "Please say yes or no, or tap a button."
                    voice.speak(reply)
                }
            }
            return
        }

        val s = state
        val poses = s?.poses ?: emptyList()
        val labels = s?.detections?.map { it.label }?.distinct() ?: emptyList()
        val names = tasks.map { it.name }
        val parsed = candidates.map { CommandParser.parse(it, poses, names, labels) }
        val cmd = parsed.firstOrNull { it !is VoiceCmd.Unknown } ?: parsed.first()
        handle(cmd)
    }

    private fun handle(cmd: VoiceCmd) {
        val s = state
        when (cmd) {
            VoiceCmd.Stop -> stop(true)
            VoiceCmd.CancelTask -> cancelTask(true)
            VoiceCmd.SayHelp -> say(VoiceManual.SPOKEN, true)
            VoiceCmd.SayDistance -> say(distanceText(s), true)
            VoiceCmd.SaySeen -> say(seenText(s), true)
            VoiceCmd.SayStatus -> say(statusText(s), true)
            VoiceCmd.Yes, VoiceCmd.No -> say("There is nothing to answer right now.", true)
            is VoiceCmd.Teach -> teach(cmd.name, true)
            is VoiceCmd.Unknown -> say(
                if (cmd.hint.isNotBlank()) "${cmd.hint}." else "Sorry, I didn't understand \"${cmd.heard}\". Say help to hear what I can do.",
                true,
            )
            else -> askToMove(cmd, s)
        }
    }

    /** Every voice command that moves the arm asks first; you answer yes / no or tap. */
    private fun askToMove(cmd: VoiceCmd, s: ArmState?) {
        if (api == null || s == null) return say("I'm not connected to the arm.", true)
        if (taskRunning && cmd !is VoiceCmd.RunTask) return say("I'm busy with a task. Say cancel task first.", true)
        when (cmd) {
            VoiceCmd.Home -> confirmByVoice("Shall I go home?") { home(true) }
            is VoiceCmd.GoPose -> {
                if (cmd.name !in s.poses) return say("I don't know a pose called ${cmd.name.replace('_', ' ')}.", true)
                confirmByVoice("Shall I go to the ${cmd.name.replace('_', ' ')} pose?") { pose(cmd.name, true) }
            }
            is VoiceCmd.Gripper ->
                confirmByVoice(if (cmd.open) "Shall I open the gripper?" else "Shall I close the gripper?") { gripper(cmd.open, true) }
            is VoiceCmd.Pick -> {
                val d = Labels.nearest(s, cmd.label)
                    ?: return say(if (cmd.label.isBlank()) "I can't see anything to pick." else "I can't see a ${cmd.label} right now.", true)
                confirmByVoice("Shall I pick the ${d.label} and drop it in the bin?") { pickNow(d, true) }
            }
            is VoiceCmd.SortAll -> {
                val n = s.detections.count { !it.inBin && Labels.matches(it.label, cmd.label) }
                if (n == 0) return say("There is nothing to sort.", true)
                val what = if (cmd.label.isBlank()) (if (n == 1) "object" else "objects") else (if (n == 1) cmd.label else "${cmd.label}s")
                confirmByVoice("I can see $n $what. Shall I put them in the bin?") { sortAll(cmd.label, true) }
            }
            is VoiceCmd.RunTask -> {
                if (taskRunning) return say("A task is already running. Say cancel task first.", true)
                val times = if (cmd.times == 1) "once" else "${cmd.times} times"
                confirmByVoice("Shall I run the ${cmd.name.replace('_', ' ')} task $times?") { runTask(cmd.name, cmd.times, true) }
            }
            is VoiceCmd.Nudge -> {
                val t = nudgeTarget(cmd.joint, cmd.deg) ?: return say("That would pass the ${jointName(cmd.joint)} limit.", true)
                confirmByVoice("Shall I ${cmd.words}?") { setJoint(cmd.joint, t, true) }
            }
            else -> say("Sorry, I can't do that yet.", true)
        }
    }

    private fun confirmByVoice(question: String, action: () -> Unit) {
        pending = Pending(question, "Say yes or no, or tap a button.", byVoice = true, action = action)
        reply = question
        addLog("IrisArm: $question")
        voice.speak(question) {
            if (pending != null && micPermission) voice.listen(5000) { list, problem -> onHeard(list, problem) }
        }
    }

    fun confirmPending() {
        val p = pending ?: return
        pending = null
        voice.cancelListening()
        p.action()
    }

    fun cancelPending() {
        val p = pending ?: return
        pending = null
        voice.cancelListening()
        if (p.byVoice) say("Okay, I won't.", true) else message = "Cancelled"
    }

    // ---- spoken answers ------------------------------------------------------------
    fun distanceText(s: ArmState?): String {
        val t = s?.tof ?: return "The distance sensor is not connected yet."
        val mm = t.mm
        if (!t.valid || mm == null) return "The distance sensor sees nothing in range."
        val h = t.heightMm
        return if (h != null && h > 5) {
            "%.0f millimetres below the gripper. The object there is about %.0f millimetres tall.".format(mm, h)
        } else {
            "%.0f millimetres below the gripper.".format(mm)
        }
    }

    private fun seenText(s: ArmState?): String {
        if (s == null) return "I'm not connected to the arm."
        if (!s.vision) return "The camera is not running on the board."
        val free = s.detections.filter { !it.inBin }
        if (free.isEmpty()) return "I don't see any objects on the table."
        val counts = free.groupingBy { it.label }.eachCount()
        val parts = counts.map { (label, n) -> if (n == 1) "one $label" else "$n ${label}s" }
        return "I can see " + when (parts.size) {
            1 -> parts[0]
            else -> parts.dropLast(1).joinToString(", ") + " and " + parts.last()
        } + "."
    }

    private fun statusText(s: ArmState?): String = when {
        s == null -> "I'm not connected to the arm."
        !s.driver -> "I'm connected, but the arm driver is not running on the board."
        taskRunning -> "I'm running a task. $taskStatus."
        s.status.startsWith("released") -> "I'm connected. The servos are released; say go home to take control."
        else -> "I'm connected and ready."
    }

    override fun onCleared() {
        poll?.cancel()
        voice.shutdown()
    }
}
