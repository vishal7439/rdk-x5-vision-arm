package com.irisrobonium.irisarm.ui

import android.annotation.SuppressLint
import android.os.Handler
import android.os.Looper
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.irisrobonium.irisarm.IrisViewModel
import org.json.JSONArray
import org.json.JSONObject

/** The 3D page (assets/arm3d/index.html) calls these from JavaScript. */
class Arm3DBridge(private val vm: IrisViewModel) {
    private val main = Handler(Looper.getMainLooper())

    @JavascriptInterface
    fun onReady() {
        main.post { vm.arm3dReady = true }
    }

    @JavascriptInterface
    fun onTarget(json: String, safe: Boolean, problem: String, last: Boolean) {
        val o = try {
            JSONObject(json)
        } catch (e: Exception) {
            return
        }
        val target = mutableMapOf<String, Double>()
        o.keys().forEach { k -> target[k] = o.optDouble(k) }
        main.post { vm.onGhost(target, safe, problem, last) }
    }
}

private val JOINT_ROWS = listOf("m5" to "Base", "m4" to "Shoulder", "m3" to "Elbow", "m2" to "Wrist roll", "m1" to "Gripper")

/**
 * The 3D arm: your real printed parts, a solid copy for the real arm and a see-through
 * ghost you move with your fingers. Ghost mode: Go (asks first). Live mode: the arm follows.
 */
