package com.irisrobonium.irisarm.net

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.math.hypot

/** An error message from the board (or the network). */
class ArmException(message: String) : Exception(message)

/** One object YOLO sees, already turned into a table position by table_mapper. */
data class Detection(
    val label: String,
    val score: Double,
    val xMm: Double,
    val yMm: Double,
    val inBin: Boolean = false,
) {
    val distMm: Double get() = hypot(xMm, yMm)
}

/** Pick button settings from config/pick_object.json on the board (defaults if missing). */
data class PickInfo(
    val binXMm: Double = 240.0,
    val binYMm: Double = 120.0,
    val binRadiusMm: Double = 60.0,
    val gripWidthMm: Double = 25.0,
    val gripZMm: Double = 15.0,
    val hoverZMm: Double = 70.0,
    val widthMinMm: Double = 5.0,
    val widthMaxMm: Double = 60.0,
    val gripZMinMm: Double = 10.0,
    val gripZMaxMm: Double = 40.0,
)

data class SequenceProgress(
    val running: Boolean = false,
    val name: String = "",
    val loop: Int = 0,
    val loops: Int = 0,
    val step: Int = 0,
    val steps: Int = 0,
    val error: String = "",
)

/**
 * VL53L0X on the gripper, pointing down (board field "tof" in /api/state).
 * mm = distance from the sensor to whatever is under it; heightMm = how tall that object is
 * (the board subtracts it from the sensor's own height); holding = the last grab check after a lift.
 * Every field is null until the board sends it.
 */
data class Tof(
    val mm: Double? = null,
    val valid: Boolean = false,
    val heightMm: Double? = null,
    val holding: Boolean? = null,
)

/** Everything GET /api/state returns. Joint angles are CAD degrees. */
data class ArmState(
    val robot: String,
    val driver: Boolean,
    val joints: Map<String, Double>,
    val tcpMm: List<Double>,
    val status: String,
    val reachStatus: String,
    val limits: Map<String, ClosedFloatingPointRange<Double>>,
    val labels: Map<String, String>,
    val gripperOpen: Double,
    val gripperClosed: Double,
    val poses: List<String>,
    val sequences: List<String>,
    val sequence: SequenceProgress,
    val detections: List<Detection>,
    val vision: Boolean,
    val reachMinMm: Double,
    val reachMaxMm: Double,
    val cameraPort: Int,
    val pick: PickInfo = PickInfo(),
    /** null when the board has no ToF sensor running yet. */
    val tof: Tof? = null,
)

/**
 * Talks to the app_bridge node on the RDK X5 (rdk_arm package, port 5001), the same board API
 * as the RDK Arm app, plus /api/teach, /api/steps and the "tof" field for IrisArm.
 * Address is "192.168.1.20" or "192.168.1.20:5001". Call from a background thread.
 */
class ArmApi(address: String) {
    val host: String
    val port: Int

    init {
        val clean = address.trim().removePrefix("http://").removePrefix("https://").trimEnd('/')
        val parts = clean.split(":")
        host = parts[0].trim()
        port = parts.getOrNull(1)?.trim()?.toIntOrNull() ?: DEFAULT_PORT
        require(host.isNotBlank()) { "Type the board's IP address first" }
    }

    private val base: String get() = "http://$host:$port"

    /** The camera page itself. Port 8000 on its own is only TROS's start page with a "Web Display" link. */
    fun cameraUrl(cameraPort: Int): String = "http://$host:$cameraPort/TogetheROS/"

    fun state(): ArmState = parseState(request("GET", "/api/state", null))

    fun setJoints(values: Map<String, Double>) {
        val body = JSONObject()
        values.forEach { (k, v) -> body.put(k, v) }
        post("/api/joints", body)
    }

    fun gripper(open: Boolean) {
        post("/api/gripper", JSONObject().put("action", if (open) "open" else "close"))
    }

    fun home() {
        post("/api/home")
    }

