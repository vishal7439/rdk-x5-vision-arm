package com.irisrobonium.irisarm.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.irisrobonium.irisarm.IrisViewModel
import com.irisrobonium.irisarm.net.ArmApi

/** Manual control: the 3D arm (new), or the sliders page as before. */
@Composable
fun ControlPage(vm: IrisViewModel) {
    var view3d by rememberSaveable { mutableStateOf(true) }
    if (view3d) {
        // the 3D view gets all the height; its Sliders button is on the view itself
        Arm3DPage(vm, onSliders = { view3d = false })
    } else {
        Column(Modifier.fillMaxSize()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Choice(false, "3D arm") { view3d = true }
                Choice(true, "Sliders") { view3d = false }
            }
            Spacer(Modifier.height(6.dp))
            Box(Modifier.weight(1f).fillMaxWidth()) { SlidersPage(vm) }
        }
    }
}

/** Every joint with - / + buttons and a slider, the gripper, and the poses. */
@Composable
private fun SlidersPage(vm: IrisViewModel) {
    val s = vm.state
    if (s == null) {
        Panel(Modifier.fillMaxSize()) { Text("Connect to the board first (Connect page).") }
        return
    }
    val enabled = vm.canMove && !vm.taskRunning
    Row(Modifier.fillMaxSize()) {
        Panel(Modifier.weight(0.6f).fillMaxHeight()) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    SectionTitle("Joints")
                    Spacer(Modifier.weight(1f))
                    Text("Step ", style = MaterialTheme.typography.bodySmall)
                    listOf(1f, 5f, 10f).forEach { st ->
                        Choice(vm.jogStep == st, "${st.toInt()}°") { vm.chooseJogStep(st) }
                    }
                }
                for (name in ArmApi.JOINT_ORDER) {
                    JointRow(
                        label = s.labels[name] ?: name.uppercase(),
                        value = s.joints[name] ?: 0.0,
                        range = s.limits[name] ?: (-90.0..90.0),
                        enabled = enabled,
                        onJog = { sign -> vm.jog(name, sign) },
                        onSet = { vm.setJoint(name, it) },
                    )
                }
                val t = s.tcpMm
                if (t.size == 3) Hint("Grip point: x %.0f  y %.0f  z %.0f mm".format(t[0], t[1], t[2]))
                if (!s.driver) {
                    Text("arm_driver is not running. On the board:  bash stage2/13_ros2_app.sh", color = MaterialTheme.colorScheme.error)
                }
            }
        }
        Spacer(Modifier.width(8.dp))
        Panel(Modifier.weight(0.4f).fillMaxHeight()) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                SectionTitle("Gripper")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = { vm.gripper(true) }, enabled = enabled) { Text("Open") }
                    FilledTonalButton(onClick = { vm.gripper(false) }, enabled = enabled) { Text("Close") }
                }
                Spacer(Modifier.height(14.dp))
                SectionTitle("Poses")
                Hint("Tap to go there. Save new ones on the Tasks page.")
                Spacer(Modifier.height(4.dp))
                s.poses.chunked(2).forEach { row ->
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(vertical = 2.dp)) {
                        row.forEach { p ->
                            OutlinedButton(onClick = { vm.pose(p) }, enabled = enabled) { Text(p.replace('_', ' ')) }
                        }
                    }
                }
                Spacer(Modifier.height(14.dp))
                SectionTitle("Board sequences")
                Hint("Sequence files in config/poses/ on the board.")
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    s.sequences.forEach { name ->
                        OutlinedButton(onClick = { vm.runBoardSequence(name) }, enabled = enabled) { Text(name) }
                    }
                }
            }
        }
    }
}

@Composable
private fun JointRow(
    label: String,
    value: Double,
    range: ClosedFloatingPointRange<Double>,
    enabled: Boolean,
    onJog: (Int) -> Unit,
    onSet: (Double) -> Unit,
) {
    var dragging by remember { mutableStateOf(false) }
    var local by remember { mutableFloatStateOf(value.toFloat()) }
    val lo = range.start.toFloat()
    val hi = range.endInclusive.toFloat()
    val shown = (if (dragging) local else value.toFloat()).coerceIn(lo, hi)
    Column(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
            OutlinedButton(onClick = { onJog(-1) }, enabled = enabled, contentPadding = PaddingValues(horizontal = 14.dp)) {
                Text("−", fontSize = 18.sp)
            }
            Text(
                "%.0f°".format(shown),
                Modifier.width(56.dp).padding(horizontal = 6.dp),
                fontWeight = FontWeight.SemiBold,
                fontSize = 16.sp,
            )
            OutlinedButton(onClick = { onJog(1) }, enabled = enabled, contentPadding = PaddingValues(horizontal = 14.dp)) {
                Text("+", fontSize = 18.sp)
            }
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