@SuppressLint("SetJavaScriptEnabled", "JavascriptInterface")
@Composable
fun Arm3DPage(vm: IrisViewModel, onSliders: (() -> Unit)? = null) {
    val web = remember { mutableStateOf<WebView?>(null) }
    val onText = MaterialTheme.colorScheme.onSurface
    fun js(code: String) {
        web.value?.evaluateJavascript(code, null)
    }

    val s = vm.state
    // keep the page in step with the board and the mode
    LaunchedEffect(vm.arm3dReady, s?.joints) {
        val j = s?.joints
        if (vm.arm3dReady && !j.isNullOrEmpty()) js("iris.setReal(${JSONObject(j as Map<*, *>)})")
    }
    LaunchedEffect(vm.arm3dReady, s?.limits) {
        val lim = s?.limits
        if (vm.arm3dReady && !lim.isNullOrEmpty()) {
            val o = JSONObject()
            lim.forEach { (k, r) -> o.put(k, JSONArray().put(r.start).put(r.endInclusive)) }
            js("iris.setLimits($o)")
        }
    }
    LaunchedEffect(vm.arm3dReady, vm.canMove) {
        if (vm.arm3dReady) js("iris.setConnected(${vm.canMove})")
    }
    LaunchedEffect(vm.arm3dReady, vm.arm3dLive) {
        if (vm.arm3dReady) js("iris.setMode('${if (vm.arm3dLive) "live" else "ghost"}')")
    }
    LaunchedEffect(vm.arm3dReady, vm.arm3dRemote) {
        if (vm.arm3dReady) js("iris.setControl('${if (vm.arm3dRemote) "remote" else "parts"}')")
    }
    DisposableEffect(Unit) {
        onDispose { vm.arm3dReady = false }
    }

    // full-width 3D by default (like the remote preview); Options opens the side panel
    var showPanel by rememberSaveable { mutableStateOf(false) }
    Row(Modifier.fillMaxSize()) {
        Box(
            Modifier
                .weight(if (showPanel) 0.7f else 1f)
                .fillMaxHeight()
                .background(Color(0xFF0D1117))
        ) {
            AndroidView(
                factory = { ctx ->
                    WebView(ctx).apply {
                        // MATCH_PARENT matters: with the default (wrap content) a WebView gives the
                        // page a zero-height viewport, so the 3D view, sticks and GRIP never show
                        layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                        settings.javaScriptEnabled = true
                        settings.allowFileAccess = true
                        settings.builtInZoomControls = false
                        settings.setSupportZoom(false)
                        setBackgroundColor(android.graphics.Color.parseColor("#0D1117"))
                        addJavascriptInterface(Arm3DBridge(vm), "IrisBridge")
                        webViewClient = WebViewClient()
                        loadUrl("file:///android_asset/arm3d/index.html")
                        web.value = this
                    }
                },
                modifier = Modifier.fillMaxSize(),
                onRelease = { w ->
                    web.value = null
                    w.removeJavascriptInterface("IrisBridge")
                    w.stopLoading()
                    w.destroy()
                },
            )
            if (!vm.arm3dReady) {
                Text("Loading the 3D arm ...", color = Color.LightGray, modifier = Modifier.align(Alignment.Center))
            }
            val pad = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
            Row(
                Modifier.align(Alignment.TopEnd).padding(6.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (vm.arm3dFull) {
                    Button(
                        onClick = { vm.stop() },
                        colors = ButtonDefaults.buttonColors(containerColor = StopRed, contentColor = Color.White),
                        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 6.dp),
                    ) { Text("STOP", fontWeight = FontWeight.Bold, fontSize = 18.sp) }
                    FilledTonalButton(onClick = { vm.arm3dFull = false }, contentPadding = pad) { Text("Exit full screen") }
                } else {
                    if (onSliders != null) {
                        FilledTonalButton(onClick = onSliders, contentPadding = pad) { Text("Sliders") }
                    }
                    FilledTonalButton(onClick = { vm.arm3dFull = true }, contentPadding = pad) { Text("Full screen") }
                }
                FilledTonalButton(onClick = { showPanel = !showPanel }, contentPadding = pad) {
                    Text(if (showPanel) "Close options" else "Options")
                }
            }
        }
        if (showPanel) {
        Spacer(Modifier.width(8.dp))
        Panel(Modifier.weight(0.3f).fillMaxHeight()) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                SectionTitle("Control")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Choice(vm.arm3dRemote, "Remote") { vm.chooseRemote(true) }
                    Choice(!vm.arm3dRemote, "Touch parts") { vm.chooseRemote(false) }
                }
                Spacer(Modifier.height(8.dp))
                SectionTitle("Real arm")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Choice(!vm.arm3dLive, "Ghost") { vm.setLive(false) }
                    Choice(vm.arm3dLive, "Live") { vm.setLive(true) }
                }
                Spacer(Modifier.height(6.dp))
                if (vm.arm3dLive) {
                    Text(
                        "LIVE: the real arm follows the ghost while you drag.",
                        color = MaterialTheme.colorScheme.secondary,
                        fontWeight = FontWeight.SemiBold,
                    )
                } else {
                    Button(
                        onClick = { vm.askGoGhost() },
                        enabled = vm.canMove && vm.ghostSafe && !vm.taskRunning,
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Go to the ghost", fontSize = 16.sp) }
                }
                OutlinedButton(onClick = { js("iris.syncGhost()") }, modifier = Modifier.fillMaxWidth()) {
                    Text("Ghost back on the real arm")
                }
                Spacer(Modifier.height(4.dp))
                if (vm.ghostSafe) {
                    Text("Ghost pose is safe", color = GoodGreen, style = MaterialTheme.typography.bodySmall)
                } else {
                    Text("Not safe: ${vm.ghostProblem}", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                }

                Spacer(Modifier.height(10.dp))
                SectionTitle("Angles")
                Row(Modifier.fillMaxWidth()) {
                    Text("", Modifier.weight(1f))
                    Text("ghost", Modifier.width(52.dp), color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodySmall)
                    Text("real", Modifier.width(44.dp), color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                }
                JOINT_ROWS.forEach { (k, name) ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 1.dp)) {
                        Text("${k.uppercase()} $name", Modifier.weight(1f), color = onText, style = MaterialTheme.typography.bodySmall)
                        Text(
                            vm.ghost?.get(k)?.let { "%.0f°".format(it) } ?: "-",
                            Modifier.width(52.dp),
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            s?.joints?.get(k)?.let { "%.0f°".format(it) } ?: "-",
                            Modifier.width(44.dp),
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }

                Spacer(Modifier.height(10.dp))
                SectionTitle("Gripper")
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Button(onClick = { vm.gripper(true) }, enabled = vm.canMove && !vm.taskRunning) { Text("Open") }
                    FilledTonalButton(onClick = { vm.gripper(false) }, enabled = vm.canMove && !vm.taskRunning) { Text("Close") }
                }

                Spacer(Modifier.height(10.dp))
                SectionTitle("View")
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    listOf("iso" to "3D", "behind" to "Behind", "side" to "Side", "top" to "Top").forEach { (v, label) ->
                        OutlinedButton(onClick = { js("iris.view('$v')") }, contentPadding = PaddingValues(horizontal = 10.dp)) {
                            Text(label)
                        }
                    }
                }

                Spacer(Modifier.height(10.dp))
                SectionTitle("Touch")
                val help = if (vm.arm3dRemote) {
                    listOf(
                        "Put your left thumb anywhere on the left half: a stick appears under it",
                        "Left stick left / right: base turns (M5); up / down: shoulder (M4, 20 kg)",
                        "Right thumb anywhere on the right half: elbow up / down (M3), wrist left / right (M2)",
                        "Both thumbs work at the same time; the further you push, the faster it moves",
                        "Grip slider: gripper angle in degrees; Close / Open at its ends. Live: it relaxes 1° 2 s after closing, so the servo does not strain (M1)",
                        "A move that breaks a safety rule stops, and the reason shows at the top",
                    )
                } else {
                    listOf(
                        "1 finger on the column: turn the base (M5)",
                        "1 finger on the upper arm: shoulder (M4)",
                        "1 finger on the forearm: elbow (M3)",
                        "1 finger on the amber ball or the gripper: move the grip point, the other joints follow",
                        "2 fingers on the gripper: twist = wrist roll (M2), pinch = open / close (M1)",
                        "1 finger on empty space: turn the view; 2 fingers: zoom and move",
                    )
                }
                help.forEach { Hint("• $it") }
                if (!vm.connected) {
                    Spacer(Modifier.height(6.dp))
                    Hint("Not connected: the 3D arm is a simulation that moves exactly as the real arm would. Go and Live need the board.")
                }
            }
        }
        }
    }
}
