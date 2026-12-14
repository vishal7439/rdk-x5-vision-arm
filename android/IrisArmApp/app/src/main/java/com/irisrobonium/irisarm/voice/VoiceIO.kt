package com.irisrobonium.irisarm.voice

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap

/**
 * The phone's own speech recognizer and text-to-speech, NIMO style:
 * listen() opens a short window (5 s by default), speak() talks and can call back when done.
 * No AI model: what was heard goes to CommandParser. Every callback runs on the main thread.
 */
class VoiceIO(context: Context) {
    private val ctx = context.applicationContext
    private val main = Handler(Looper.getMainLooper())
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private val afterSpeech = ConcurrentHashMap<String, () -> Unit>()
    private var utterance = 0

    private var recognizer: SpeechRecognizer? = null
    private var pending: ((List<String>, String?) -> Unit)? = null
    private val windowEnd = Runnable { recognizer?.stopListening() }
    private val hardEnd = Runnable { deliver(emptyList(), "I didn't hear anything") }

    /** Speech speed, 0.5 .. 1.5. */
    var speechRate = 1.0f

    /** Called with true when the microphone opens and false when it closes. */
    var onListening: (Boolean) -> Unit = {}

    /** Microphone loudness while listening (for the little level bar). */
    var onLevel: (Float) -> Unit = {}

    init {
        tts = TextToSpeech(ctx) { status ->
            if (status == TextToSpeech.SUCCESS) {
                val t = tts
                if (t != null) {
                    val r = t.setLanguage(Locale("en", "IN"))
                    if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
                        t.setLanguage(Locale.US)
                    }
                    t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(utteranceId: String?) {}

                        override fun onDone(utteranceId: String?) {
                            done(utteranceId)
                        }

                        @Deprecated("Deprecated in Java")
                        override fun onError(utteranceId: String?) {
                            done(utteranceId)
                        }

                        override fun onError(utteranceId: String?, errorCode: Int) {
                            done(utteranceId)
                        }

                        override fun onStop(utteranceId: String?, interrupted: Boolean) {
                            afterSpeech.remove(utteranceId ?: "")
                        }
                    })
                    ttsReady = true
                }
            }
        }
    }

    val canListen: Boolean get() = SpeechRecognizer.isRecognitionAvailable(ctx)

    /** Says text (replacing anything still being said); then() runs when it has finished. */
    fun speak(text: String, then: (() -> Unit)? = null) {
        val t = tts
        if (t == null || !ttsReady) {
            if (then != null) main.post { then() }
            return
        }
        utterance += 1
        val id = "iris$utterance"
        if (then != null) afterSpeech[id] = then
        t.setSpeechRate(speechRate)
        t.speak(text, TextToSpeech.QUEUE_FLUSH, null, id)
    }

    fun stopSpeaking() {
        afterSpeech.clear()
        tts?.stop()
    }

    private fun done(id: String?) {
        val cb = afterSpeech.remove(id ?: return) ?: return
        main.post { cb() }
    }

    /**
     * Opens the microphone for windowMs. onHeard gets the recognizer's guesses (best first),
     * or an empty list and a reason ("I didn't catch that").
     */
    fun listen(windowMs: Long = 5000, onHeard: (List<String>, String?) -> Unit) {
        main.post {
            cancelListening()
            if (!SpeechRecognizer.isRecognitionAvailable(ctx)) {
                onHeard(emptyList(), "This phone has no speech recognizer")
                return@post
            }
            pending = onHeard
            val r = SpeechRecognizer.createSpeechRecognizer(ctx)
            recognizer = r
            r.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {
                    onListening(true)
                }

                override fun onBeginningOfSpeech() {}

                override fun onRmsChanged(rmsdB: Float) {
                    onLevel(rmsdB)
                }

                override fun onBufferReceived(buffer: ByteArray?) {}

                override fun onEndOfSpeech() {}

                override fun onError(error: Int) {
                    deliver(emptyList(), errorText(error))
                }

                override fun onResults(results: Bundle?) {
                    val list = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: arrayListOf()
                    deliver(list.filter { it.isNotBlank() }, if (list.isEmpty()) "I didn't catch that" else null)
                }

                override fun onPartialResults(partialResults: Bundle?) {}

                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN")
                putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
                putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.packageName)
            }
            r.startListening(intent)
            main.postDelayed(windowEnd, windowMs)
            main.postDelayed(hardEnd, windowMs + 4000)
        }
    }

    private fun deliver(heard: List<String>, problem: String?) {
        main.removeCallbacks(windowEnd)
        main.removeCallbacks(hardEnd)
        val cb = pending ?: return
        pending = null
        val r = recognizer
        recognizer = null
        main.post { r?.destroy() }
        onListening(false)
        cb(heard, problem)
    }

    /** Closes the microphone without delivering anything. */
    fun cancelListening() {
        main.removeCallbacks(windowEnd)
        main.removeCallbacks(hardEnd)
        pending = null
        val r = recognizer
        recognizer = null
        if (r != null) {
            r.cancel()
            r.destroy()
            onListening(false)
        }
    }

    fun shutdown() {
        cancelListening()
        afterSpeech.clear()
        tts?.stop()
        tts?.shutdown()
        tts = null
    }

    private fun errorText(code: Int): String = when (code) {
        SpeechRecognizer.ERROR_NO_MATCH -> "I didn't catch that"
        SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "I didn't hear anything"
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "The app needs the microphone permission"
        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
            "Speech needs internet, or the offline English speech pack on the phone"
        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "The speech recognizer is busy, try again"
        SpeechRecognizer.ERROR_AUDIO -> "Microphone problem"
        else -> "Speech error $code"
    }
}
