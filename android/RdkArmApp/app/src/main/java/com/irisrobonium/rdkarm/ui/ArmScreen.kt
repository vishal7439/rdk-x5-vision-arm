package com.irisrobonium.rdkarm.ui

import android.annotation.SuppressLint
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
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.irisrobonium.rdkarm.ArmApi
import com.irisrobonium.rdkarm.ArmState
import com.irisrobonium.rdkarm.ArmViewModel
import com.irisrobonium.rdkarm.Detection

/** Landscape layout: connection bar on top, camera on the left, controls on the right. */
@Composable
fun ArmScreen(vm: ArmViewModel) {
    Column(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .safeDrawingPadding()
            .padding(8.dp)
    ) {
        TopBar(vm)
        Spacer(Modifier.height(6.dp))
        Row(Modifier.fillMaxSize()) {
            CameraPanel(vm, Modifier.weight(0.56f).fillMaxHeight())
            Spacer(Modifier.width(8.dp))
            ControlPanel(vm, Modifier.weight(0.44f).fillMaxHeight())
        }
        PickDialog(vm)
    }
}

@Composable
private fun TopBar(vm: ArmViewModel) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(
            value = vm.address,
            onValueChange = { vm.address = it },
            label = { Text("Board IP") },
            placeholder = { Text("192.168.1.20") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            modifier = Modifier.width(200.dp),
        )
        Spacer(Modifier.width(8.dp))
        if (vm.connected) {
            OutlinedButton(onClick = { vm.disconnect() }) { Text("Disconnect") }
        } else {
            Button(onClick = { vm.connect() }) { Text("Connect") }
        }
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text(
                if (vm.connected) "Connected - ${vm.state?.robot ?: ""}" else "Not connected",
                color = if (vm.connected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error,
                fontWeight = FontWeight.SemiBold,
            )
            Text(
                vm.message,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        OutlinedButton(onClick = { vm.home() }, enabled = vm.connected) { Text("Home") }
        Spacer(Modifier.width(8.dp))
        Button(
            onClick = { vm.stop() },
            colors = ButtonDefaults.buttonColors(
                containerColor = MaterialTheme.colorScheme.error,
                contentColor = Color.White,
            ),
            shape = RoundedCornerShape(10.dp),
            modifier = Modifier.height(52.dp),
        ) {
            Text("STOP", fontWeight = FontWeight.Bold, fontSize = 18.sp)
        }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun CameraPanel(vm: ArmViewModel, modifier: Modifier) {
    val url = vm.cameraUrl
    Card(modifier, colors = CardDefaults.cardColors(containerColor = Color.Black)) {
        Box(Modifier.fillMaxSize()) {
            if (url == null) {
                Text(
                    "The live camera with YOLO boxes shows here after you connect.\n" +
                        "On the board run:  bash stage2/11_ros2_vision.sh",
                    color = Color.LightGray,
                    modifier = Modifier.align(Alignment.Center).padding(16.dp),
                )
            } else {
                key(url, vm.cameraReload) {
                    AndroidView(
                        factory = { ctx ->
                            WebView(ctx).apply {
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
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
                        // close the old stream on Reload or Disconnect, so only one runs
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
        }
    }
}

@Composable
private fun ControlPanel(vm: ArmViewModel, modifier: Modifier) {
    var tab by remember { mutableIntStateOf(0) }
    val s = vm.state
    Card(modifier) {
        Column(Modifier.fillMaxSize()) {
            TabRow(selectedTabIndex = tab) {
                listOf("Joints", "Poses", "Objects").forEachIndexed { i, title ->
                    Tab(selected = tab == i, onClick = { tab = i }, text = { Text(title) })
                }
            }
            Box(Modifier.weight(1f).fillMaxWidth().padding(10.dp)) {
                when {
                    s == null -> Text("Connect to the board to see the arm.", Modifier.align(Alignment.Center))
                    tab == 0 -> JointsTab(vm, s)
                    tab == 1 -> PosesTab(vm, s)
                    else -> ObjectsTab(vm, s)
                }
            }
            HorizontalDivider()
            StatusLine(s)
        }
    }
}

@Composable
private fun JointsTab(vm: ArmViewModel, s: ArmState) {
    val enabled = vm.connected && s.driver
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        for (name in ArmApi.JOINT_ORDER) {
            JointSlider(
                label = s.labels[name] ?: name.uppercase(),
                value = s.joints[name] ?: 0.0,
                range = s.limits[name] ?: (-90.0..90.0),
                enabled = enabled,
                onSet = { vm.setJoint(name, it) },
            )
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Button(onClick = { vm.gripper(true) }, enabled = enabled) { Text("Open gripper") }
            Spacer(Modifier.width(8.dp))
            OutlinedButton(onClick = { vm.gripper(false) }, enabled = enabled) { Text("Close gripper") }
        }
        val t = s.tcpMm
        if (t.size == 3) {
            Text(
                "Grip point: x %.0f  y %.0f  z %.0f mm".format(t[0], t[1], t[2]),
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (!s.driver) {
            Text(
                "arm_driver is not running. On the board run:  bash stage2/13_ros2_app.sh",
                color = MaterialTheme.colorScheme.error,
            )
        }
    }
}

@Composable
private fun JointSlider(
    label: String,
    value: Double,
    range: ClosedFloatingPointRange<Double>,
    enabled: Boolean,
    onSet: (Double) -> Unit,
) {
    var dragging by remember { mutableStateOf(false) }
    var local by remember { mutableFloatStateOf(value.toFloat()) }
    val lo = range.start.toFloat()
    val hi = range.endInclusive.toFloat()
    val shown = (if (dragging) local else value.toFloat()).coerceIn(lo, hi)
    Column(Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth()) {
            Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
            Text("%.0f°".format(shown), fontWeight = FontWeight.SemiBold)
        }
        Slider(
            value = shown,
            onValueChange = {
                dragging = true
                local = it
            },
            onValueChangeFinished = {
                dragging = false
                onSet(local.toDouble())
            },
            valueRange = lo..hi,
            enabled = enabled,
        )
    }
}

@Composable
private fun PosesTab(vm: ArmViewModel, s: ArmState) {
    val enabled = vm.connected && s.driver
    var loops by remember { mutableIntStateOf(1) }
    val p = s.sequence
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Text("Poses", fontWeight = FontWeight.SemiBold)
        Text(
            "Teach more with stage2/02_jog.py (key t) on the board.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(6.dp))
        s.poses.chunked(3).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { name ->
                    OutlinedButton(onClick = { vm.pose(name) }, enabled = enabled) { Text(name) }
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        Text("Pick and place", fontWeight = FontWeight.SemiBold)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Loops:")
            listOf(1, 3, 5).forEach { n ->
                TextButton(onClick = { loops = n }) {
                    Text(if (loops == n) "[ $n ]" else "$n", fontWeight = if (loops == n) FontWeight.Bold else FontWeight.Normal)
                }
            }
        }
        s.sequences.forEach { name ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(name, Modifier.weight(1f))
                Button(onClick = { vm.runSequence(name, loops) }, enabled = enabled && !p.running) { Text("Run") }
            }
        }
        if (p.running) {
            Text("Running ${p.name}: loop ${p.loop} of ${p.loops}, step ${p.step} of ${p.steps}")
            OutlinedButton(onClick = { vm.cancelSequence() }) { Text("Cancel") }
        } else if (p.error.isNotBlank()) {
            Text("Last run of ${p.name} stopped: ${p.error}", color = MaterialTheme.colorScheme.error)
        }
    }
}

@Composable
private fun ObjectsTab(vm: ArmViewModel, s: ArmState) {
    val enabled = vm.connected && s.driver
    Column(Modifier.fillMaxSize()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Hover %.0f mm".format(vm.hoverMm), Modifier.width(110.dp))
            Slider(
                value = vm.hoverMm,
                onValueChange = { vm.hoverMm = it },
                valueRange = 40f..100f,
                modifier = Modifier.weight(1f),
            )
        }
        GripSettings(vm, s)
        PickProgress(vm, s)
        if (!s.vision) {
            Text(
                "No detections. On the board run:  bash stage2/11_ros2_vision.sh",
                color = MaterialTheme.colorScheme.secondary,
            )
        }
        if (s.reachStatus.isNotBlank()) {
            Text(
                s.reachStatus,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        LazyColumn(Modifier.fillMaxSize()) {
            items(s.detections) { d ->
                DetectionRow(
                    d, s, enabled,
                    busy = s.sequence.running,
                    onPick = { vm.askPick(d) },
                ) { vm.hoverOver(d) }
            }
        }
    }
}

@Composable
private fun DetectionRow(
    d: Detection,
    s: ArmState,
    enabled: Boolean,
    busy: Boolean = false,
    onPick: () -> Unit = {},
    onGo: () -> Unit,
) {
    val inReach = d.distMm in s.reachMinMm..s.reachMaxMm
    Row(
        Modifier.fillMaxWidth().padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text("${d.label}  ${(d.score * 100).toInt()}%", fontWeight = FontWeight.SemiBold)
            Text(
                "x %.0f  y %.0f mm, %.0f mm from the base".format(d.xMm, d.yMm, d.distMm),
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (inReach) {
            Button(onClick = onGo, enabled = enabled) { Text("Go above") }
            Spacer(Modifier.width(6.dp))
            if (d.inBin) {
                Text("in bin", color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            } else {
                Button(
                    onClick = onPick,
                    enabled = enabled && !busy,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.secondary,
                        contentColor = MaterialTheme.colorScheme.onSecondary,
                    ),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                ) { Text("Pick") }
            }
        } else {
            Text("out of reach", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }
    }
}

/** Pick grip: a one-line summary, and the width and height sliders when opened. */
@Composable
private fun GripSettings(vm: ArmViewModel, s: ArmState) {
    var expanded by remember { mutableStateOf(false) }
    val p = s.pick
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            "Pick grip: %.0f mm wide, %.0f mm above the table".format(vm.gripWidthMm, vm.gripHeightMm),
            Modifier.weight(1f),
            style = MaterialTheme.typography.bodySmall,
        )
        TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "Done" else "Change") }
    }
    if (expanded) {
        MmSlider("Width", vm.gripWidthMm, p.widthMinMm.toFloat()..p.widthMaxMm.toFloat()) { vm.gripWidthMm = it }
        MmSlider("Height", vm.gripHeightMm, p.gripZMinMm.toFloat()..p.gripZMaxMm.toFloat()) { vm.gripHeightMm = it }
        Text(
            "Bin at x %.0f, y %.0f mm (config/pick_object.json on the board)".format(p.binXMm, p.binYMm),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun MmSlider(label: String, value: Float, range: ClosedFloatingPointRange<Float>, onChange: (Float) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("%s %.0f mm".format(label, value), Modifier.width(110.dp))
        Slider(
            value = value.coerceIn(range.start, range.endInclusive),
            onValueChange = onChange,
            valueRange = range,
            modifier = Modifier.weight(1f),
        )
    }
}

/** While a pick runs: which step, and Cancel. After a failed pick: the reason. */
@Composable
private fun PickProgress(vm: ArmViewModel, s: ArmState) {
    val p = s.sequence
    if (!p.name.startsWith("pick ")) return
    if (p.running) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "Picking the ${p.name.removePrefix("pick ")}: step ${p.step} of ${p.steps}",
                Modifier.weight(1f),
                color = MaterialTheme.colorScheme.secondary,
                fontWeight = FontWeight.SemiBold,
            )
            OutlinedButton(onClick = { vm.cancelSequence() }) { Text("Cancel") }
        }
    } else if (p.error.isNotBlank()) {
        Text(
            "Last pick stopped: ${p.error}",
            color = MaterialTheme.colorScheme.error,
            style = MaterialTheme.typography.bodySmall,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

/** Asks before the arm moves: what it will pick, where, and how. */
@Composable
private fun PickDialog(vm: ArmViewModel) {
    val d = vm.pendingPick ?: return
    AlertDialog(
        onDismissRequest = { vm.cancelPick() },
        title = { Text("Pick the ${d.label}?") },
        text = {
            Text(
                ("It is at x %.0f, y %.0f mm. The arm grips it %.0f mm wide, %.0f mm above the table, " +
                    "and drops it in the bin. Keep hands clear; STOP is at the top right.")
                    .format(d.xMm, d.yMm, vm.gripWidthMm, vm.gripHeightMm),
            )
        },
        confirmButton = { Button(onClick = { vm.confirmPick() }) { Text("Pick") } },
        dismissButton = { TextButton(onClick = { vm.cancelPick() }) { Text("Cancel") } },
    )
}

@Composable
private fun StatusLine(s: ArmState?) {
    val text = when {
        s == null -> "No data yet"
        !s.driver -> "Driver: not running"
        else -> "Driver: ${s.status}"
    }
    val bad = s != null && (s.status.startsWith("refused") || s.status.startsWith("stopped"))
    Text(
        text,
        Modifier.fillMaxWidth().padding(8.dp),
        color = if (bad) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
        style = MaterialTheme.typography.bodySmall,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
    )
}
