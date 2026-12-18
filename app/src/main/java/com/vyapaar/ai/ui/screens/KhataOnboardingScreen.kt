package com.vyapaar.ai.ui.screens

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.Photo
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.khata.khataCameraUri
import com.vyapaar.ai.khata.readKhataPhoto
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import java.util.UUID

private class KhataOnboardingViewModel(private val app: AppContainer) : ViewModel() {
    var shop by mutableStateOf(app.session.khataShop)
        private set
    var text by mutableStateOf("")
    val entries = mutableStateListOf<KhataEntry>()
    var matches by mutableStateOf<KhataMatches?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
    var saved by mutableStateOf(false)
        private set
    private var pageId = UUID.randomUUID().toString()

    private fun runAction(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        error = null
        viewModelScope.launch {
            try {
                block()
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                error = failure.message ?: "Something went wrong. Try again."
            } finally {
                busy = false
            }
        }
    }

    fun register(name: String) = runAction {
        val created = app.repo.call { createKhataShop(KhataShopRequest(name.trim())) }.getOrThrow()
        app.session.khataShop = created
        shop = created
    }

    fun read(uri: Uri, hindi: Boolean, camera: Boolean) = runAction {
        try {
            val scanned = readKhataPhoto(app.appContext, uri, hindi).take(16000)
            if (scanned.isBlank()) {
                error = "No legible text found. Retake the photo or add a row manually."
                return@runAction
            }
            saved = false
            text = scanned
            val suggested = app.repo.call { suggestKhataRows(KhataSuggestionRequest(scanned)) }.getOrThrow()
            entries.addAll(suggested.take(100 - entries.size))
        } finally {
            if (camera) app.appContext.contentResolver.delete(uri, null, null)
        }
    }

    fun save() = runAction {
        val token = checkNotNull(shop).token
        app.repo.call { saveKhataPage(token, KhataPage(pageId, text, entries.toList())) }.getOrThrow()
        text = ""
        entries.clear()
        pageId = UUID.randomUUID().toString()
        saved = true
    }

    fun discard() {
        entries.clear()
        text = ""
        error = null
        saved = false
        pageId = UUID.randomUUID().toString()
    }

    fun search(query: String) = runAction {
        matches = null
        val token = checkNotNull(shop).token
        matches = app.repo.call { searchKhata(token, query.trim()) }.getOrThrow()
    }
}

