package com.vyapaar.ai.excel

import android.content.ClipData
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.AtomicFile
import androidx.core.content.FileProvider
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.vyapaar.ai.data.VyapaarRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.time.Instant
import java.util.zip.ZipFile

class ExcelFileProvider : FileProvider()

/** Generated reports are read-only snapshots; never uploads phone edits or changes book balances. */
class ExcelFileStore(context: Context, private val repo: VyapaarRepository) {
    private val app = context.applicationContext
    private val prefs = app.getSharedPreferences("vyapaar_excel", Context.MODE_PRIVATE)
    private val dir = File(app.filesDir, "excel_exports").apply { mkdirs() }
    private val mutex = Mutex()
    private val gson = Gson()
    private val cached: List<ExcelPhoneFile> = runCatching {
        gson.fromJson<List<ExcelPhoneFile>>(prefs.getString("files", "[]"), object : TypeToken<List<ExcelPhoneFile>>() {}.type)
    }.getOrDefault(emptyList()).filter { it.info.key in ExcelContract.names && localFile(it.info.key).exists() }
    private val _state = MutableStateFlow(ExcelSyncState(files = cached))
    val state: StateFlow<ExcelSyncState> = _state

    fun localFile(key: String) = File(dir, ExcelContract.fileName(key))

    suspend fun sync(): Boolean = withContext(Dispatchers.IO) {
        mutex.withLock {
            _state.value = _state.value.copy(syncing = true, error = null)
            try {
                val manifest = repo.call { excelStatus() }.getOrThrow()
                require(manifest.files.map { it.key }.toSet() == ExcelContract.names.keys) { "Backend returned an incomplete Excel manifest" }
                val files = _state.value.files.associateBy { it.info.key }.toMutableMap()
                var downloadError: String? = null
                for (info in manifest.files) {
                    require(ExcelContract.validHash(info.sha256)) { "Backend returned an invalid Excel checksum" }
                    val prior = files[info.key]
                    if (prior?.info?.sha256 != info.sha256 || !localFile(info.key).exists()) {
                        val downloaded = download(info)
                        files[info.key] = ExcelPhoneFile(downloaded, Instant.now().toString(), prior?.downloadsUri)
                        // Commit each independently: partial/offline retries keep every already verified workbook.
                        persist(files.values.toList())
                    }
                    val current = files.getValue(info.key)
                    if (Build.VERSION.SDK_INT >= 29) {
                        try {
                            val uri = publishDownloads(info.key, current.downloadsUri, current.info.sha256)
                            files[info.key] = current.copy(downloadsUri = uri.toString())
                            persist(files.values.toList())
                        } catch (e: Exception) {
                            downloadError = "Saved inside Vyapaar AI, but Downloads could not update: ${e.message}"
                        }
                    }
                }
                _state.value = ExcelSyncState(files.values.sortedBy { ExcelContract.names.keys.indexOf(it.info.key) }, error = downloadError, checkedAt = Instant.now().toString())
                downloadError == null
            } catch (e: CancellationException) {
                _state.value = _state.value.copy(syncing = false)
                throw e
            } catch (e: Exception) {
                _state.value = _state.value.copy(syncing = false, error = e.message ?: "Excel synchronization failed")
                false
            }
        }
    }

    private fun persist(files: List<ExcelPhoneFile>) {
        check(prefs.edit().putString("files", gson.toJson(files)).commit()) { "Phone report metadata could not be saved" }
        _state.value = _state.value.copy(files = files)
    }

