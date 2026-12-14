package com.irisrobonium.irisarm.ui

import android.annotation.SuppressLint
import android.view.ViewGroup
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.key
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.irisrobonium.irisarm.IrisViewModel
import com.irisrobonium.irisarm.net.ArmState
import com.irisrobonium.irisarm.net.Detection
import com.irisrobonium.irisarm.net.Tof

/** Camera with YOLO11 boxes and the ToF readings on top; objects and Pick on the right. */
@Composable
fun LivePage(vm: IrisViewModel) {
    Row(Modifier.fillMaxSize()) {
        CameraWithTof(vm, Modifier.weight(0.62f).fillMaxHeight())
        Spacer(Modifier.width(8.dp))
        Panel(Modifier.weight(0.38f).fillMaxHeight()) {
            val s = vm.state
            if (s == null) {
                Text("Connect to the board to see the arm.", Modifier.padding(8.dp))
            } else {
                ObjectsList(vm, s)
            }
        }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun CameraWithTof(vm: IrisViewModel, modifier: Modifier) {
    val url = vm.cameraUrl
    // No clip() here: a clipped WebView can stay black on some phones (same fix as the 3D page).
    Box(modifier.background(Color.Black)) {
        if (url == null) {
            Text(
                "The live camera with YOLO11 boxes shows here after you connect.\n" +
                    "On the board run:  bash stage2/11_ros2_vision.sh",
                color = Color.LightGray,
                modifier = Modifier.align(Alignment.Center).padding(16.dp),
            )
        } else {
            key(url, vm.cameraReload) {
                AndroidView(
                    factory = { ctx ->
                        WebView(ctx).apply {
                            // MATCH_PARENT matters: with the default (wrap content) the page sees a
                            // 0 px high window, and the board's camera page sizes its picture to 0.
                            layoutParams = ViewGroup.LayoutParams(
                                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT,
                            )
                            settings.javaScriptEnabled = true
                            settings.domStorageEnabled = true
                            settings.mediaPlaybackRequiresUserGesture = false
                            settings.loadWithOverviewMode = true
                            settings.useWideViewPort = true
                            settings.builtInZoomControls = true
                            settings.displayZoomControls = false
                            webViewClient = WebViewClient()
                            setBackgroundColor(android.graphics.Color.BLACK)
                            loadUrl(url)
                        }
                    },
                    modifier = Modifier.fillMaxSize(),
                    onRelease = { web ->
                        web.stopLoading()
                        web.destroy()
                    },
                )
            }
            TextButton(onClick = { vm.reloadCamera() }, modifier = Modifier.align(Alignment.TopEnd)) {
                Text("Reload")
            }
        }
        TofOverlay(vm.state?.tof, Modifier.align(Alignment.BottomStart).padding(10.dp))
        if (vm.heard.isNotBlank() || vm.listening) {
            Text(
                if (vm.listening) "Listening..." else "\"${vm.heard}\"",
                Modifier
                    .align(Alignment.TopStart)
                    .padding(10.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(Color(0xCC000000))
                    .padding(horizontal = 10.dp, vertical = 6.dp),
                color = Color.White,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

/**
 * Sensor fusion on the camera view: the VL53L0X on the gripper measures straight down, the camera
 * finds the object. Distance, the object's height, and the grab check after a lift.
 */
@Composable
private fun TofOverlay(tof: Tof?, modifier: Modifier) {
    Column(
        modifier
            .clip(RoundedCornerShape(12.dp))
            .background(Color(0xCC0D1117))
            .padding(horizontal = 12.dp, vertical = 8.dp)
    ) {
        Text("GRIPPER ToF", color = MaterialTheme.colorScheme.primary, fontSize = 11.sp, fontWeight = FontWeight.Bold)
        if (tof == null) {
            Text("not connected yet", color = Color.LightGray, fontSize = 13.sp)
            return@Column
        }
        val mm = tof.mm
        Text(
            if (tof.valid && mm != null) "%.0f mm".format(mm) else "out of range",
            color = Color.White,
            fontSize = 26.sp,
            fontWeight = FontWeight.Bold,
        )
        if (tof.valid && mm != null) {
            // 0 mm = full bar, 300 mm or more = empty: closer objects fill it
            LinearProgressIndicator(
                progress = { (1f - (mm / 300.0).toFloat()).coerceIn(0f, 1f) },
                modifier = Modifier.width(150.dp).padding(vertical = 4.dp),
            )
        }
        val h = tof.heightMm
        if (h != null && h > 3) {
            Text("object about %.0f mm tall".format(h), color = Color.White, fontSize = 13.sp)
        }
        when (tof.holding) {
            true -> Text("✔ holding the object", color = GoodGreen, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
            false -> Text("✖ grab missed", color = MaterialTheme.colorScheme.error, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
            null -> {}
        }
    }
}

@Composable
private fun ObjectsList(vm: IrisViewModel, s: ArmState) {
    val enabled = vm.canMove && !vm.taskRunning && !s.sequence.running
    Column(Modifier.fillMaxSize()) {
        SectionTitle("Objects the camera sees")
        if (!s.vision) {
            Hint("Camera not running. On the board:  bash stage2/11_ros2_vision.sh")
        }
        val free = s.detections.filter { !it.inBin }
        if (free.isNotEmpty()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Hint("${free.size} on the table")
                Spacer(Modifier.weight(1f))
                Button(
                    onClick = { vm.sortAll("") },
                    enabled = enabled,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.secondary,
                        contentColor = MaterialTheme.colorScheme.onSecondary,
                    ),
                ) { Text("Sort all into the bin") }
            }
        }
        Spacer(Modifier.height(4.dp))
        LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            items(s.detections) { d ->
                ObjectRow(d, s, enabled) { vm.askPick(d) }
            }
            if (s.detections.isEmpty() && s.vision) {
                item { Hint("Nothing seen yet. Put a bottle, cup or phone in front of the arm.") }
            }
        }
        HorizontalDivider()
        SequenceLine(vm, s)
    }
}

@Composable
private fun ObjectRow(d: Detection, s: ArmState, enabled: Boolean, onPick: () -> Unit) {
    val reachable = d.distMm in s.reachMinMm..s.reachMaxMm
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .padding(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text("${d.label}  ${(d.score * 100).toInt()}%", fontWeight = FontWeight.SemiBold)
            Hint("x %.0f  y %.0f mm  (%.0f mm away)".format(d.xMm, d.yMm, d.distMm))
        }
        when {
            d.inBin -> Hint("in bin")
            !reachable -> Text("out of reach", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
            else -> Button(
                onClick = onPick,
                enabled = enabled,
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
            ) { Text("Pick") }
        }
    }
}

/** While the board runs a pick or a task step: which step, and Cancel. */
@Composable
private fun SequenceLine(vm: IrisViewModel, s: ArmState) {
    val p = s.sequence
    Row(Modifier.fillMaxWidth().padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        val text = when {
            p.running -> "Running ${p.name}: step ${p.step} of ${p.steps}"
            p.error.isNotBlank() -> "Last run stopped: ${p.error}"
            else -> "Arm: ${if (s.driver) s.status else "driver not running"}"
        }
        Text(
            text,
            Modifier.weight(1f),
            style = MaterialTheme.typography.bodySmall,
            color = if (p.error.isNotBlank() && !p.running) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        if (p.running) OutlinedButton(onClick = { vm.cancelTask() }) { Text("Cancel") }
    }
}
