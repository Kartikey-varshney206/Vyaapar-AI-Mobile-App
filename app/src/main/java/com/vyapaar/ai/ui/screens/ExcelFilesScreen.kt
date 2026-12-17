package com.vyapaar.ai.ui.screens

import android.Manifest
import android.content.ActivityNotFoundException
import android.os.Build
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.excel.ExcelContract
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.launch

@Composable
fun ExcelFilesScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val context = LocalContext.current
    val state by c.excel.state.collectAsState()
    val scope = rememberCoroutineScope()
    var savingKey by remember { mutableStateOf<String?>(null) }
    var actionError by remember { mutableStateOf<String?>(null) }
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(ExcelContract.MIME)) { uri ->
        val key = savingKey
        if (uri != null && key != null) scope.launch {
            runCatching { c.excel.saveCopy(key, uri) }.onSuccess { Toast.makeText(context, "Excel copy saved", Toast.LENGTH_SHORT).show() }
                .onFailure { actionError = it.message }
        }
    }
    val notify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        Toast.makeText(context, if (allowed) "Call sync notifications enabled" else "Sync can continue; Android may hide its notification", Toast.LENGTH_LONG).show()
    }
    Column(Modifier.fillMaxSize()) {
        SubHeader("Excel Files", "Real call notes and saved market research") { nav.popBackStack() }
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                VCard {
                    Text("Available on this phone", style = MaterialTheme.typography.titleLarge)
                    Text("Files update while Vyapaar AI is open and after calls started here. Saved files stay available offline.", style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(8.dp))
                    PillButton(if (state.syncing) "Syncing…" else "Sync now", Icons.Filled.Sync, enabled = !state.syncing) { scope.launch { c.excel.sync() } }
                    state.checkedAt?.let { Text("Last checked: $it", style = MaterialTheme.typography.labelSmall) }
                }
                (actionError ?: state.error)?.let {
                    Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall)
                    if (state.files.isNotEmpty()) Text("Your last saved Excel files are still available below.", style = MaterialTheme.typography.bodySmall)
                }
                ExcelContract.names.forEach { (key, name) ->
                    val file = state.files.firstOrNull { it.info.key == key }
                    VCard {
                        Text(ExcelContract.titles.getValue(key), style = MaterialTheme.typography.titleMedium)
                        Text(name, style = MaterialTheme.typography.bodySmall)
                        Text(when (key) {
                            "collections" -> "Customer-reported promises, installments and complete call statements. Not a payment receipt."
                            "suppliers" -> "Supplier-reported unit rates and call statements. Original purchase costs stay unchanged."
                            else -> "Actual saved Anakin offers, source links and research dates. Not a continuous market tick feed."
                        }, style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(6.dp))
                        if (file == null) Text("Not downloaded yet — connect to your backend and sync.", style = MaterialTheme.typography.bodySmall)
                        else {
                            Text("Saved: ${file.savedAt}\n${file.info.rowCount} report rows · ${(file.info.size / 1024).coerceAtLeast(1)} KB", style = MaterialTheme.typography.labelSmall)
                            Text(if (file.downloadsUri != null) "Also in Downloads/VyapaarAI" else "Saved privately in Vyapaar AI; use Save copy for another folder", style = MaterialTheme.typography.labelSmall)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                TextButton(onClick = {
                                    actionError = null
                                    try { c.excel.open(context, key) }
                                    catch (_: ActivityNotFoundException) { actionError = "Install Microsoft Excel, WPS or another XLSX viewer to open this file. You can still save or share it." }
                                    catch (e: Exception) { actionError = e.message }
                                }) { Icon(Icons.Filled.OpenInNew, null); Spacer(Modifier.width(4.dp)); Text("Open") }
                                TextButton(onClick = { runCatching { c.excel.share(context, key) }.onFailure { actionError = it.message } }) { Text("Share") }
                                TextButton(onClick = { savingKey = key; save.launch(name) }) { Text("Save copy") }
                            }
                        }
                    }
                }
                if (Build.VERSION.SDK_INT >= 33) OutlinePill("Enable call-sync notification", trailing = Icons.Filled.Notifications) { notify.launch(Manifest.permission.POST_NOTIFICATIONS) }
                SourceNote("Backend and internet must be online for new updates. Final transcripts may arrive after a call disconnects. Reopen a file if your Excel viewer shows an older copy. Generated reports are read-only snapshots; edits are not uploaded. Downloads copies can be read by other file apps.")
            }
        }
    }
}
