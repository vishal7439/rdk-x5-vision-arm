package com.irisrobonium.irisarm.ui

import androidx.activity.compose.BackHandler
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.irisrobonium.irisarm.IrisViewModel

enum class Page(val title: String, val icon: String) {
    LIVE("Live", "📷"),        // camera
    CONTROL("Control", "🕹"),  // joystick
    TASKS("Tasks", "🧩"),      // puzzle piece
    VOICE("Voice", "🎙"),      // microphone
    CONNECT("Connect", "🔌"),  // plug
}

/** Landscape layout: page rail on the left, top bar (status, Speak, Home, STOP), the page, a status line. */
@Composable
fun IrisApp(vm: IrisViewModel, onAskMic: () -> Unit) {
    var page by rememberSaveable { mutableStateOf(if (vm.address.isBlank()) Page.CONNECT else Page.LIVE) }
    if (vm.arm3dFull) {
        // the 3D remote on the whole screen; Back or "Exit full screen" returns
        BackHandler { vm.arm3dFull = false }
        Box(
            Modifier
                .fillMaxSize()
                .background(Color(0xFF0D1117))
                .safeDrawingPadding()
        ) { Arm3DPage(vm) }
        ConfirmDialog(vm)
        return
    }
    Row(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .safeDrawingPadding()
    ) {
        NavigationRail(containerColor = MaterialTheme.colorScheme.surface) {
            Spacer(Modifier.height(4.dp))
            Page.entries.forEach { p ->
                NavigationRailItem(
                    selected = page == p,
                    onClick = { page = p },
                    icon = { Text(p.icon, fontSize = 20.sp) },
                    label = { Text(p.title) },
                )
            }
        }
        Column(Modifier.weight(1f).fillMaxHeight().padding(8.dp)) {
            TopBar(vm, onAskMic)
            Spacer(Modifier.height(6.dp))
            Box(Modifier.weight(1f).fillMaxWidth()) {
                when (page) {
                    Page.LIVE -> LivePage(vm)
                    Page.CONTROL -> ControlPage(vm)
                    Page.TASKS -> TasksPage(vm)
                    Page.VOICE -> VoicePage(vm, onAskMic)
                    Page.CONNECT -> ConnectPage(vm)
                }
            }
            Text(
                vm.message,
                Modifier.fillMaxWidth().padding(top = 4.dp),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
    ConfirmDialog(vm)
}

@Composable
private fun TopBar(vm: IrisViewModel, onAskMic: () -> Unit) {
    val s = vm.state
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("IrisArm", fontWeight = FontWeight.Bold, fontSize = 20.sp, color = MaterialTheme.colorScheme.primary)
        val (dot, text) = when {
            !vm.connected -> Color.Gray to "not connected"
            s?.driver != true -> MaterialTheme.colorScheme.secondary to "connected, driver off"
            s?.status?.startsWith("released") == true -> MaterialTheme.colorScheme.secondary to "released"
            else -> GoodGreen to "ready"
        }
        Box(Modifier.size(10.dp).clip(CircleShape).background(dot))
        Text(text, style = MaterialTheme.typography.bodyMedium)
        if (vm.taskRunning) {
            Text(
                vm.taskStatus,
                Modifier.weight(1f),
                color = MaterialTheme.colorScheme.secondary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                style = MaterialTheme.typography.bodySmall,
            )
            TextButton(onClick = { vm.cancelTask() }) { Text("Cancel task") }
        } else {
            Spacer(Modifier.weight(1f))
        }
        SpeakButton(vm, onAskMic)
        OutlinedButton(onClick = { vm.home() }, enabled = vm.connected) { Text("Home") }
        Button(
            onClick = { vm.stop() },
            colors = ButtonDefaults.buttonColors(containerColor = StopRed, contentColor = Color.White),
            contentPadding = PaddingValues(horizontal = 22.dp, vertical = 10.dp),
        ) {
            Text("STOP", fontWeight = FontWeight.Bold, fontSize = 18.sp)
        }
    }
}

/** NIMO-style talk button: tap, speak within 5 seconds. Shows the mic level while it listens. */
@Composable
fun SpeakButton(vm: IrisViewModel, onAskMic: () -> Unit, big: Boolean = false) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Button(
            onClick = { if (vm.micPermission) vm.micTap() else onAskMic() },
            colors = ButtonDefaults.buttonColors(
                containerColor = if (vm.listening) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.primary,
                contentColor = if (vm.listening) MaterialTheme.colorScheme.onSecondary else MaterialTheme.colorScheme.onPrimary,
            ),
            shape = RoundedCornerShape(if (big) 40.dp else 20.dp),
            contentPadding = if (big) PaddingValues(horizontal = 40.dp, vertical = 22.dp) else ButtonDefaults.ContentPadding,
        ) {
            Text(
                if (vm.listening) "🎙 Listening..." else "🎙 Speak",
                fontSize = if (big) 22.sp else 15.sp,
                fontWeight = FontWeight.SemiBold,
            )
        }
        if (vm.listening) {
            LinearProgressIndicator(
                progress = { vm.micLevel },
                modifier = Modifier.width(if (big) 200.dp else 90.dp).padding(top = 2.dp),
            )
        }
    }
}

/** "Shall I ...?" — answered by voice (yes / no) or by tapping. */
@Composable
private fun ConfirmDialog(vm: IrisViewModel) {
    val p = vm.pending ?: return
    AlertDialog(
        onDismissRequest = { vm.cancelPending() },
        title = { Text(p.title) },
        text = {
            Text(if (p.byVoice) "Say yes or no, or tap a button. STOP always works." else p.detail)
        },
        confirmButton = { Button(onClick = { vm.confirmPending() }) { Text("Yes, do it") } },
        dismissButton = { TextButton(onClick = { vm.cancelPending() }) { Text("No") } },
    )
}

/** A rounded panel used by every page. */
@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(
        modifier
            .clip(RoundedCornerShape(14.dp))
            .background(MaterialTheme.colorScheme.surface)
            .padding(10.dp)
    ) { content() }
}

/** A small toggle button: filled when selected. */
@Composable
fun Choice(selected: Boolean, text: String, onClick: () -> Unit) {
    val pad = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
    if (selected) {
        Button(onClick = onClick, contentPadding = pad, modifier = Modifier.padding(start = 4.dp)) { Text(text) }
    } else {
        OutlinedButton(onClick = onClick, contentPadding = pad, modifier = Modifier.padding(start = 4.dp)) { Text(text) }
    }
}

@Composable
fun SectionTitle(text: String) {
    Text(text, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(bottom = 4.dp))
}

@Composable
fun Hint(text: String) {
    Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}
