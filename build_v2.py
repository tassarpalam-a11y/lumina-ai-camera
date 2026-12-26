#!/usr/bin/env python3
"""Generates the complete Lumina AI Camera v2 Android project (Gradle 8.7 + JDK 17)."""

import math
import shutil
import struct
import zlib
from pathlib import Path

ROOT = Path("LuminaAICamera")


def write_file(rel_path: str, content: str) -> None:
    target = ROOT / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content.lstrip("\n"), encoding="utf-8")


def make_png(size: int) -> bytes:
    """Pure-stdlib RGBA PNG generator for the Lumina obsidian-and-gold aperture icon."""
    raw = bytearray()
    c = (size - 1) / 2.0
    for y in range(size):
        raw.append(0)
        dy = (y - c) / c
        for x in range(size):
            dx = (x - c) / c
            d = math.hypot(dx, dy)
            if d > 0.96:
                r, g, b, a = 0, 0, 0, 0
            elif 0.62 <= d <= 0.74:
                r, g, b, a = 245, 196, 81, 255  # Lumina gold ring
            elif 0.30 <= d <= 0.48:
                r, g, b, a = 32, 44, 68, 255    # Lens glass
            elif d < 0.30:
                r, g, b, a = 12, 16, 24, 255    # Aperture core
            else:
                r, g, b, a = 15, 17, 23, 255    # Obsidian body
            raw.extend((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def generate_icons() -> None:
    densities = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, size in densities.items():
        png = make_png(size)
        out = ROOT / "app/src/main/res" / folder
        out.mkdir(parents=True, exist_ok=True)
        (out / "ic_launcher.png").write_bytes(png)
        (out / "ic_launcher_round.png").write_bytes(png)


def main() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ROOT.mkdir(parents=True, exist_ok=True)

    write_file("gradle.properties", r"""
org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=true
kotlin.code.style=official
android.nonTransitiveRClass=true
""")

    write_file("settings.gradle.kts", r"""
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "LuminaAICamera"
include(":app")
""")

    write_file("build.gradle.kts", r"""
plugins {
    id("com.android.application") version "8.5.2" apply false
    id("org.jetbrains.kotlin.android") version "1.9.24" apply false
}
""")

    write_file("app/proguard-rules.pro", r"""
-keep class com.google.mlkit.** { *; }
-keep class androidx.camera.** { *; }
""")

    write_file("app/build.gradle.kts", r"""
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.lumina.aicamera"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.lumina.aicamera"
        minSdk = 24
        targetSdk = 34
        versionCode = 2
        versionName = "2.0.0"
        vectorDrawables { useSupportLibrary = true }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true }
    composeOptions { kotlinCompilerExtensionVersion = "1.5.14" }
    packaging { resources { excludes += "/META-INF/{AL2.0,LGPL2.1}" } }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.06.00")
    implementation(composeBom)

    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")
    implementation("androidx.activity:activity-compose:1.9.1")

    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    val cameraXVersion = "1.4.1"
    implementation("androidx.camera:camera-core:$cameraXVersion")
    implementation("androidx.camera:camera-camera2:$cameraXVersion")
    implementation("androidx.camera:camera-lifecycle:$cameraXVersion")
    implementation("androidx.camera:camera-view:$cameraXVersion")
    implementation("androidx.camera:camera-extensions:$cameraXVersion")

    implementation("com.google.android.gms:play-services-mlkit-subject-segmentation:16.0.0-beta1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.8.1")
    implementation("androidx.exifinterface:exifinterface:1.3.7")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
}
""")

    write_file("app/src/main/AndroidManifest.xml", r"""
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-feature android:name="android.hardware.camera.any" android:required="true" />
    <uses-permission android:name="android.permission.CAMERA" />
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" android:maxSdkVersion="28" />

    <application
        android:allowBackup="true"
        android:icon="@mipmap/ic_launcher"
        android:roundIcon="@mipmap/ic_launcher_round"
        android:label="@string/app_name"
        android:supportsRtl="true"
        android:theme="@style/Theme.LuminaAICamera">

        <meta-data
            android:name="com.google.mlkit.vision.DEPENDENCIES"
            android:value="subject_segment" />

        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:screenOrientation="portrait"
            android:theme="@style/Theme.LuminaAICamera">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
""")

    write_file("app/src/main/res/values/strings.xml", r"""
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">Lumina AI Camera</string>
</resources>
""")

    write_file("app/src/main/res/values/themes.xml", r"""
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="Theme.LuminaAICamera" parent="android:Theme.Material.NoActionBar">
        <item name="android:statusBarColor">@android:color/black</item>
        <item name="android:navigationBarColor">@android:color/black</item>
        <item name="android:windowBackground">@android:color/black</item>
    </style>
</resources>
""")

    generate_icons()

    write_file("app/src/main/java/com/lumina/aicamera/storage/SettingsStore.kt", r"""
package com.lumina.aicamera.storage

import android.content.Context

enum class MagicStyle(val label: String, val promptHint: String) {
    STUDIO_DSLR(
        "Studio DSLR",
        "Professional full-frame DSLR studio retouch: clean natural lighting, deep rich blacks without grey haze, crisp fine detail, natural skin texture, balanced highlights, and subtle optical depth of field."
    ),
    GOLDEN_CINEMA(
        "Golden Cinema",
        "Cinematic golden-hour film grade: warm sunlit highlights, rich deep teal-neutral shadows, Kodak 2383 color depth, crisp subject separation, and zero artificial plastic smoothing."
    ),
    LOW_LIGHT_CLEAN(
        "Low-Light Clean",
        "Professional low-light photography restoration: remove high-ISO color noise and haze, recover natural shadow detail while keeping true deep blacks, preserve crisp edges and warm practical lights."
    ),
    EDITORIAL_PORTRAIT(
        "Editorial Portrait",
        "High-end magazine editorial retouch: natural luminous subject lighting, realistic creamy f/1.8 background bokeh, accurate skin tones, and refined micro-contrast."
    )
}

class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("lumina_ai_v2_prefs", Context.MODE_PRIVATE)

    fun getGeminiApiKey(): String = prefs.getString(KEY_API, "")?.trim().orEmpty()
    fun setGeminiApiKey(key: String) { prefs.edit().putString(KEY_API, key.trim()).apply() }
    fun getMagicStyle(): MagicStyle {
        val saved = prefs.getString(KEY_MAGIC_STYLE, MagicStyle.STUDIO_DSLR.name)
        return MagicStyle.entries.firstOrNull { it.name == saved } ?: MagicStyle.STUDIO_DSLR
    }
    fun setMagicStyle(style: MagicStyle) { prefs.edit().putString(KEY_MAGIC_STYLE, style.name).apply() }

    companion object {
        private const val KEY_API = "gemini_api_key"
        private const val KEY_MAGIC_STYLE = "gemini_magic_style"
    }
}
""")

    write_file("app/src/main/java/com/lumina/aicamera/storage/GallerySaver.kt", r"""
package com.lumina.aicamera.storage

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object GallerySaver {
    data class SaveResult(val success: Boolean, val displayPath: String, val errorMessage: String? = null)

    suspend fun saveToGallery(context: Context, bitmap: Bitmap, tag: String = "PRO"): SaveResult =
        withContext(Dispatchers.IO) {
            val timestamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            val safeTag = tag.replace(Regex("[^A-Za-z0-9_-]"), "")
            val filename = "Lumina_${timestamp}_${safeTag}.jpg"
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    val values = ContentValues().apply {
                        put(MediaStore.Images.Media.DISPLAY_NAME, filename)
                        put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
                        put(MediaStore.Images.Media.RELATIVE_PATH, "${Environment.DIRECTORY_PICTURES}/LuminaAI")
                        put(MediaStore.Images.Media.IS_PENDING, 1)
                    }
                    val resolver = context.contentResolver
                    val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                        ?: return@withContext SaveResult(false, "", "Could not create MediaStore entry")
                    resolver.openOutputStream(uri)?.use { stream ->
                        if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 95, stream)) {
                            return@withContext SaveResult(false, "", "JPEG compression failed")
                        }
                    } ?: return@withContext SaveResult(false, "", "Could not open output stream")
                    values.clear()
                    values.put(MediaStore.Images.Media.IS_PENDING, 0)
                    resolver.update(uri, values, null, null)
                    SaveResult(true, "Pictures/LuminaAI/$filename")
                } else {
                    @Suppress("DEPRECATION")
                    val picturesDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES)
                    val luminaDir = File(picturesDir, "LuminaAI").apply { if (!exists()) mkdirs() }
                    val outFile = File(luminaDir, filename)
                    FileOutputStream(outFile).use { bitmap.compress(Bitmap.CompressFormat.JPEG, 95, it) }
                    MediaScannerConnection.scanFile(context, arrayOf(outFile.absolutePath), arrayOf("image/jpeg"), null)
                    SaveResult(true, "Pictures/LuminaAI/$filename")
                }
            } catch (e: Exception) {
                SaveResult(false, "", e.localizedMessage ?: "Failed to save image")
            }
        }
}
""")

    write_file("app/src/main/java/com/lumina/aicamera/camera/CameraMode.kt", r"""
package com.lumina.aicamera.camera

import androidx.camera.extensions.ExtensionMode

enum class CaptureExtensionMode(val label: String, val extensionMode: Int) {
    AUTO("Std", ExtensionMode.NONE),
    HDR("HDR", ExtensionMode.HDR),
    NIGHT("Night", ExtensionMode.NIGHT)
}

data class ExtensionAvailability(val hdrSupported: Boolean = false, val nightSupported: Boolean = false)
""")

    write_file("app/src/main/java/com/lumina/aicamera/camera/CameraController.kt", r"""
package com.lumina.aicamera.camera

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.util.Log
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.extensions.ExtensionMode
import androidx.camera.extensions.ExtensionsManager
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.max

class CameraController(private val context: Context) {
    private var cameraProvider: ProcessCameraProvider? = null
    private var camera: Camera? = null
    private var imageCapture: ImageCapture? = null
    private val captureExecutor: ExecutorService = Executors.newSingleThreadExecutor()

    var currentLensFacing: Int = CameraSelector.LENS_FACING_BACK
        private set

    fun bindCamera(
        lifecycleOwner: LifecycleOwner,
        previewView: PreviewView,
        lensFacing: Int,
        requestedMode: CaptureExtensionMode,
        flashMode: Int,
        onReady: (ExtensionAvailability, CaptureExtensionMode, Float, Float) -> Unit,
        onError: (String) -> Unit
    ) {
        currentLensFacing = lensFacing
        val mainExecutor = ContextCompat.getMainExecutor(context)
        val providerFuture = ProcessCameraProvider.getInstance(context)

        providerFuture.addListener({
            try {
                val provider = providerFuture.get()
                cameraProvider = provider
                val extFuture = ExtensionsManager.getInstanceAsync(context, provider)
                extFuture.addListener({
                    val extMgr = runCatching { extFuture.get() }.getOrNull()
                    bindWithExtensions(
                        provider, extMgr, lifecycleOwner, previewView,
                        lensFacing, requestedMode, flashMode, onReady, onError
                    )
                }, mainExecutor)
            } catch (e: Exception) {
                onError("Camera init failed: ${e.localizedMessage}")
            }
        }, mainExecutor)
    }

    private fun bindWithExtensions(
        provider: ProcessCameraProvider,
        extMgr: ExtensionsManager?,
        lifecycleOwner: LifecycleOwner,
        previewView: PreviewView,
        lensFacing: Int,
        requestedMode: CaptureExtensionMode,
        flashMode: Int,
        onReady: (ExtensionAvailability, CaptureExtensionMode, Float, Float) -> Unit,
        onError: (String) -> Unit
    ) {
        val baseSelector = CameraSelector.Builder().requireLensFacing(lensFacing).build()
        val hdrOk = extMgr?.isExtensionAvailable(baseSelector, ExtensionMode.HDR) == true
        val nightOk = extMgr?.isExtensionAvailable(baseSelector, ExtensionMode.NIGHT) == true
        val availability = ExtensionAvailability(hdrSupported = hdrOk, nightSupported = nightOk)

        val effectiveMode = when (requestedMode) {
            CaptureExtensionMode.HDR -> if (hdrOk) CaptureExtensionMode.HDR else CaptureExtensionMode.AUTO
            CaptureExtensionMode.NIGHT -> if (nightOk) CaptureExtensionMode.NIGHT else CaptureExtensionMode.AUTO
            CaptureExtensionMode.AUTO -> CaptureExtensionMode.AUTO
        }

        val selector = if (extMgr != null && effectiveMode != CaptureExtensionMode.AUTO) {
            extMgr.getExtensionEnabledCameraSelector(baseSelector, effectiveMode.extensionMode)
        } else {
            baseSelector
        }

        val preview = Preview.Builder().build().also { it.setSurfaceProvider(previewView.surfaceProvider) }
        val capture = ImageCapture.Builder()
            .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
            .setFlashMode(flashMode)
            .build()
        imageCapture = capture

        try {
            provider.unbindAll()
            val bound = provider.bindToLifecycle(lifecycleOwner, selector, preview, capture)
            camera = bound
            val zs = bound.cameraInfo.zoomState.value
            onReady(availability, effectiveMode, zs?.minZoomRatio ?: 1f, zs?.maxZoomRatio ?: 4f)
        } catch (e: Exception) {
            if (effectiveMode != CaptureExtensionMode.AUTO) {
                Log.w("LuminaCam", "Extension bind failed, falling back to standard", e)
                runCatching {
                    provider.unbindAll()
                    val bound = provider.bindToLifecycle(lifecycleOwner, baseSelector, preview, capture)
                    camera = bound
                    val zs = bound.cameraInfo.zoomState.value
                    onReady(availability, CaptureExtensionMode.AUTO, zs?.minZoomRatio ?: 1f, zs?.maxZoomRatio ?: 4f)
                }.onFailure { onError("Camera bind failed: ${it.localizedMessage}") }
            } else {
                onError("Camera bind failed: ${e.localizedMessage}")
            }
        }
    }

    fun setFlashMode(flashMode: Int) { imageCapture?.flashMode = flashMode }

    fun setZoomRatio(ratio: Float) {
        val cam = camera ?: return
        val zs = cam.cameraInfo.zoomState.value
        cam.cameraControl.setZoomRatio(ratio.coerceIn(zs?.minZoomRatio ?: 1f, zs?.maxZoomRatio ?: 6f))
    }

    fun tapToFocus(previewView: PreviewView, x: Float, y: Float) {
        val cam = camera ?: return
        val pt = previewView.meteringPointFactory.createPoint(x, y)
        val action = FocusMeteringAction.Builder(pt, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE)
            .setAutoCancelDuration(3, TimeUnit.SECONDS)
            .build()
        cam.cameraControl.startFocusAndMetering(action)
    }

    fun capturePhoto(onCaptured: (Bitmap) -> Unit, onError: (String) -> Unit) {
        val capture = imageCapture ?: run { onError("Camera not ready yet"); return }
        capture.takePicture(
            captureExecutor,
            object : ImageCapture.OnImageCapturedCallback() {
                override fun onCaptureSuccess(image: ImageProxy) {
                    try {
                        val bmp = imageProxyToOrientedBitmap(
                            image, currentLensFacing == CameraSelector.LENS_FACING_FRONT, 2560
                        )
                        if (bmp != null) onCaptured(bmp) else onError("Could not
