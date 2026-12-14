package com.irisrobonium.irisarm.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.irisrobonium.irisarm.IrisViewModel
import com.irisrobonium.irisarm.tasks.Step
import com.irisrobonium.irisarm.tasks.Task

/** Common YOLO (COCO) objects for a desk, offered in "+ Pick" even when the camera doesn't see them now. */
private val COMMON_LABELS = listOf("bottle", "cup", "cell phone", "book", "sports ball", "scissors", "mouse", "remote", "apple", "orange", "banana")

/** Teach poses, build tasks from steps, run them N times. */
@Composable
fun TasksPage(vm: IrisViewModel) {
    Row(Modifier.fillMaxSize()) {
        Panel(Modifier.weight(0.4f).fillMaxHeight()) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                TeachCard(vm)
                Spacer(Modifier.height(12.dp))
                HorizontalDivider()
                Spacer(Modifier.height(8.dp))
                TaskList(vm)
            }
        }
        Spacer(Modifier.width(8.dp))
        Panel(Modifier.weight(0.6f).fillMaxHeight()) {
            val t = vm.tasks.firstOrNull { it.name == vm.selectedTask }
            if (t == null) Text("Make a task on the left.") else TaskEditor(vm, t)
        }
    }
}

@Composable
private fun TeachCard(vm: IrisViewModel) {
    var name by remember { mutableStateOf("") }
    val s = vm.state
    SectionTitle("Teach a pose")
    Hint("Move the arm (Control page or voice), name the position, save it on the board.")
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(
            value = name,
            onValueChange = { name = it.lowercase().replace(Regex("[^a-z0-9_ ]"), "") },
            label = { Text("Pose name") },
            placeholder = { Text("above_bin") },
            singleLine = true,
            modifier = Modifier.weight(1f),
        )
        Spacer(Modifier.width(8.dp))
        Button(onClick = { vm.teach(name); name = "" }, enabled = vm.connected && name.isNotBlank()) { Text("Save") }
    }
    if (s != null && s.poses.isNotEmpty()) {
        Spacer(Modifier.height(6.dp))
        Hint("Poses on the board (tap = go there, × = remove a taught pose):")
        s.poses.forEach { p ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { vm.pose(p) }, enabled = vm.canMove && !vm.taskRunning, modifier = Modifier.weight(1f)) {
                    Text(p.replace('_', ' '), Modifier.fillMaxWidth())
                }
                if (p !in setOf("home", "photo", "park")) {
                    TextButton(onClick = { vm.forgetPose(p) }) { Text("×") }
                }
            }
        }
    }
}

@Composable
private fun TaskList(vm: IrisViewModel) {
    var newName by remember { mutableStateOf("") }
    SectionTitle("Tasks")
    vm.tasks.forEach { t ->
        val sel = t.name == vm.selectedTask
        Row(
            Modifier
                .fillMaxWidth()
                .padding(vertical = 2.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(if (sel) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant)
                .clickable { vm.selectedTask = t.name }
                .padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(t.name.replace('_', ' '), Modifier.weight(1f), fontWeight = if (sel) FontWeight.Bold else FontWeight.Normal)
            Hint("${t.steps.size} steps")
        }
    }
    Spacer(Modifier.height(6.dp))
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(
            value = newName,
            onValueChange = { newName = it.lowercase().replace(Regex("[^a-z0-9_ ]"), "") },
            label = { Text("New task name") },
            singleLine = true,
            modifier = Modifier.weight(1f),
        )
        Spacer(Modifier.width(8.dp))
        OutlinedButton(onClick = { vm.newTask(newName); newName = "" }, enabled = newName.isNotBlank()) { Text("Add") }
    }
    Hint("Say \"run task <name> 3 times\" to start one by voice.")
}

