def generate(write_file):
    write_file("app/src/main/java/com/lumina/aicamera/editor/SubjectBokehEngine.kt", r"""
package com.lumina.aicamera.editor

import android.graphics.Bitmap
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.segmentation.subject.SubjectSegmentation
import com.google.mlkit.vision.segmentation.subject.SubjectSegmenterOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext
import kotlin.math.max
import kotlin.math.roundToInt

data class SubjectMaskData(
    val width: Int,
    val height: Int,
    val confidence: FloatArray,
    val subjectCoverage: Float
) {
    val hasValidSubject: Boolean get() = subjectCoverage in 0.025f..0.90f
}

object SubjectBokehEngine {
    private val segmenter by lazy {
        SubjectSegmentation.getClient(
            SubjectSegmenterOptions.Builder().enableForegroundConfidenceMask().build()
        )
    }

    suspend fun detectSubjectMask(source: Bitmap): SubjectMaskData? = withContext(Dispatchers.Default) {
        try {
            val maxDim = 768
            val longest = max(source.width, source.height)
            val inputBmp = if (longest > maxDim) {
                val s = maxDim.toFloat() / longest.toFloat()
                Bitmap.createScaledBitmap(source, max(1, (source.width * s).roundToInt()), max(1, (source.height * s).roundToInt()), true)
            } else source

            val result = segmenter.process(InputImage.fromBitmap(inputBmp, 0)).await()
            val maskBuffer = result.foregroundConfidenceMask
            val w = inputBmp.width; val h = inputBmp.height
            if (inputBmp !== source) inputBmp.recycle()
            if (maskBuffer == null) return@withContext null

            maskBuffer.rewind()
            val total = w * h
            val raw = FloatArray(total)
            var subjectCount = 0
            for (i in 0 until total) {
                val v = if (maskBuffer.hasRemaining()) maskBuffer.get().coerceIn(0f, 1f) else 0f
                val t = ((v - 0.28f) / 0.44f).coerceIn(0f, 1f)
                val shaped = t * t * (3f - 2f * t)
                raw[i] = shaped
                if (shaped > 0.5f) subjectCount++
            }
            SubjectMaskData(w, h, boxBlurFloat(raw, w, h, 3), subjectCount.toFloat() / total.toFloat())
        } catch (_: Exception) { null }
    }

    fun applyDslrBokeh(source: Bitmap, mask: SubjectMaskData, bokehStrength: Float): Bitmap {
        val strength = bokehStrength.coerceIn(0f, 1f)
        if (strength <= 0.01f || !mask.hasValidSubject) return source
        val w = source.width; val h = source.height
        val pixels = IntArray(w * h).also { source.getPixels(it, 0, w, 0, 0, w, h) }

        val ds = if (max(w, h) > 1000) 4 else 2
        val bw = max(1, w / ds); val bh = max(1, h / ds)
        val smallBmp = Bitmap.createScaledBitmap(source, bw, bh, true)
        val smallPx = IntArray(bw * bh).also { smallBmp.getPixels(it, 0, bw, 0, 0, bw, bh) }
        smallBmp.recycle()

        val rad = max(2, (strength * (max(bw, bh) * 0.032f)).roundToInt().coerceAtMost(24))
        val blurred = boxBlurArgb(boxBlurArgb(smallPx, bw, bh, rad), bw, bh, rad)
        val blurredSmall = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888).apply { setPixels(blurred, 0, bw, 0, 0, bw, bh) }
        val blurredFull = Bitmap.createScaledBitmap(blurredSmall, w, h, true)
        blurredSmall.recycle()
        val bgPixels = IntArray(w * h).also { blurredFull.getPixels(it, 0, w, 0, 0, w, h) }
        blurredFull.recycle()

        val out = IntArray(w * h)
        val mw = mask.width; val mh = mask.height; val mConf = mask.confidence
        val bgDim = 1f - 0.09f * strength; val fgLift = 1f + 0.045f * strength

        for (y in 0 until h) {
            val mRow = ((y.toLong() * mh) / h).toInt().coerceIn(0, mh - 1) * mw
            val row = y * w
            for (x in 0 until w) {
                val alpha = mConf[mRow + ((x.toLong() * mw) / w).toInt().coerceIn(0, mw - 1)]
                val idx = row + x; val fg = pixels[idx]; val bg = bgPixels[idx]
                val bR0 = ((bg shr 16) and 0xFF).toFloat(); val bG0 = ((bg shr 8) and 0xFF).toFloat(); val bB0 = (bg and 0xFF).toFloat()
                val bgLum = (0.299f * bR0 + 0.587f * bG0 + 0.114f * bB0) / 255f
                val boost = if (bgLum > 0.72f) 1f + 0.08f * strength else bgDim
                val inv = 1f - alpha
                val r = (((fg shr 16) and 0xFF) * fgLift * alpha + bR0 * boost * inv).roundToInt().coerceIn(0, 255)
                val g = (((fg shr 8) and 0xFF) * fgLift * alpha + bG0 * boost * inv).roundToInt().coerceIn(0, 255)
                val b = ((fg and 0xFF) * fgLift * alpha + bB0 * boost * inv).roundToInt().coerceIn(0, 255)
                out[idx] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
            }
        }
        return Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).apply { setPixels(out, 0, w, 0, 0, w, h) }
    }

    private fun boxBlurFloat(src: FloatArray, w: Int, h: Int, rad: Int): FloatArray {
        val tmp = FloatArray(w * h); val dst = FloatArray(w * h); val win = (rad * 2 + 1).toFloat()
        for (y in 0 until h) {
            val row = y * w; var s = 0f
            for (k in -rad..rad) s += src[row + k.coerceIn(0, w - 1)]
            for (x in 0 until w) { tmp[row + x] = s / win; s += src[row + (x + rad + 1).coerceIn(0, w - 1)] - src[row + (x - rad).coerceIn(0, w - 1)] }
        }
        for (x in 0 until w) {
            var s = 0f
            for (k in -rad..rad) s += tmp[k.coerceIn(0, h - 1) * w + x]
            for (y in 0 until h) { dst[y * w + x] = s / win; s += tmp[(y + rad + 1).coerceIn(0, h - 1) * w + x] - tmp[(y - rad).coerceIn(0, h - 1) * w + x] }
        }
        return dst
    }

    private fun boxBlurArgb(src: IntArray, w: Int, h: Int, rad: Int): IntArray {
        val tmp = IntArray(w * h); val dst = IntArray(w * h); val win = rad * 2 + 1
        for (y in 0 until h) {
            val row = y * w; var rs = 0; var gs = 0; var bs = 0
            for (k in -rad..rad) { val p = src[row + k.coerceIn(0, w - 1)]; rs += (p shr 16) and 0xFF; gs += (p shr 8) and 0xFF; bs += p and 0xFF }
            for (x in 0 until w) {
                tmp[row + x] = (0xFF shl 24) or ((rs / win) shl 16) or ((gs / win) shl 8) or (bs / win)
                val pR = src[row + (x - rad).coerceIn(0, w - 1)]; val pA = src[row + (x + rad + 1).coerceIn(0, w - 1)]
                rs += ((pA shr 16) and 0xFF) - ((pR shr 16) and 0xFF); gs += ((pA shr 8) and 0xFF) - ((pR shr 8) and 0xFF); bs += (pA and 0xFF) - (pR and 0xFF)
            }
        }
        for (x in 0 until w) {
            var rs = 0; var gs = 0; var bs = 0
            for (k in -rad..rad) { val p = tmp[k.coerceIn(0, h - 1) * w + x]; rs += (p shr 16) and 0xFF; gs += (p shr 8) and 0xFF; bs += p and 0xFF }
            for (y in 0 until h) {
                dst[y * w + x] = (0xFF shl 24) or ((rs / win) shl 16) or ((gs / win) shl 8) or (bs / win)
                val pR = tmp[(y - rad).coerceIn(0, h - 1) * w + x]; val pA = tmp[(y + rad + 1).coerceIn(0, h - 1) * w + x]
                rs += ((pA shr 16) and 0xFF) - ((pR shr 16) and 0xFF); gs += ((pA shr 8) and 0xFF) - ((pR shr 8) and 0xFF); bs += (pA and 0xFF) - (pR and 0xFF)
            }
        }
        return dst
    }
}
""")

    write_file("app/src/main/java/com/lumina/aicamera/editor/ProLook.kt", r"""
package com.lumina.aicamera.editor

import androidx.compose.ui.graphics.Color

enum class ProLook(
    val title: String, val swatchColor: Color, val blackAnchor: Float, val curveContrast: Float,
    val shadowAnchor: Float, val highlightRoll: Float, val clarity: Float, val sharpen: Float,
    val vibrance: Float, val warmth: Float, val tint: Float,
    val shadowTintR: Float, val shadowTintG: Float, val shadowTintB: Float,
    val highTintR: Float, val highTintG: Float, val highTintB: Float,
    val vignette: Float, val monochrome: Boolean = false
) {
    DSLR_PRO("DSLR Pro", Color(0xFFF5C451), 0.85f, 0.24f, -0.04f, 0.16f, 0.34f, 0.42f, 0.22f, 0.03f, 0.0f, 0.0f, 0.005f, 0.015f, 0.012f, 0.006f, -0.006f, 0.14f),
    KODAK_2383("Kodak 2383", Color(0xFFE08E45), 0.90f, 0.32f, -0.06f, 0.22f, 0.28f, 0.32f, 0.24f, 0.08f, 0.01f, -0.045f, 0.015f, 0.055f, 0.065f, 0.028f, -0.045f, 0.24f),
    FUJI_FILM("Fuji Film", Color(0xFF4CA982), 0.82f, 0.26f, -0.03f, 0.20f, 0.26f, 0.36f, 0.20f, -0.02f, -0.025f, -0.025f, 0.022f, 0.028f, 0.020f, 0.018f, -0.012f, 0.16f),
    GOLDEN_HOUR("Golden Hour", Color(0xFFFFA94D), 0.80f, 0.24f, -0.03f, 0.24f, 0.28f, 0.32f, 0.28f, 0.16f, 0.025f, 0.015f, -0.005f, 0.030f, 0.085f, 0.040f, -0.060f, 0.22f),
    MOODY_DARK("Moody Dark", Color(0xFF5C6B8A), 1.0f, 0.42f, -0.10f, 0.26f, 0.42f, 0.38f, -0.12f, -0.04f, 0.0f, -0.025f, -0.005f, 0.040f, 0.032f, 0.016f, -0.018f, 0.36f),
    LEICA_BW("Leica B&W", Color(0xFFB8BDC7), 0.95f, 0.44f, -0.08f, 0.20f, 0.44f, 0.48f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.32f, true)
}
""")

    write_file("app/src/main/java/com/lumina/aicamera/editor/ProPhotoEditor.kt", r"""
package com.lumina.aicamera.editor

import android.graphics.Bitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlin.math.*

object ProPhotoEditor {
    suspend fun process(
        source: Bitmap, look: ProLook, strength: Float,
        subjectMask: SubjectMaskData? = null, bokehEnabled: Boolean = false, bokehStrength: Float = 0.55f
    ): Bitmap = withContext(Dispatchers.Default) {
        val working = if (bokehEnabled && subjectMask != null && subjectMask.hasValidSubject && bokehStrength > 0.01f) {
            SubjectBokehEngine.applyDslrBokeh(source, subjectMask, bokehStrength)
        } else source

        val eff = strength.coerceIn(0f, 1f)
        if (eff <= 0.005f) return@withContext if (working !== source) working else source.copy(Bitmap.Config.ARGB_8888, false)

        val w = working.width; val h = working.height; val total = w * h
        val pixels = IntArray(total).also { working.getPixels(it, 0, w, 0, 0, w, h) }
        if (working !== source) working.recycle()

        val lum = FloatArray(total); val hist = IntArray(256)
        for (i in 0 until total) {
            val p = pixels[i]
            val y = (0.299f * ((p shr 16) and 0xFF) + 0.587f * ((p shr 8) and 0xFF) + 0.114f * (p and 0xFF)) / 255f
            lum[i] = y; hist[(y * 255f).roundToInt().coerceIn(0, 255)]++
        }
        val t2 = (total * 0.02f).toInt(); val t995 = (total * 0.995f).toInt()
        var acc = 0; var p2 = 0f; var p995 = 1f; var gotP2 = false
        for (b in 0..255) {
            acc += hist[b]
            if (!gotP2 && acc >= t2) { p2 = b / 255f; gotP2 = true }
            if (acc >= t995) { p995 = b / 255f; break }
        }
        val blackPull = (p2 * 0.65f * look.blackAnchor).coerceIn(0f, 0.14f)
        val rangeInv = 1f / max(0.25f, max(0.86f, p995) - blackPull)

        val curveLut = FloatArray(256) { i ->
            val x = i / 255f
            val s = x + look.curveContrast * (x * x * (3f - 2f * x) - x) + look.shadowAnchor * (1f - x) * (1f - x) * x * 3.2f
            val outY = if (s > 0.78f) { val ex = (s - 0.78f) / 0.22f; 0.78f + 0.22f * (ex / (1f + look.highlightRoll * ex)) } else s
            outY.coerceIn(0f, 1f)
        }

        val blurFine = fastBoxBlur(lum, w, h, max(1, (min(w, h) / 480f).roundToInt().coerceIn(1, 3)))
        val mw = max(1, w / 4); val mh = max(1, h / 4)
        val smallLum = FloatArray(mw * mh).also { dst ->
            for (y in 0 until mh) {
                val sr = ((y.toLong() * h) / mh).toInt().coerceIn(0, h - 1) * w; val dr = y * mw
                for (x in 0 until mw) dst[dr + x] = lum[sr + ((x.toLong() * w) / mw).toInt().coerceIn(0, w - 1)]
            }
        }
        val medRad = max(3, (min(mw, mh) / 28f).roundToInt().coerceIn(3, 14))
        val blurMed = fastBoxBlur(fastBoxBlur(smallLum, mw, mh, medRad), mw, mh, medRad)

        val out = IntArray(total); val halfW = w * 0.5f; val halfH = h * 0.5f
        val invMaxDistSq = 1f / (halfW * halfW + halfH * halfH).coerceAtLeast(1f)

        for (y in 0 until h) {
            val row = y * w; val dySq = (y - halfH) * (y - halfH)
            val mRow = ((y.toLong() * mh) / h).toInt().coerceIn(0, mh - 1) * mw
            for (x in 0 until w) {
                val idx = row + x; val p = pixels[idx]
                val r0 = ((p shr 16) and 0xFF) / 255f; val g0 = ((p shr 8) and 0xFF) / 255f; val b0 = (p and 0xFF) / 255f
                var r = (((r0 - blackPull) * rangeInv) + look.warmth * 0.18f + look.tint * 0.08f).coerceIn(0f, 1f)
                var g = (((g0 - blackPull) * rangeInv) - look.tint * 0.10f).coerceIn(0f, 1f)
                var b = (((b0 - blackPull) * rangeInv) - look.warmth * 0.18f + look.tint * 0.08f).coerceIn(0f, 1f)

                val yBefore = (0.299f * r + 0.587f * g + 0.114f * b).coerceIn(0f, 1f)
                val lutIdx = (yBefore * 255f).roundToInt().coerceIn(0, 255)
                var yTarget = curveLut[lutIdx]
                val localDetail = (lum[idx] - blurMed[mRow + ((x.toLong() * mw) / w).toInt().coerceIn(0, mw - 1)]).coerceIn(-0.28f, 0.28f)
                yTarget += localDetail * look.clarity * (0.35f + 0.65f * 4f * yBefore * (1f - yBefore))

                val fineDiff = lum[idx] - blurFine[idx]
                if (abs(fineDiff) > 0.022f) yTarget += fineDiff * look.sharpen * ((abs(fineDiff) - 0.022f) / 0.06f).coerceIn(0f, 1f)
                yTarget = yTarget.coerceIn(0f, 1f)

                if (look.monochrome) {
                    val m = (curveLut[((0.42f * r + 0.44f * g + 0.14f * b).coerceIn(0f, 1f) * 255f).roundToInt()] + (yTarget - curveLut[lutIdx])).coerceIn(0f, 1f)
                    r = m; g = m; b = m
                } else {
                    val ratio = if (yBefore > 0.004f) (yTarget / yBefore).coerceIn(0.45f, 1.85f) else 1f
                    r = (r * ratio).coerceIn(0f, 1f); g = (g * ratio).coerceIn(0f, 1f); b = (b * ratio).coerceIn(0f, 1f)
                    val maxC = max(r, max(g, b)); val minC = min(r, min(g, b))
                    val sat = if (maxC > 0.001f) (maxC - minC) / maxC else 0f
                    val isSkin = r > g && g > b && (r - b) > 0.06f && (r - g) < 0.35f
                    val vf = 1f + look.vibrance * (1f - sat) * (if (isSkin) 0.35f else 1f)
                    val yn = 0.299f * r + 0.587f * g + 0.114f * b
                    val sW = (1f - yn).pow(2) * yn * 3.5f; val hW = yn * yn
                    r = (yn + (r - yn) * vf + look.shadowTintR * sW + look.highTintR * hW).coerceIn(0f, 1f)
                    g = (yn + (g - yn) * vf + look.shadowTintG * sW + look.highTintG * hW).coerceIn(0f, 1f)
                    b = (yn + (b - yn) * vf + look.shadowTintB * sW + look.highTintB * hW).coerceIn(0f, 1f)
                }

                if (look.vignette > 0.001f) {
                    val dSq = ((x - halfW) * (x - halfW) + dySq) * invMaxDistSq
                    val vig = (1f - look.vignette * dSq * dSq).coerceIn(0.45f, 1f)
                    r *= vig; g *= vig; b *= vig
                }
                val fr = (r0 + (r - r0) * eff).coerceIn(0f, 1f); val fg = (g0 + (g - g0) * eff).coerceIn(0f, 1f); val fb = (b0 + (b - b0) * eff).coerceIn(0f, 1f)
                out[idx] = (0xFF shl 24) or ((fr * 255f).roundToInt() shl 16) or ((fg * 255f).roundToInt() shl 8) or (fb * 255f).roundToInt()
            }
        }
        Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).apply { setPixels(out, 0, w, 0, 0, w, h) }
    }

    private fun fastBoxBlur(src: FloatArray, w: Int, h: Int, rad: Int): FloatArray {
        val tmp = FloatArray(w * h); val dst = FloatArray(w * h); val win = (rad * 2 + 1).toFloat()
        for (y in 0 until h) {
            val row = y * w; var s = 0f
            for (k in -rad..rad) s += src[row + k.coerceIn(0, w - 1)]
            for (x in 0 until w) { tmp[row + x] = s / win; s += src[row + (x + rad + 1).coerceIn(0, w - 1)] - src[row + (x - rad).coerceIn(0, w - 1)] }
        }
        for (x in 0 until w) {
            var s = 0f
            for (k in -rad..rad) s += tmp[k.coerceIn(0, h - 1) * w + x]
            for (y in 0 until h) { dst[y * w + x] = s / win; s += tmp[(y + rad + 1).coerceIn(0, h - 1) * w + x] - tmp[(y - rad).coerceIn(0, h - 1) * w + x] }
        }
        return dst
    }
}
""")

    write_file("app/src/main/java/com/lumina/aicamera/ai/GeminiMagicClient.kt", r"""
package com.lumina.aicamera.ai

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import com.lumina.aicamera.storage.MagicStyle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.concurrent.TimeUnit
import kotlin.math.max
import kotlin.math.roundToInt

object GeminiMagicClient {
    private const val MODEL_ID = "gemini-2.5-flash-image"
    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(25, TimeUnit.SECONDS).readTimeout(90, TimeUnit.SECONDS).writeTimeout(45, TimeUnit.SECONDS).build()

    data class MagicResult(val bitmap: Bitmap? = null, val error: String? = null)

    suspend fun enhanceWithGemini(source: Bitmap, apiKey: String, style: MagicStyle): MagicResult = withContext(Dispatchers.IO) {
        if (apiKey.isBlank()) return@withContext MagicResult(error = "Add your Gemini API key in Settings first.")
        try {
            val longest = max(source.width, source.height)
            val uploadBmp = if (longest > 1536) {
                val s = 1536f / longest.toFloat()
                Bitmap.createScaledBitmap(source, max(1, (source.width * s).roundToInt()), max(1, (source.height * s).roundToInt()), true)
            } else source
            val baos = ByteArrayOutputStream()
            uploadBmp.compress(Bitmap.CompressFormat.JPEG, 90, baos)
            if (uploadBmp !== source) uploadBmp.recycle()

            val prompt = "Edit this photograph like a world-class professional photographer. ${style.promptHint} Strictly preserve the exact person, face, clothing, objects, framing, and identity—do not invent or alter objects or faces. Return the retouched photograph."
            val payload = JSONObject().apply {
                put("contents", JSONArray().put(JSONObject().apply {
                    put("parts", JSONArray()
                        .put(JSONObject().put("text", prompt))
                        .put(JSONObject().put("inlineData", JSONObject().put("mimeType", "image/jpeg").put("data", Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP)))))
                }))
                put("generationConfig", JSONObject().apply { put("responseModalities", JSONArray().put("TEXT").put("IMAGE")) })
            }

            val req = Request.Builder()
                .url("https://generativelanguage.googleapis.com/v1beta/models/$MODEL_ID:generateContent?key=$apiKey")
                .post(payload.toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
                .build()

            httpClient.newCall(req).execute().use { resp ->
                val body = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    val msg = runCatching { JSONObject(body).optJSONObject("error")?.optString("message") }.getOrNull()
                    return@withContext MagicResult(error = msg?.take(140) ?: "Gemini API error (HTTP ${resp.code})")
                }
                val parts = JSONObject(body).optJSONArray("candidates")?.optJSONObject(0)?.optJSONObject("content")?.optJSONArray("parts")
                    ?: return@withContext MagicResult(error = "No image returned by Gemini.")
                for (i in 0 until parts.length()) {
                      val part = parts.getJSONObject(i)
                    val inlineObj = part.optJSONObject("inlineData") ?: part.optJSONObject("inline_data")
                    val b64 = inlineObj?.optString("data").orEmpty()
                    if (b64.isNotBlank()) {
                        val bytes = Base64.decode(b64, Base64.DEFAULT)
                        val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                        if (bmp != null) return@withContext MagicResult(bitmap = bmp)
                    }
                }
                MagicResult(error = "Gemini returned text without an edited image. Try again.")
            }
        } catch (e: Exception) {
            MagicResult(error = "AI Magic failed: ${e.localizedMessage ?: "Network error"}")
        }
    }
}
""")
  