    fun stop() {
        post("/api/stop")
    }

    fun pose(name: String) {
        post("/api/pose", JSONObject().put("name", name))
    }

    fun runSequence(name: String, loops: Int) {
        post("/api/sequence", JSONObject().put("name", name).put("loops", loops))
    }

    fun cancelSequence() {
        post("/api/sequence/cancel")
    }

    /** Save the arm's current joint angles as a named pose on the board (config/poses/taught.json). */
    fun teach(name: String) {
        post("/api/teach", JSONObject().put("name", name))
    }

    /** Remove a taught pose from the board. */
    fun forgetPose(name: String) {
        post("/api/teach/delete", JSONObject().put("name", name))
    }

    /**
     * Run steps on the board's sequence runner (the same steps as config/poses/NAME.json:
     * pose, gripper, gripper_deg, grip_width_mm, wait, xyz). Returns at once; watch state().sequence.
     */
    fun runSteps(name: String, steps: JSONArray, loops: Int = 1) {
        post("/api/steps", JSONObject().put("name", name).put("steps", steps).put("loops", loops))
    }

    fun goTo(xMm: Double, yMm: Double, zMm: Double) {
        post("/api/goto", JSONObject().put("x_mm", xMm).put("y_mm", yMm).put("z_mm", zMm))
    }

    /**
     * Pick the object and drop it in the bin. The board checks the whole pick first and
     * refuses with the reason (ArmException) if any part is unsafe. Returns its message.
     */
    fun pick(d: Detection, widthMm: Double, gripZMm: Double, hoverMm: Double): String {
        val body = JSONObject()
            .put("x_mm", d.xMm).put("y_mm", d.yMm).put("label", d.label)
            .put("grip_width_mm", widthMm).put("grip_z_mm", gripZMm).put("hover_z_mm", hoverMm)
        // planning can take a few seconds on the board when the object is near the base
        val res = request("POST", "/api/pick", body, readTimeoutMs = 20000)
        return res.optString("message", "Picking the ${d.label}")
    }

    private fun post(path: String, body: JSONObject = JSONObject()): JSONObject = request("POST", path, body)

