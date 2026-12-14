package com.irisrobonium.irisarm.tasks

import com.irisrobonium.irisarm.net.ArmApi
import com.irisrobonium.irisarm.net.ArmException
import com.irisrobonium.irisarm.net.ArmState
import com.irisrobonium.irisarm.net.Detection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONArray

/** YOLO (COCO) label names and the words people say for them. */
object Labels {
    private val spoken = mapOf(
        "phone" to "cell phone", "mobile" to "cell phone", "cellphone" to "cell phone",
        "ball" to "sports ball", "mug" to "cup", "glass" to "cup", "bottles" to "bottle",
        "cups" to "cup", "books" to "book", "remote control" to "remote", "teddy" to "teddy bear",
        "doughnut" to "donut", "laptop computer" to "laptop", "computer mouse" to "mouse",
    )

    /** The YOLO label for a spoken word or phrase ("phone" -> "cell phone"). */
    fun normalise(word: String): String {
        val w = word.trim().lowercase()
        return spoken[w] ?: w
    }

    /** True if the detection label is what was asked for (blank = anything). */
    fun matches(detLabel: String, wanted: String): Boolean {
        if (wanted.isBlank()) return true
        val d = detLabel.lowercase()
        val w = normalise(wanted)
        return d == w || d.split(" ").last() == w.split(" ").last()
    }

    /** Nearest object of that label that is not already in the bin, or null. */
    fun nearest(state: ArmState, wanted: String): Detection? =
        state.detections.filter { !it.inBin && matches(it.label, wanted) }.minByOrNull { it.distMm }
}

/** The task ended early for a normal reason (for example: nothing left to pick). */
class TaskEnded(message: String) : Exception(message)

/**
 * Runs a task from the phone. Board steps are grouped and sent together to /api/steps;
 * a Pick step finds the object in the latest camera data and calls /api/pick.
 * After each part it waits until the board's sequence runner is idle again.
 * Cancel the coroutine (and call ArmApi.cancelSequence) to stop.
 */
class TaskRunner(private val api: ArmApi) {

    suspend fun run(task: Task, loops: Int, progress: (String) -> Unit) {
        if (task.steps.isEmpty()) throw ArmException("Task \"${task.name}\" has no steps")
        for (loop in 1..loops) {
            var i = 0
            while (i < task.steps.size) {
                val step = task.steps[i]
                if (step is Step.Pick) {
                    progress("${task.name}: run $loop of $loops, step ${i + 1} of ${task.steps.size}")
                    pick(step)
                    i++
                    continue
                }
                val first = i
                val batch = JSONArray()
                while (i < task.steps.size && task.steps[i] !is Step.Pick) {
                    task.steps[i].toBoard()?.let { batch.put(it) }
                    i++
                }
                progress("${task.name}: run $loop of $loops, steps ${first + 1}-$i of ${task.steps.size}")
                withContext(Dispatchers.IO) { api.runSteps(task.name, batch) }
                awaitIdle()
            }
        }
    }

    private suspend fun pick(step: Step.Pick) {
        val state = withContext(Dispatchers.IO) { api.state() }
        val what = if (step.label.isBlank()) "object" else step.label
        val d = Labels.nearest(state, step.label) ?: throw TaskEnded("No $what left to pick")
        val p = state.pick
        withContext(Dispatchers.IO) { api.pick(d, p.gripWidthMm, p.gripZMm, p.hoverZMm) }
        awaitIdle()
    }

    /** Waits until the board's sequence runner has finished; throws its error if it stopped. */
    private suspend fun awaitIdle(timeoutMs: Long = 120_000) {
        val start = System.currentTimeMillis()
        delay(200)
        while (true) {
            val s = withContext(Dispatchers.IO) { api.state() }
            if (!s.sequence.running) {
                if (s.sequence.error.isNotBlank()) throw ArmException(s.sequence.error)
                return
            }
            if (System.currentTimeMillis() - start > timeoutMs) throw ArmException("the arm did not finish in time")
            delay(250)
        }
    }
}
