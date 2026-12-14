package com.irisrobonium.irisarm.voice

import com.irisrobonium.irisarm.tasks.Labels

/** Everything IrisArm understands. Pre-programmed: plain word matching, no AI model, works offline. */
sealed class VoiceCmd {
    object Stop : VoiceCmd()
    object Home : VoiceCmd()
    data class GoPose(val name: String) : VoiceCmd()
    data class Gripper(val open: Boolean) : VoiceCmd()

    /** label blank = the nearest object of any kind. */
    data class Pick(val label: String) : VoiceCmd()

    /** Pick every object (of this label, blank = all) one after another. */
    data class SortAll(val label: String) : VoiceCmd()
    data class RunTask(val name: String, val times: Int) : VoiceCmd()
    object CancelTask : VoiceCmd()

    /** Move one joint by deg (CAD degrees, + = the joint's + way). */
    data class Nudge(val joint: String, val deg: Double, val words: String) : VoiceCmd()
    data class Teach(val name: String) : VoiceCmd()
    object SayDistance : VoiceCmd()
    object SaySeen : VoiceCmd()
    object SayStatus : VoiceCmd()
    object SayHelp : VoiceCmd()
    object Yes : VoiceCmd()
    object No : VoiceCmd()

    /** Heard something, but it matched no command (or named a pose / task that does not exist). */
    data class Unknown(val heard: String, val hint: String = "") : VoiceCmd()

    /** True for commands that move the arm: these are confirmed first (by voice or by tapping). */
    val moves: Boolean
        get() = this is Home || this is GoPose || this is Gripper || this is Pick ||
            this is SortAll || this is RunTask || this is Nudge
}

/** The voice manual: what the Voice screen shows and what "help" reads out. */
object VoiceManual {
    val sections: List<Pair<String, List<String>>> = listOf(
        "Safety (never asks first)" to listOf(
            "stop  /  halt  /  freeze  -  releases every servo at once",
            "cancel task  -  stops a running task",
        ),
        "Arm (asks \"Shall I ...?\" first: say yes or no, or tap)" to listOf(
            "go home  /  park",
            "open the gripper  /  close the gripper",
            "go to pose <name>   e.g. \"go to pose above bin\"",
            "base left 20  /  base right  /  turn left 15 degrees",
            "shoulder up  /  shoulder down 10  /  elbow up  /  elbow down",
            "wrist left  /  wrist right 30",
        ),
        "Objects (uses the camera)" to listOf(
            "pick the bottle  /  pick up the phone  /  pick anything",
            "sort everything  /  sort all the cups",
            "what do you see",
        ),
        "Tasks" to listOf(
            "run task sort  /  run task sort 5 times  /  start wave 3 times",
            "save pose <name>   e.g. \"save pose above bin\"",
        ),
        "Sensor and status" to listOf(
            "how far  /  distance  -  reads the gripper ToF sensor",
            "status  /  are you ready",
            "help  /  what can I say",
        ),
    )

    const val SPOKEN = "You can say: stop, go home, open or close the gripper, pick the bottle, " +
        "sort everything, run task sort five times, base left twenty, shoulder up, " +
        "how far, what do you see, or status. I always ask before I move."
}

/**
 * Turns what the speech recognizer heard into a command.
 * poses / tasks: names that exist right now (so "go to pose X" can be checked).
 */