    private fun request(method: String, path: String, body: JSONObject?, readTimeoutMs: Int = 4000): JSONObject {
        val conn = URL(base + path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = 2500
            conn.readTimeout = readTimeoutMs
            if (body != null) {
                val bytes = body.toString().toByteArray()
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.setFixedLengthStreamingMode(bytes.size)
                conn.outputStream.use { it.write(bytes) }
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader()?.use { it.readText() } ?: ""
            val json = if (text.isBlank()) JSONObject() else JSONObject(text)
            if (code !in 200..299 || !json.optBoolean("ok", true)) {
                throw ArmException(json.optString("error", json.optString("message", "HTTP $code")))
            }
            return json
        } finally {
            conn.disconnect()
        }
    }

    companion object {
        const val DEFAULT_PORT = 5001

        /** Base to gripper, the order the sliders are shown in. */
        val JOINT_ORDER = listOf("m5", "m4", "m3", "m2", "m1")

        fun parseState(o: JSONObject): ArmState {
            val joints = mutableMapOf<String, Double>()
            o.optJSONObject("joints")?.let { j ->
                j.keys().forEach { k -> joints[k] = j.optDouble(k) }
            }
            val tcp = mutableListOf<Double>()
            o.optJSONArray("tcp_mm")?.let { a ->
                for (i in 0 until a.length()) tcp.add(a.optDouble(i))
            }
            val limits = mutableMapOf<String, ClosedFloatingPointRange<Double>>()
            o.optJSONObject("limits")?.let { l ->
                l.keys().forEach { k ->
                    val a = l.optJSONArray(k)
                    if (a != null && a.length() == 2) limits[k] = a.optDouble(0)..a.optDouble(1)
                }
            }
            val labels = mutableMapOf<String, String>()
            o.optJSONObject("labels")?.let { l ->
                l.keys().forEach { k -> labels[k] = l.optString(k) }
            }
            val detections = mutableListOf<Detection>()
            o.optJSONArray("targets")?.let { a ->
                for (i in 0 until a.length()) {
                    val t = a.optJSONObject(i) ?: continue
                    detections.add(Detection(t.optString("class"), t.optDouble("score"),
                        t.optDouble("x_mm"), t.optDouble("y_mm"), t.optBoolean("in_bin")))
                }
            }
            val g = o.optJSONObject("gripper")
            val s = o.optJSONObject("sequence")
            val reach = o.optJSONArray("reach_mm")
            return ArmState(
                robot = o.optString("robot", "RDK X5 Arm"),
                driver = o.optBoolean("driver"),
                joints = joints,
                tcpMm = tcp,
                status = o.optString("status"),
                reachStatus = o.optString("reach_status"),
                limits = limits,
                labels = labels,
                gripperOpen = g?.optDouble("open", 30.0) ?: 30.0,
                gripperClosed = g?.optDouble("closed", 0.0) ?: 0.0,
                poses = strings(o.optJSONArray("poses")),
                sequences = strings(o.optJSONArray("sequences")),
                sequence = if (s == null) SequenceProgress() else SequenceProgress(
                    running = s.optBoolean("running"),
                    name = s.optString("name"),
                    loop = s.optInt("loop"),
                    loops = s.optInt("loops"),
                    step = s.optInt("step"),
                    steps = s.optInt("steps"),
                    error = s.optString("error"),
                ),
                detections = detections,
                vision = o.optBoolean("vision"),
                reachMinMm = reach?.optDouble(0) ?: 180.0,
                reachMaxMm = reach?.optDouble(1) ?: 285.0,
                cameraPort = o.optInt("camera_port", 8000),
                pick = parsePick(o.optJSONObject("pick")),
                tof = parseTof(o.optJSONObject("tof")),
            )
        }

        private fun parseTof(t: JSONObject?): Tof? {
            if (t == null) return null
            fun num(key: String): Double? = if (t.has(key) && !t.isNull(key)) t.optDouble(key) else null
            val holding = if (t.has("holding") && !t.isNull("holding")) t.optBoolean("holding") else null
            return Tof(mm = num("mm"), valid = t.optBoolean("ok", false), heightMm = num("object_height_mm"), holding = holding)
        }

        private fun parsePick(p: JSONObject?): PickInfo {
            val d = PickInfo()
            if (p == null) return d
            val bin = p.optJSONArray("bin_xyz_mm")
            val wr = p.optJSONArray("width_range_mm")
            val zr = p.optJSONArray("grip_z_range_mm")
            return PickInfo(
                binXMm = bin?.optDouble(0, d.binXMm) ?: d.binXMm,
                binYMm = bin?.optDouble(1, d.binYMm) ?: d.binYMm,
                binRadiusMm = p.optDouble("bin_radius_mm", d.binRadiusMm),
                gripWidthMm = p.optDouble("grip_width_mm", d.gripWidthMm),
                gripZMm = p.optDouble("grip_z_mm", d.gripZMm),
                hoverZMm = p.optDouble("hover_z_mm", d.hoverZMm),
                widthMinMm = wr?.optDouble(0, d.widthMinMm) ?: d.widthMinMm,
                widthMaxMm = wr?.optDouble(1, d.widthMaxMm) ?: d.widthMaxMm,
                gripZMinMm = zr?.optDouble(0, d.gripZMinMm) ?: d.gripZMinMm,
                gripZMaxMm = zr?.optDouble(1, d.gripZMaxMm) ?: d.gripZMaxMm,
            )
        }

        private fun strings(a: JSONArray?): List<String> =
            if (a == null) emptyList() else (0 until a.length()).map { a.optString(it) }
    }
}
