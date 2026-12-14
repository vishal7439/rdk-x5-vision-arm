package com.irisrobonium.rdkarm

import android.app.Application
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Holds the connection, polls /api/state twice a second, and sends the commands. */
class ArmViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("rdk_arm", Context.MODE_PRIVATE)

    var address by mutableStateOf(prefs.getString("address", "") ?: "")
    var connected by mutableStateOf(false)
        private set
    var state by mutableStateOf<ArmState?>(null)
        private set
    var message by mutableStateOf("Type the board's IP address and tap Connect")
        private set
    var hoverMm by mutableFloatStateOf(60f)
    /** Pick button grip; set from the board's config/pick_object.json on each connect. */
    var gripWidthMm by mutableFloatStateOf(25f)
    var gripHeightMm by mutableFloatStateOf(15f)
    /** The object waiting for "Pick" in the confirm dialog (null = no dialog). */
    var pendingPick by mutableStateOf<Detection?>(null)
        private set
    var cameraReload by mutableIntStateOf(0)
        private set

    private var api: ArmApi? = null
    private var poll: Job? = null

    /** The TROS web view on the board (camera + YOLO boxes). */
    val cameraUrl: String?
        get() {
            val a = api ?: return null
            val s = state ?: return null
            return a.cameraUrl(s.cameraPort)
        }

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
            var gripSynced = false
            while (isActive) {
                try {
                    val s = withContext(Dispatchers.IO) { a.state() }
                    state = s
                    if (!gripSynced) {
                        gripWidthMm = s.pick.gripWidthMm.toFloat()
                        gripHeightMm = s.pick.gripZMm.toFloat()
                        gripSynced = true
                    }
                    if (!connected) message = "Connected to ${s.robot}"
                    connected = true
                    fails = 0
                } catch (e: CancellationException) {
                    throw e // disconnect or reconnect: stop quietly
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
        api = null
        connected = false
        state = null
        message = "Disconnected"
    }

    fun reloadCamera() {
        cameraReload++
    }

    private fun act(done: String, block: (ArmApi) -> Unit) {
        val a = api
        if (a == null) {
            message = "Connect to the board first"
            return
        }
        viewModelScope.launch {
            message = try {
                withContext(Dispatchers.IO) { block(a) }
                done
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                "Failed: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    fun setJoint(name: String, deg: Double) =
        act("${name.uppercase()} to %.0f°".format(deg)) { it.setJoints(mapOf(name to deg)) }

    fun gripper(open: Boolean) = act(if (open) "Opening the gripper" else "Closing the gripper") { it.gripper(open) }

    fun home() = act("Going home") { it.home() }

    fun stop() = act("STOP: all servos released") { it.stop() }

    fun pose(name: String) = act("Going to $name") { it.pose(name) }

    fun runSequence(name: String, loops: Int) = act("Running $name x$loops") { it.runSequence(name, loops) }

    fun cancelSequence() = act("Sequence cancelled") { it.cancelSequence() }

    fun hoverOver(d: Detection) =
        act("Moving above the ${d.label}") { it.goTo(d.xMm, d.yMm, hoverMm.toDouble()) }

    /** Pick button: show the confirm dialog first. */
    fun askPick(d: Detection) {
        pendingPick = d
    }

    fun cancelPick() {
        pendingPick = null
    }

    fun confirmPick() {
        val d = pendingPick ?: return
        pendingPick = null
        val w = gripWidthMm.toDouble()
        val z = gripHeightMm.toDouble()
        val h = hoverMm.toDouble()
        actText { it.pick(d, w, z, h) }
    }

    /** Like act(), but shows the board's own answer (e.g. the pick plan). */
    private fun actText(block: (ArmApi) -> String) {
        val a = api ?: run {
            message = "Connect to the board first"
            return
        }
        viewModelScope.launch {
            message = try {
                withContext(Dispatchers.IO) { block(a) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                "Failed: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    override fun onCleared() {
        poll?.cancel()
    }
}
