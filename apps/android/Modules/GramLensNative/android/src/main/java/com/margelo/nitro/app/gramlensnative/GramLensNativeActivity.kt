package com.margelo.nitro.app.gramlensnative

import android.content.ContentValues
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.text.InputType
import android.widget.EditText
import android.widget.LinearLayout
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import com.margelo.nitro.core.Promise
import com.margelo.nitroui.runtime.NitroActivity
import com.margelo.nitroui.runtime.NitroActivityInitializer
import java.io.File
import java.io.FileOutputStream
import java.lang.ref.WeakReference
import java.util.UUID
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Holds the host Activity so the photo picker can register its result launcher.
 *
 * NitroUI 0.4.0 has no image-picker module. Registering through the Activity
 * (instead of a separate Activity) keeps the picker on the existing task and
 * lets the runtime survive the result.
 */
object GramLensNativeActivity : NitroActivityInitializer {
  private const val MAX_EDGE = 1600.0

  private var activityRef = WeakReference<NitroActivity>(null)
  private var launcher: ActivityResultLauncher<PickVisualMediaRequest>? = null
  private var pending: Promise<String>? = null

  override fun onCreate(activity: NitroActivity) {
    activityRef = WeakReference(activity)
    launcher =
      activity.registerForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        val promise = pending ?: return@registerForActivityResult
        pending = null
        if (uri == null) {
          promise.resolve("")
          return@registerForActivityResult
        }
        Promise.parallel { copyPhoto(activity, uri) }
          .then(promise::resolve)
          .catch(promise::reject)
      }
  }

  fun pickPhoto(): Promise<String> {
    val activity = activityRef.get()
      ?: return Promise.rejected(IllegalStateException("The GramLens activity is not ready."))
    if (pending != null) {
      return Promise.rejected(IllegalStateException("A photo picker is already open."))
    }
    val launcher = launcher
      ?: return Promise.rejected(IllegalStateException("The photo picker is not registered."))
    val promise = Promise<String>()
    pending = promise
    activity.runOnUiThread {
      try {
        launcher.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
      } catch (error: Throwable) {
        pending = null
        promise.reject(error)
      }
    }
    return promise
  }

  fun deletePhoto(path: String): Promise<Boolean> = Promise.parallel {
    if (path.isBlank()) return@parallel false
    val activity = activityRef.get() ?: return@parallel false
    val target =
      try {
        File(path).canonicalFile
      } catch (error: Throwable) {
        return@parallel false
      }
    val cacheRoot = activity.cacheDir.canonicalFile
    // Only files this module wrote to its own cache subdirectory.
    if (!target.path.startsWith(cacheRoot.path + File.separator)) return@parallel false
    target.delete()
  }

  fun promptPassword(title: String, message: String): Promise<String> {    val activity = activityRef.get()
      ?: return Promise.rejected(IllegalStateException("The GramLens activity is not ready."))
    val promise = Promise<String>()
    activity.runOnUiThread {
      val settled = java.util.concurrent.atomic.AtomicBoolean(false)
      fun resolveOnce(value: String) {
        if (settled.compareAndSet(false, true)) promise.resolve(value)
      }
      val input =
        EditText(activity).apply {
          setSingleLine(true)
          inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
          transformationMethod = android.text.method.PasswordTransformationMethod.getInstance()
          hint = "App password"
        }
      val container =
        LinearLayout(activity).apply {
          orientation = LinearLayout.VERTICAL
          val inset = (activity.resources.displayMetrics.density * 20).toInt()
          setPadding(inset, inset / 2, inset, 0)
          addView(input, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT,
          ))
        }
      val dialog =
        AlertDialog.Builder(activity)
          .setTitle(title)
          .setMessage(message)
          .setView(container)
          .setPositiveButton("Continue") { _, _ -> resolveOnce(input.text.toString()) }
          .setNegativeButton("Cancel") { _, _ -> resolveOnce("") }
          .setOnCancelListener { resolveOnce("") }
          .create()
      dialog.setOnDismissListener { resolveOnce("") }
      dialog.show()
      input.requestFocus()
    }
    return promise
  }

  fun confirm(title: String, message: String, confirmLabel: String): Promise<Boolean> {
    val activity = activityRef.get()
      ?: return Promise.rejected(IllegalStateException("The GramLens activity is not ready."))
    val promise = Promise<Boolean>()
    activity.runOnUiThread {
      val settled = java.util.concurrent.atomic.AtomicBoolean(false)
      fun resolveOnce(value: Boolean) {
        if (settled.compareAndSet(false, true)) promise.resolve(value)
      }
      val dialog =
        AlertDialog.Builder(activity)
          .setTitle(title)
          .setMessage(message)
          .setPositiveButton(confirmLabel) { _, _ -> resolveOnce(true) }
          .setNegativeButton("Cancel") { _, _ -> resolveOnce(false) }
          .setOnCancelListener { resolveOnce(false) }
          .create()
      dialog.setOnDismissListener { resolveOnce(false) }
      dialog.show()
    }
    return promise
  }

  fun saveToDownloads(
    fileName: String,
    mimeType: String,
    content: String,
  ): Promise<String> = Promise.parallel {
    val activity = activityRef.get()
      ?: throw IllegalStateException("The GramLens activity is not ready.")
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
      throw IllegalStateException("Saving exports requires Android 10 or newer.")
    }
    val safeName = fileName.replace(Regex("[^A-Za-z0-9._-]"), "_").ifBlank { "gramlens-export.json" }
    val values =
      ContentValues().apply {
        put(MediaStore.MediaColumns.DISPLAY_NAME, safeName)
        put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
        put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/GramLens")
        put(MediaStore.MediaColumns.IS_PENDING, 1)
      }
    val resolver = activity.contentResolver
    val uri =
      resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
        ?: throw IllegalStateException("Could not create the export file.")
    try {
      resolver.openOutputStream(uri)?.use { stream ->
        stream.write(content.toByteArray(Charsets.UTF_8))
      } ?: throw IllegalStateException("Could not open the export file.")
      values.clear()
      values.put(MediaStore.MediaColumns.IS_PENDING, 0)
      resolver.update(uri, values, null, null)
    } catch (error: Throwable) {
      resolver.delete(uri, null, null)
      throw error
    }
    safeName
  }

  private fun copyPhoto(activity: NitroActivity, uri: Uri): String {
    val directory = File(activity.cacheDir, "gramlens").apply { mkdirs() }
    val output = File(directory, "photo-${UUID.randomUUID()}.jpg")
    val decoded = decodeBounded(activity, uri)
    // Redraw into a fresh bitmap: Bitmap.compress on some OEM decoders carries
    // the source Exif/MPF segments, and the API rejects MPO/HEIF-tagged JPEGs.
    val clean = Bitmap.createBitmap(decoded.width, decoded.height, Bitmap.Config.ARGB_8888)
    try {
      Canvas(clean).drawBitmap(decoded, 0f, 0f, null)
      decoded.recycle()
      FileOutputStream(output).use { stream ->
        check(clean.compress(Bitmap.CompressFormat.JPEG, 88, stream)) {
          "Could not encode the selected photo."
        }
      }
    } finally {
      if (!clean.isRecycled) clean.recycle()
      if (!decoded.isRecycled) decoded.recycle()
    }
    return output.absolutePath
  }

  @Suppress("DEPRECATION")
  private fun decodeBounded(activity: NitroActivity, uri: Uri): Bitmap {
    val resolver = activity.contentResolver
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
      // API 28+: decode once, straight to the bounded size. No BitmapFactory pass.
      val source = ImageDecoder.createSource(resolver, uri)
      return ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
        val width = info.size.width
        val height = info.size.height
        val longest = max(width, height).toDouble()
        val scale = if (longest > MAX_EDGE) MAX_EDGE / longest else 1.0
        decoder.setTargetSize(
          max(1, (width * scale).roundToInt()),
          max(1, (height * scale).roundToInt()),
        )
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
      }
    }
    // API 26–27: inSampleSize only halves, so scale the decoded bitmap to the
    // long-edge limit instead of returning up to ~2x MAX_EDGE.
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
    var sample = 1
    while (max(bounds.outWidth, bounds.outHeight) / (sample * 2) >= MAX_EDGE) sample *= 2
    val options = BitmapFactory.Options().apply { inSampleSize = sample }
    val sampled = resolver.openInputStream(uri)?.use {
      BitmapFactory.decodeStream(it, null, options)
    } ?: throw IllegalStateException("Could not read the selected photo.")
    val longest = max(sampled.width, sampled.height).toDouble()
    if (longest <= MAX_EDGE) return sampled
    val scale = MAX_EDGE / longest
    val scaled =
      Bitmap.createScaledBitmap(
        sampled,
        max(1, (sampled.width * scale).roundToInt()),
        max(1, (sampled.height * scale).roundToInt()),
        true,
      )
    if (scaled !== sampled) sampled.recycle()
    return scaled
  }
}
