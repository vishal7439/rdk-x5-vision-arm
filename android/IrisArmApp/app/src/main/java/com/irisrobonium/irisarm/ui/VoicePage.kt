package com.irisrobonium.irisarm.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.irisrobonium.irisarm.IrisViewModel
import com.irisrobonium.irisarm.voice.VoiceManual

/** Talk to the arm: big Speak button, what was heard and answered, and the full command manual. */
@Composable
fun VoicePage(vm: IrisViewModel, onAskMic: () -> Unit) {
    Row(Modifier.fillMaxSize()) {
        Panel(Modifier.weight(0.45f).fillMaxHeight()) {
            Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
                Spacer(Modifier.height(8.dp))
                SpeakButton(vm, onAskMic, big = true)
                Spacer(Modifier.height(6.dp))
                Hint(if (vm.micPermission) "Tap, then speak within 5 seconds." else "Tap once to allow the microphone.")
                Spacer(Modifier.height(10.dp))
                Text("You said", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                Text(
                    if (vm.heard.isBlank()) "-" else "\"${vm.heard}\"",
                    fontSize = 18.sp,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(6.dp))
                Text("IrisArm", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                Text(vm.reply, fontSize = 16.sp, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(horizontal = 8.dp))
                Spacer(Modifier.height(10.dp))
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                    Text("Voice speed", Modifier.width(96.dp), style = MaterialTheme.typography.bodySmall)
                    Slider(
                        value = vm.speechRate,
                        onValueChange = { vm.setRate(it) },
                        valueRange = 0.6f..1.4f,
                        modifier = Modifier.weight(1f),
                    )
                    OutlinedButton(onClick = { vm.testVoice() }) { Text("Test") }
                }
                Text("Conversation", Modifier.fillMaxWidth(), fontWeight = FontWeight.SemiBold)
                LazyColumn(Modifier.weight(1f).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    items(vm.log) { line ->
                        Text(
                            line,
                            style = MaterialTheme.typography.bodySmall,
                            color = if (line.startsWith("You:")) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            }
        }
        Spacer(Modifier.width(8.dp))
        Panel(Modifier.weight(0.55f).fillMaxHeight()) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                SectionTitle("Voice manual")
                Hint(
                    "Pre-programmed commands: the phone's own speech recognizer turns your voice into words and IrisArm " +
                        "matches them. No AI model, no internet needed if the phone has the offline English speech pack. " +
                        "Anything that moves the arm is confirmed first: say yes or no, or tap the button."
                )
                VoiceManual.sections.forEach { (title, lines) ->
                    Spacer(Modifier.height(10.dp))
                    Text(title, fontWeight = FontWeight.SemiBold)
                    lines.forEach { l ->
                        Text("• $l", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(start = 8.dp, top = 2.dp))
                    }
                }
            }
        }
    }
}