object CommandParser {
    private val YES = setOf("yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "go ahead", "do it", "correct", "please do")
    private val NO = setOf("no", "nope", "cancel", "don't", "do not", "stop it", "never mind", "not now", "wait")

    private val UNITS = mapOf(
        "zero" to 0, "one" to 1, "two" to 2, "to" to 2, "too" to 2, "three" to 3, "four" to 4, "for" to 4,
        "five" to 5, "six" to 6, "seven" to 7, "eight" to 8, "nine" to 9, "ten" to 10, "eleven" to 11,
        "twelve" to 12, "thirteen" to 13, "fourteen" to 14, "fifteen" to 15, "sixteen" to 16,
        "seventeen" to 17, "eighteen" to 18, "nineteen" to 19, "once" to 1, "twice" to 2, "thrice" to 3,
    )
    private val TENS = mapOf(
        "twenty" to 20, "thirty" to 30, "forty" to 40, "fifty" to 50, "sixty" to 60,
        "seventy" to 70, "eighty" to 80, "ninety" to 90,
    )

    fun clean(text: String): String =
        text.lowercase().replace(Regex("[^a-z0-9 ']"), " ").replace(Regex("\\s+"), " ").trim()

    /** Only yes / no (used while a "Shall I ...?" question is open). */
    fun yesNo(text: String): VoiceCmd? {
        val t = clean(text)
        if (t.isEmpty()) return null
        if (NO.any { t == it || t.startsWith("$it ") }) return VoiceCmd.No
        if (YES.any { t == it || t.startsWith("$it ") || t.endsWith(" $it") }) return VoiceCmd.Yes
        return null
    }

    /** First number in the text, as digits or words ("twenty five" = 25). */
    fun number(text: String): Int? {
        val words = clean(text).split(" ")
        for ((i, w) in words.withIndex()) {
            w.toIntOrNull()?.let { return it }
            TENS[w]?.let { tens ->
                val unit = words.getOrNull(i + 1)?.let { UNITS[it] }
                return if (unit != null && unit in 1..9) tens + unit else tens
            }
            if (w in UNITS && w !in setOf("to", "too", "for")) return UNITS[w]
        }
        return null
    }

    private fun has(t: String, vararg words: String): Boolean {
        val padded = " $t "
        return words.any { padded.contains(" $it ") }
    }

    /** Best match in names for the words after a key phrase ("go to pose above bin" -> "above_bin"). */
    private fun pickName(spoken: String, names: List<String>): String? {
        val s = spoken.trim().replace(" ", "_")
        if (s.isEmpty()) return null
        names.firstOrNull { it.equals(s, ignoreCase = true) }?.let { return it }
        names.firstOrNull { it.replace("_", " ").equals(spoken.trim(), ignoreCase = true) }?.let { return it }
        return names.firstOrNull { n ->
            val nn = n.lowercase().replace("_", " ")
            spoken.contains(nn) || nn.contains(spoken.trim())
        }
    }

    /** Object label in the text (blank = none named). */
    private fun labelIn(t: String, knownLabels: List<String>): String {
        val noise = setOf("pick", "up", "the", "a", "an", "and", "it", "put", "drop", "in", "into", "bin",
            "please", "grab", "take", "get", "one", "sort", "all", "every", "everything", "of", "them", "anything",
            "object", "objects", "thing", "things")
        // a label the camera sees right now wins ("cell phone" before "phone")
        for (l in knownLabels.sortedByDescending { it.length }) {
            if (has(t, l.lowercase())) return l
            if (has(t, l.lowercase().split(" ").last())) return l
        }
        val words = t.split(" ").filter { it.isNotBlank() && it !in noise }
        if (words.isEmpty()) return ""
        return Labels.normalise(words.joinToString(" "))
    }

    fun parse(text: String, poses: List<String>, tasks: List<String>, knownLabels: List<String>): VoiceCmd {
        val t = clean(text)
        if (t.isEmpty()) return VoiceCmd.Unknown(text)

        // 1. safety first: any "stop" stops the arm, whatever else was said
        if (has(t, "stop", "halt", "freeze", "emergency")) {
            return if (has(t, "task") && !has(t, "arm")) VoiceCmd.CancelTask else VoiceCmd.Stop
        }
        if (has(t, "cancel", "abort") && has(t, "task", "job", "sorting", "it")) return VoiceCmd.CancelTask

        // 2. questions (only when no action word is in the sentence: "sort all objects" is an action)
        val action = has(t, "pick", "take", "fetch", "get", "grab", "sort", "clear", "clean", "run", "start",
            "go", "move", "turn", "open", "close", "save", "lift", "lower", "raise")
        if (!action && (has(t, "help") || t.contains("what can i say") || t.contains("what can you do"))) return VoiceCmd.SayHelp
        if (!action && has(t, "far", "distance", "height", "tall", "high")) return VoiceCmd.SayDistance
        if (!action && (t.contains("what do you see") || t.contains("what can you see") ||
                t.contains("what is on the table") || t.contains("what's on the table") || has(t, "objects", "detect", "detected"))
        ) return VoiceCmd.SaySeen
        if (!action && (has(t, "status", "ready") || t.contains("how are you"))) return VoiceCmd.SayStatus

        // 3. teach a pose
        Regex("\\b(save|remember|teach|record) (this )?(pose|position) (as )?(.+)").find(t)?.let {
            val name = it.groupValues[5].trim().replace(" ", "_")
            return if (name.isBlank()) VoiceCmd.Unknown(text, "Say: save pose and a name") else VoiceCmd.Teach(name)
        }

        // 4. tasks
        Regex("\\b(run|start|do|repeat) (the )?(task |job )?(.+)").find(t)?.let { m ->
            var rest = m.groupValues[4]
            val times = number(rest) ?: 1
            rest = rest.replace(Regex("\\b(\\d+|once|twice|thrice|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty)\\b( times?)?"), " ")
                .replace(Regex("\\s+"), " ").trim()
            val name = pickName(rest, tasks)
                ?: return VoiceCmd.Unknown(text, "I don't have a task called \"$rest\"")
            return VoiceCmd.RunTask(name, times.coerceIn(1, 50))
        }

        // 5. sorting and picking (before the gripper words, so "grab the cup" picks the cup)
        if (has(t, "sort", "clear", "clean")) {
            return VoiceCmd.SortAll(labelIn(t, knownLabels))
        }
        if (has(t, "pick", "take", "fetch", "get") || (has(t, "grab") && t.split(" ").size > 1)) {
            if (has(t, "anything", "something", "nearest", "any")) return VoiceCmd.Pick("")
            return VoiceCmd.Pick(labelIn(t, knownLabels))
        }

        // 6. gripper
        if (has(t, "open", "release", "let go", "drop")) return VoiceCmd.Gripper(true)
        if (has(t, "close", "grip", "grab", "hold", "squeeze")) return VoiceCmd.Gripper(false)

        // 7. home, park and named poses
        if (has(t, "home")) return VoiceCmd.Home
        if (has(t, "park", "rest")) return VoiceCmd.GoPose("park")
        Regex("\\b(go to|move to|goto) (the )?(pose |position )?(.+)").find(t)?.let { m ->
            val spoken = m.groupValues[4].removeSuffix(" pose").removeSuffix(" position").trim()
            val name = pickName(spoken, poses)
                ?: return VoiceCmd.Unknown(text, "I don't know a pose called \"$spoken\"")
            return VoiceCmd.GoPose(name)
        }
        Regex("(.+) (pose|position)$").find(t)?.let { m ->
            pickName(m.groupValues[1], poses)?.let { return VoiceCmd.GoPose(it) }
        }

        // 8. joints by name
        val deg = (number(t) ?: 10).toDouble().coerceIn(1.0, 45.0)
        val up = has(t, "up", "raise", "lift")
        val down = has(t, "down", "lower")
        val left = has(t, "left", "anticlockwise", "counterclockwise")
        val right = has(t, "right", "clockwise") && !left
        when {
            has(t, "wrist") && (left || right) ->
                return VoiceCmd.Nudge("m2", if (right) deg else -deg, "roll the wrist ${if (right) "right" else "left"} ${deg.toInt()} degrees")
            has(t, "elbow", "forearm") && (up || down) ->
                return VoiceCmd.Nudge("m3", if (up) deg else -deg, "move the elbow ${if (up) "up" else "down"} ${deg.toInt()} degrees")
            has(t, "shoulder", "arm") && (up || down) ->
                return VoiceCmd.Nudge("m4", if (up) deg else -deg, "move the shoulder ${if (up) "up" else "down"} ${deg.toInt()} degrees")
            (has(t, "base", "turn", "rotate", "swing") || (left || right)) && (left || right) ->
                return VoiceCmd.Nudge("m5", if (left) deg else -deg, "turn the base ${if (left) "left" else "right"} ${deg.toInt()} degrees")
        }

        yesNo(t)?.let { return it }
        return VoiceCmd.Unknown(text)
    }
}
