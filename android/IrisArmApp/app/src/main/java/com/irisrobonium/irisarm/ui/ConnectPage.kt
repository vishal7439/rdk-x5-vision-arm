package com.irisrobonium.irisarm.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.irisrobonium.irisarm.IrisViewModel

/** Board address, what has to run on the board, and what the app needs from it. */
@Composable
fun ConnectPage(vm: IrisViewModel) {
    Row(Modifier.fillMaxSize()) {
        Panel(Modifier.weight(0.5f).fillMaxHeight()) {
            Column {
                SectionTitle("Board")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(
                        value = vm.address,
                        onValueChange = { vm.address = it },
                        label = { Text("RDK X5 IP address") },
                        placeholder = { Text("192.168.1.20") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                        modifier = Modifier.weight(1f),
                    )
                    Spacer(Modifier.width(8.dp))
                    if (vm.connected) {
                        OutlinedButton(onClick = { vm.disconnect() }) { Text("Disconnect") }
                    } else {
                        Button(onClick = { vm.connect() }) { Text("Connect") }
                    }
                }
                Spacer(Modifier.height(6.dp))
                Hint("Port 5001 is used unless you type one, e.g. 192.168.1.20:5001. Phone and board on the same Wi-Fi.")
                Spacer(Modifier.height(12.dp))
                val s = vm.state
                if (s != null) {
                    Text("Connected to ${s.robot}")
                    Hint("Arm driver: ${if (s.driver) s.status else "not running"}")
                    Hint("Camera and YOLO11: ${if (s.vision) "running" else "not running"}")
                    Hint("Gripper ToF sensor: ${if (s.tof != null) "running" else "not running yet"}")
                }
            }
        }
        Spacer(Modifier.width(8.dp))
        Panel(Modifier.weight(0.5f).fillMaxHeight()) {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                SectionTitle("On the board (RDK Studio terminal)")
                Hint("Arm driver + this app's bridge:")
                Code("cd ~/rdk-x5-vision-arm\nbash stage2/13_ros2_app.sh")
                Spacer(Modifier.height(8.dp))
                Hint("Camera with YOLO11 boxes, in a second terminal:")
                Code("bash stage2/11_ros2_vision.sh")
                Spacer(Modifier.height(8.dp))
                Hint("The board prints the address to type here (\"Android app: connect to ...\").")
                Spacer(Modifier.height(12.dp))
                SectionTitle("About")
                Hint("IrisArm 1.0, by Irisrobonium. Control, camera, ToF fusion, teach and tasks, and pre-programmed voice for the RDK X5 vision arm.")
            }
        }
    }
}

@Composable
private fun Code(text: String) {
    Text(text, fontFamily = FontFamily.Monospace, color = MaterialTheme.colorScheme.secondary)
}