@Composable
internal fun KhataOnboardingScreen(nav: NavHostController) {
    val app = LocalContainer.current
    val context = LocalContext.current
    val vm: KhataOnboardingViewModel = viewModel { KhataOnboardingViewModel(app) }
    var name by rememberSaveable { mutableStateOf("") }
    var hindi by rememberSaveable { mutableStateOf(false) }
    var searchMode by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var cameraUri by rememberSaveable { mutableStateOf<String?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) vm.read(uri, hindi, false)
    }
    val takePhoto = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { captured ->
        cameraUri?.let(Uri::parse)?.let { uri ->
            if (captured) vm.read(uri, hindi, true) else context.contentResolver.delete(uri, null, null)
        }
        cameraUri = null
    }

    Column(Modifier.fillMaxSize()) {
        SubHeader("Khata onboarding", vm.shop?.name ?: "Digitize a shop’s paper ledger") { nav.popBackStack() }
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if (vm.shop == null) {
                    OutlinedTextField(name, { name = it.take(160) }, modifier = Modifier.fillMaxWidth(),
                        singleLine = true, label = { Text("Shop name") })
                    Button(onClick = { vm.register(name) }, enabled = name.isNotBlank() && !vm.busy) { Text("Create shop") }
                } else {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilterChip(selected = !searchMode, onClick = { searchMode = false }, label = { Text("Scan page") })
                        FilterChip(selected = searchMode, onClick = { searchMode = true; vm.search(query) }, label = { Text("Find entries") })
                    }
                    if (searchMode) {
                        OutlinedTextField(query, { query = it.take(160) }, singleLine = true, modifier = Modifier.fillMaxWidth(),
                            label = { Text("Name, date, amount or note") },
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                            keyboardActions = KeyboardActions(onSearch = { vm.search(query) }))
                        Button(onClick = { vm.search(query) }, enabled = !vm.busy) {
                            Icon(Icons.Filled.Search, null)
                            Spacer(Modifier.width(6.dp))
                            Text("Search saved khata")
                        }
                        vm.matches?.let { results ->
                            if (results.entries.isEmpty() && results.pages.isEmpty()) Text("No matching khata records.")
                            results.entries.forEach { entry ->
                                VCard(Modifier.fillMaxWidth()) {
                                    if (entry.party.isNotBlank()) Text(entry.party, style = MaterialTheme.typography.titleSmall)
                                    if (entry.details.isNotBlank()) Text(entry.details)
                                    val caption = listOf(entry.entryDate, entry.amount.takeIf(String::isNotBlank)?.let { "₹$it" }.orEmpty(),
                                        entry.direction).filter(String::isNotBlank).joinToString(" · ")
                                    if (caption.isNotBlank()) Text(caption, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                            if (results.pages.isNotEmpty()) Text("Matching page text", style = MaterialTheme.typography.titleMedium)
                            results.pages.forEach { page ->
                                VCard(Modifier.fillMaxWidth()) { Text(page.text) }
                            }
                        }
                    } else {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            FilterChip(selected = !hindi, onClick = { hindi = false }, label = { Text("Latin script") })
                            FilterChip(selected = hindi, onClick = { hindi = true }, label = { Text("हिन्दी") })
                        }
                        val canScan = !vm.busy && vm.text.isBlank() && vm.entries.isEmpty() && cameraUri == null
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            FilledTonalButton(enabled = canScan, onClick = {
                                runCatching {
                                    val uri = khataCameraUri(context)
                                    cameraUri = uri.toString()
                                    takePhoto.launch(uri)
                                }.onFailure {
                                    cameraUri?.let(Uri::parse)?.let { context.contentResolver.delete(it, null, null) }
                                    cameraUri = null
                                    vm.error = "Could not open the camera. Choose a photo instead."
                                }
                            }) {
                                Icon(Icons.Filled.CameraAlt, null)
                                Spacer(Modifier.width(6.dp))
                                Text("Take photo")
                            }
                            FilledTonalButton(enabled = canScan, onClick = {
                                pick.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                            }) {
                                Icon(Icons.Filled.Photo, null)
                                Spacer(Modifier.width(6.dp))
                                Text("Choose photo")
                            }
                        }
                        if (vm.saved) Text("Page saved. You can find it under Find entries.")
                        if (!canScan && !vm.busy) Text("Review the draft and save or discard it before scanning another page.",
                            style = MaterialTheme.typography.bodySmall)
                        OutlinedTextField(vm.text, { vm.text = it.take(16000) }, modifier = Modifier.fillMaxWidth(),
                            label = { Text("Recognized page text") }, minLines = 3, maxLines = 8, enabled = !vm.busy)
                        vm.entries.forEachIndexed { index, entry ->
                            KhataEntryEditor(entry, enabled = !vm.busy, onChange = { vm.entries[index] = it },
                                onRemove = { vm.entries.removeAt(index) })
                        }
                        TextButton(onClick = { vm.entries.add(KhataEntry()) }, enabled = !vm.busy && vm.entries.size < 100) {
                            Icon(Icons.Filled.Add, null)
                            Spacer(Modifier.width(6.dp))
                            Text("Add transaction")
                        }
                        val hasDraft = vm.text.isNotBlank() || vm.entries.isNotEmpty()
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { vm.save() }, enabled = hasDraft && !vm.busy) { Text("Save reviewed page") }
                            if (hasDraft) TextButton(onClick = vm::discard,
                                enabled = !vm.busy) { Text("Discard draft") }
                        }
                    }
                }
                if (vm.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                vm.error?.let { Text(it, color = V.NegText) }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun KhataEntryEditor(entry: KhataEntry, enabled: Boolean, onChange: (KhataEntry) -> Unit, onRemove: () -> Unit) {
    VCard(Modifier.fillMaxWidth(), padding = 12.dp) {
        OutlinedTextField(entry.party, { onChange(entry.copy(party = it.take(160))) }, label = { Text("Name") },
            modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = enabled)
        OutlinedTextField(entry.details, { onChange(entry.copy(details = it.take(1000))) }, label = { Text("Particulars") },
            modifier = Modifier.fillMaxWidth(), maxLines = 3, enabled = enabled)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(entry.entryDate, { onChange(entry.copy(entryDate = it.take(40))) }, label = { Text("Date") },
                modifier = Modifier.weight(1f), singleLine = true, enabled = enabled)
            OutlinedTextField(entry.amount, { onChange(entry.copy(amount = it.take(30))) }, label = { Text("Amount (₹)") },
                modifier = Modifier.weight(1f), singleLine = true, enabled = enabled,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
        }
        var typeOpen by remember { mutableStateOf(false) }
        ExposedDropdownMenuBox(expanded = typeOpen, onExpandedChange = { if (enabled) typeOpen = it }) {
            OutlinedTextField(entry.direction.ifBlank { "Unspecified" }, {}, readOnly = true, label = { Text("Type") },
                enabled = enabled, trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(typeOpen) },
                modifier = Modifier.fillMaxWidth().menuAnchor(), singleLine = true)
            ExposedDropdownMenu(expanded = typeOpen, onDismissRequest = { typeOpen = false }) {
                listOf("", "Debit", "Credit", "Due", "Paid").forEach { direction ->
                    DropdownMenuItem(text = { Text(direction.ifBlank { "Unspecified" }) },
                        onClick = { onChange(entry.copy(direction = direction)); typeOpen = false })
                }
            }
        }
        TextButton(onClick = onRemove, enabled = enabled) { Text("Remove transaction") }
    }
}
