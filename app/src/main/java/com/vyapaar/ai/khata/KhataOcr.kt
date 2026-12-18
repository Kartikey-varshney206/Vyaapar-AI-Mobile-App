package com.vyapaar.ai.khata

import android.content.Context
import android.graphics.ImageDecoder
import android.graphics.Rect
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.TextRecognizer
import com.google.mlkit.vision.text.Text
import com.google.mlkit.vision.text.devanagari.DevanagariTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import java.io.File
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.abs

class KhataPhotoProvider : FileProvider()

internal fun khataCameraUri(context: Context): Uri {
    val folder = File(context.cacheDir, "khata_camera").apply { mkdirs() }
    val file = File.createTempFile("page-", ".jpg", folder)
    return FileProvider.getUriForFile(context, "${context.packageName}.khata-photo", file)
}

private suspend fun TextRecognizer.readPage(image: InputImage): String = use { recognizer ->
    suspendCancellableCoroutine { next ->
        recognizer.process(image)
            .addOnSuccessListener { next.resume(ledgerLines(it)) }
            .addOnFailureListener { next.resumeWithException(it) }
            .addOnCanceledListener { next.cancel() }
    }
}

private fun ledgerLines(page: Text): String {
    val positioned = page.textBlocks.flatMap { block -> block.lines }.mapNotNull { line ->
        line.boundingBox?.let { box -> box to line.text }
    }.sortedBy { it.first.centerY() }
    if (positioned.isEmpty()) return page.text
    val rows = mutableListOf<MutableList<Pair<Rect, String>>>()
    positioned.forEach { line ->
        val previous = rows.lastOrNull()?.first()?.first
        val box = line.first
        if (previous != null && abs(box.centerY() - previous.centerY()) <= minOf(box.height(), previous.height()) / 2) {
            rows.last().add(line)
        } else {
            rows.add(mutableListOf(line))
        }
    }
    return rows.joinToString("\n") { row -> row.sortedBy { it.first.left }.joinToString(" | ") { it.second } }
}

internal suspend fun readKhataPhoto(context: Context, uri: Uri, hindi: Boolean): String {
    val image = withContext(Dispatchers.IO) {
        if (Build.VERSION.SDK_INT >= 28) {
            val source = ImageDecoder.createSource(context.contentResolver, uri)
            val bitmap = ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
                val size = info.size
                val scale = (3200.0 / maxOf(size.width, size.height)).coerceAtMost(1.0)
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                decoder.setTargetSize((size.width * scale).toInt().coerceAtLeast(1),
                    (size.height * scale).toInt().coerceAtLeast(1))
            }
            InputImage.fromBitmap(bitmap, 0)
        } else {
            InputImage.fromFilePath(context, uri)
        }
    }
    val recognizer = if (hindi) TextRecognition.getClient(DevanagariTextRecognizerOptions.Builder().build())
        else TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    return recognizer.readPage(image)
}