    private suspend fun download(info: ExcelFileInfo): ExcelFileInfo {
        val response = repo.call { excelFile(info.key) }.getOrThrow()
        check(response.isSuccessful) { "Excel download returned HTTP ${response.code()}" }
        val hash = response.headers()["X-Excel-SHA256"] ?: info.sha256
        require(ExcelContract.validHash(hash)) { "Missing Excel checksum" }
        val temporary = File(dir, ".${ExcelContract.fileName(info.key)}.${java.util.UUID.randomUUID()}.tmp")
        var out: FileOutputStream? = null
        try {
            out = FileOutputStream(temporary)
            val digest = MessageDigest.getInstance("SHA-256")
            var count = 0L
            val body = requireNotNull(response.body()) { "Empty Excel download" }
            body.use {
                it.byteStream().use { input ->
                    val buffer = ByteArray(32 * 1024)
                    while (true) {
                        val n = input.read(buffer)
                        if (n < 0) break
                        count += n
                        require(count <= 128L * 1024 * 1024) { "Excel file exceeds the phone download limit" }
                        out.write(buffer, 0, n)
                        digest.update(buffer, 0, n)
                    }
                }
            }
            val actual = digest.digest().joinToString("") { "%02x".format(it) }
            require(actual.equals(hash, ignoreCase = true)) { "Excel checksum mismatch; previous phone file was kept" }
            out.flush()
            out.fd.sync()
            out.close()
            out = null
            ZipFile(temporary).use { zip ->
                require(zip.getEntry("[Content_Types].xml") != null && zip.getEntry("xl/workbook.xml") != null) { "Download is not a valid XLSX workbook" }
            }
            java.nio.file.Files.move(temporary.toPath(), localFile(info.key).toPath(), java.nio.file.StandardCopyOption.ATOMIC_MOVE, java.nio.file.StandardCopyOption.REPLACE_EXISTING)
            return info.copy(name = ExcelContract.fileName(info.key), sha256 = actual, size = count)
        } finally {
            out?.close()
            temporary.delete()
        }
    }

    @androidx.annotation.RequiresApi(29)
    private fun publishDownloads(key: String, old: String?, hash: String): Uri {
        val resolver = app.contentResolver
        var uri = old?.let(Uri::parse)
        val exists = uri != null && runCatching { resolver.query(uri, arrayOf(MediaStore.MediaColumns._ID), null, null, null)?.use { it.moveToFirst() } == true }.getOrDefault(false)
        val publishedHash = prefs.getString("public_hash_$key", null)
        if (exists && publishedHash == hash) return uri!!
        if (!exists) {
            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, ExcelContract.fileName(key))
                put(MediaStore.MediaColumns.MIME_TYPE, ExcelContract.MIME)
                put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_DOWNLOADS}/VyapaarAI")
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            uri = requireNotNull(resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)) { "Downloads folder is unavailable" }
        } else resolver.update(uri!!, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 1) }, null, null)
        try {
            requireNotNull(resolver.openOutputStream(uri!!, "rwt")) { "Cannot write the Downloads copy" }.use { output -> localFile(key).inputStream().use { it.copyTo(output) } }
            resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
            prefs.edit().putString("public_hash_$key", hash).commit()
            return uri
        } catch (e: Exception) {
            if (!exists) resolver.delete(uri!!, null, null)
            else runCatching { resolver.update(uri!!, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null) }
            throw e
        }
    }

    fun open(context: Context, key: String) {
        val uri = FileProvider.getUriForFile(app, "${app.packageName}.excel-files", localFile(key))
        val intent = Intent(Intent.ACTION_VIEW).setDataAndType(uri, ExcelContract.MIME).apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            clipData = ClipData.newRawUri("Excel report", uri)
        }
        context.startActivity(intent)
    }
    fun share(context: Context, key: String) {
        val uri = FileProvider.getUriForFile(app, "${app.packageName}.excel-files", localFile(key))
        val intent = Intent(Intent.ACTION_SEND).setType(ExcelContract.MIME).putExtra(Intent.EXTRA_STREAM, uri).apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            clipData = ClipData.newRawUri("Excel report", uri)
        }
        context.startActivity(Intent.createChooser(intent, "Share Excel report"))
    }
    suspend fun saveCopy(key: String, uri: Uri) = withContext(Dispatchers.IO) {
        requireNotNull(app.contentResolver.openOutputStream(uri, "rwt")).use { output -> localFile(key).inputStream().use { it.copyTo(output) } }
    }
}