@Composable
private fun TaskEditor(vm: IrisViewModel, t: Task) {
    var loops by remember { mutableIntStateOf(1) }
    Column(Modifier.fillMaxSize()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(t.name.replace('_', ' '), fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            TextButton(onClick = { vm.deleteTask(t.name) }, enabled = !vm.taskRunning) {
                Text("Delete task", color = MaterialTheme.colorScheme.error)
            }
        }
        // the steps
        LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            itemsIndexed(t.steps) { i, step ->
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(8.dp))
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                        .padding(start = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("${i + 1}.", Modifier.width(28.dp), fontWeight = FontWeight.SemiBold)
                    Text(step.describe(), Modifier.weight(1f))
                    TextButton(onClick = { vm.moveStep(t.name, i, -1) }, enabled = i > 0) { Text("▲") }
                    TextButton(onClick = { vm.moveStep(t.name, i, 1) }, enabled = i < t.steps.size - 1) { Text("▼") }
                    TextButton(onClick = { vm.removeStep(t.name, i) }) { Text("×") }
                }
            }
            if (t.steps.isEmpty()) item { Hint("No steps yet: add some below.") }
        }
        Spacer(Modifier.height(6.dp))
        AddStepBar(vm, t)
        Spacer(Modifier.height(8.dp))
        HorizontalDivider()
        // run
        Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Run ")
            listOf(1, 3, 5, 10).forEach { n -> Choice(loops == n, "${n}x") { loops = n } }
            Spacer(Modifier.weight(1f))
            if (vm.taskRunning) {
                Button(
                    onClick = { vm.cancelTask() },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
                ) { Text("Cancel") }
            } else {
                Button(onClick = { vm.runTask(t.name, loops) }, enabled = vm.canMove && t.steps.isNotEmpty()) {
                    Text("Run ${t.name.replace('_', ' ')}")
                }
            }
        }
        if (vm.taskStatus.isNotBlank()) Hint(vm.taskStatus)
    }
}

/** The "+ step" buttons. Pose and Pick open a list to choose from. */
@Composable
private fun AddStepBar(vm: IrisViewModel, t: Task) {
    val s = vm.state
    var poseMenu by remember { mutableStateOf(false) }
    var pickMenu by remember { mutableStateOf(false) }
    val pad = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box {
            OutlinedButton(onClick = { poseMenu = true }, contentPadding = pad) { Text("+ Pose") }
            DropdownMenu(expanded = poseMenu, onDismissRequest = { poseMenu = false }) {
                val poses = s?.poses ?: listOf("home")
                poses.forEach { p ->
                    DropdownMenuItem(text = { Text(p.replace('_', ' ')) }, onClick = {
                        vm.addStep(t.name, Step.Pose(p))
                        poseMenu = false
                    })
                }
            }
        }
        OutlinedButton(onClick = { vm.addStep(t.name, Step.Gripper(true)) }, contentPadding = pad) { Text("+ Open") }
        OutlinedButton(onClick = { vm.addStep(t.name, Step.Gripper(false)) }, contentPadding = pad) { Text("+ Close") }
        OutlinedButton(onClick = {
            vm.addStep(t.name, Step.GripWidth(s?.pick?.gripWidthMm ?: 25.0))
        }, contentPadding = pad) { Text("+ Grip %.0f mm".format(s?.pick?.gripWidthMm ?: 25.0)) }
        OutlinedButton(onClick = { vm.addStep(t.name, Step.Wait(0.5)) }, contentPadding = pad) { Text("+ Wait 0.5 s") }
        OutlinedButton(onClick = { vm.addStep(t.name, Step.Wait(2.0)) }, contentPadding = pad) { Text("+ Wait 2 s") }
        Box {
            Button(onClick = { pickMenu = true }, contentPadding = pad) { Text("+ Pick object") }
            DropdownMenu(expanded = pickMenu, onDismissRequest = { pickMenu = false }) {
                DropdownMenuItem(text = { Text("Nearest object (any kind)") }, onClick = {
                    vm.addStep(t.name, Step.Pick(""))
                    pickMenu = false
                })
                val seen = s?.detections?.map { it.label }?.distinct() ?: emptyList()
                (seen + COMMON_LABELS.filter { it !in seen }).forEach { label ->
                    DropdownMenuItem(
                        text = { Text(if (label in seen) "$label  (seen now)" else label) },
                        onClick = {
                            vm.addStep(t.name, Step.Pick(label))
                            pickMenu = false
                        },
                    )
                }
            }
        }
    }
}
