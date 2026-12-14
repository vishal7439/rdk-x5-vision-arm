package com.irisrobonium.irisarm.tasks

import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

/**
 * One step of a task. Pose, gripper, grip width and wait run on the board's sequence runner;
 * Pick is done by the phone: it finds the object in the camera and asks the board to pick it.
 */
sealed class Step {
    data class Pose(val name: String) : Step()
    data class Gripper(val open: Boolean) : Step()
    data class GripWidth(val mm: Double) : Step()
    data class Wait(val seconds: Double) : Step()

    /** Pick the nearest object with this label (blank = the nearest object of any kind) and drop it in the bin. */
    data class Pick(val label: String) : Step()

    /** What the step list shows. */
    fun describe(): String = when (this) {
        is Pose -> "Go to pose \"$name\""
        is Gripper -> if (open) "Open the gripper" else "Close the gripper"
        is GripWidth -> "Grip %.0f mm wide".format(mm)
        is Wait -> "Wait %.1f s".format(seconds)
        is Pick -> if (label.isBlank()) "Pick the nearest object, drop it in the bin" else "Pick a $label, drop it in the bin"
    }

    /** The board step (config/poses/NAME.json format), or null for a step the phone runs. */
    fun toBoard(): JSONObject? = when (this) {
        is Pose -> JSONObject().put("pose", name)
        is Gripper -> JSONObject().put("gripper", if (open) "open" else "close")
        is GripWidth -> JSONObject().put("grip_width_mm", mm)
        is Wait -> JSONObject().put("wait", seconds)
        is Pick -> null
    }

    fun toJson(): JSONObject = when (this) {
        is Pose -> JSONObject().put("type", "pose").put("name", name)
        is Gripper -> JSONObject().put("type", "gripper").put("open", open)
        is GripWidth -> JSONObject().put("type", "grip_width").put("mm", mm)
        is Wait -> JSONObject().put("type", "wait").put("s", seconds)
        is Pick -> JSONObject().put("type", "pick").put("label", label)
    }

    companion object {
        fun fromJson(o: JSONObject): Step? = when (o.optString("type")) {
            "pose" -> Pose(o.optString("name"))
            "gripper" -> Gripper(o.optBoolean("open"))
            "grip_width" -> GripWidth(o.optDouble("mm", 25.0))
            "wait" -> Wait(o.optDouble("s", 0.5))
            "pick" -> Pick(o.optString("label"))
            else -> null
        }
    }
}

/** A named job made of steps, run N times. */
data class Task(val name: String, val steps: List<Step>) {
    fun toJson(): JSONObject = JSONObject().put("name", name)
        .put("steps", JSONArray().apply { steps.forEach { put(it.toJson()) } })

    companion object {
        fun fromJson(o: JSONObject): Task {
            val a = o.optJSONArray("steps") ?: JSONArray()
            val steps = (0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let { Step.fromJson(it) } }
            return Task(o.optString("name", "task"), steps)
        }

        /** Two ready-made tasks so the list is never empty on the first start. */
        fun examples(): List<Task> = listOf(
            Task("sort", listOf(Step.Pose("home"), Step.Pick(""), Step.Pose("home"))),
            Task("wave", listOf(
                Step.Pose("home"), Step.Gripper(true), Step.Wait(0.3), Step.Gripper(false),
                Step.Wait(0.3), Step.Gripper(true), Step.Wait(0.3), Step.Gripper(false),
            )),
        )
    }
}

/** Tasks live on the phone (SharedPreferences, JSON), so they survive a restart. */
object TaskStore {
    private const val KEY = "tasks_json"

    fun load(prefs: SharedPreferences): List<Task> {
        val text = prefs.getString(KEY, null) ?: return Task.examples()
        return try {
            val a = JSONArray(text)
            (0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let { Task.fromJson(it) } }
        } catch (e: Exception) {
            Task.examples()
        }
    }

    fun save(prefs: SharedPreferences, tasks: List<Task>) {
        val a = JSONArray()
        tasks.forEach { a.put(it.toJson()) }
        prefs.edit().putString(KEY, a.toString()).apply()
    }
}
