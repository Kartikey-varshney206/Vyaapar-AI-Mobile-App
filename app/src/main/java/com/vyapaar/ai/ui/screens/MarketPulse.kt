package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

class MarketPulseViewModel(private val c: AppContainer) : ViewModel() {
    var state by mutableStateOf<UiState<MarketWatch>>(UiState.Loading)
    var submitting by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)
    private var fetching = false
    init { load() }
    fun load() {
        if (fetching) return
        fetching = true
        viewModelScope.launch {
            try { c.repo.call { marketWatch() }.fold({ state = UiState.Success(it) }, { if (state !is UiState.Success) state = UiState.Error(it.message ?: "Market watch unavailable") else error = it.message }) }
            finally { fetching = false }
        }
    }
    fun refresh(id: String? = null) {
        if (submitting || (state as? UiState.Success)?.data?.refreshJob?.status == "RUNNING") return
        submitting = true; error = null
        viewModelScope.launch {
            try { c.repo.call { refreshMarket(ResearchRequest(id, null)) }.onFailure { error = it.message }; load() }
            finally { submitting = false }
        }
    }
}

private fun fetchedTime(value: String): String = runCatching {
    OffsetDateTime.parse(value).atZoneSameInstant(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("d MMM, h:mm a"))
}.getOrDefault(value)

@Composable
internal fun MarketPulse() {
    val c = LocalContainer.current
    val vm: MarketPulseViewModel = viewModel { MarketPulseViewModel(c) }
    var query by rememberSaveable { mutableStateOf("") }
    var category by rememberSaveable { mutableStateOf("") }
    var visible by rememberSaveable { mutableIntStateOf(5) }
    var confirmCatalogRefresh by remember { mutableStateOf(false) }
    if (confirmCatalogRefresh) AlertDialog(onDismissRequest = { confirmCatalogRefresh = false },
        title = { Text("Refresh the full catalog?") },
        text = { Text("This searches ${(vm.state as? UiState.Success)?.data?.catalogTotal ?: 0} products and may consume Anakin credits. For a quick check, cancel and use a product's refresh icon instead.") },
        confirmButton = { TextButton(onClick = { confirmCatalogRefresh = false; vm.refresh() }) { Text("Refresh all") } },
        dismissButton = { TextButton(onClick = { confirmCatalogRefresh = false }) { Text("Cancel") } })
    LaunchedEffect(vm) {
        while (isActive) {
            val running = (vm.state as? UiState.Success)?.data?.refreshJob?.status == "RUNNING"
            delay(if (running) 3000 else 30000)
            vm.load() // Cache-only GET; does not make an Anakin search.
        }
    }
    Box(Modifier.padding(horizontal = 16.dp, vertical = 12.dp)) {
        VCard {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconBadge(Icons.Filled.TrendingUp, V.Primary, V.LimeSoft, 32.dp)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text("Market pulse", style = MaterialTheme.typography.titleLarge)
                    Text("Your products · Anakin source quotes", style = MaterialTheme.typography.bodySmall)
                }
                IconButton(onClick = { vm.load() }) { Icon(Icons.Filled.Refresh, "Reload market cache", tint = V.Primary) }
            }
            Spacer(Modifier.height(10.dp))
            when (val state = vm.state) {
                UiState.Loading -> Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp); Spacer(Modifier.width(10.dp)); Text("Loading your product watchlist…", style = MaterialTheme.typography.bodySmall)
                }
                is UiState.Error -> { Text(state.message, color = V.NegText, style = MaterialTheme.typography.bodySmall); OutlinePill("Retry") { vm.load() } }
                is UiState.Success -> {
                    val data = state.data
                    val running = data.refreshJob?.status == "RUNNING"
                    Text("${data.catalogTotal} catalog products · ${data.counts.quoted} with sourced quotes", style = MaterialTheme.typography.labelMedium, color = V.Muted)
                    Text("Refresh to fetch quotes. Catalog prices are separate; this is not a tick-by-tick feed.", style = MaterialTheme.typography.labelSmall, color = V.Muted)
                    Spacer(Modifier.height(10.dp))
                    SearchField(query, { query = it; visible = 5 }, "Find tomatoes, pulses or any product")
                    Spacer(Modifier.height(8.dp))
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinePill("All", category.isBlank()) { category = ""; visible = 5 }
                        data.products.map { it.category }.filter { it.isNotBlank() }.distinct().forEach { name ->
                            OutlinePill(name, category == name) { category = name; visible = 5 }
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    PillButton(if (running) "Updating ${data.refreshJob?.done}/${data.refreshJob?.total}" else if (vm.submitting) "Starting…" else "Refresh catalog quotes", Icons.Filled.Sync,
                        Modifier.fillMaxWidth(), enabled = data.anakinConfigured && !running && !vm.submitting) { confirmCatalogRefresh = true }
                    if (!data.anakinConfigured) Text("Anakin backend configuration is required.", style = MaterialTheme.typography.bodySmall, color = V.NegText)
                    data.refreshJob?.let { job ->
                        if (running) {
                            Spacer(Modifier.height(8.dp)); LinearProgressIndicator(progress = { job.done.toFloat() / job.total.coerceAtLeast(1) }, modifier = Modifier.fillMaxWidth())
                            job.lastProduct?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = V.Muted) }
                        }
                        if (job.status == "BLOCKED") Text(job.error ?: "Refresh stopped. Check Anakin availability before retrying.", style = MaterialTheme.typography.bodySmall, color = V.NegText)
                    }
                    val list = data.products.filter { (category.isBlank() || it.category == category) && (query.isBlank() || it.name.contains(query, true) || it.productId.contains(query, true) || it.category.contains(query, true)) }
                    if (list.isEmpty()) Text("No matching product in your catalog.", style = MaterialTheme.typography.bodySmall)
                    list.take(visible).forEach { product ->
                        Spacer(Modifier.height(10.dp)); HorizontalDivider(color = V.Line); Spacer(Modifier.height(10.dp))
                        MarketProductRow(product, !running && !vm.submitting && data.anakinConfigured) { vm.refresh(product.productId) }
                    }
                    if (list.size > visible) {
                        Spacer(Modifier.height(10.dp)); OutlinePill("Show more (${list.size - visible} remaining)") { visible += 10 }
                    }
                    vm.error?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = V.NegText) }
                }
            }
        }
    }
}

@Composable
private fun MarketProductRow(product: MarketProduct, enabled: Boolean, onRefresh: () -> Unit) {
    val uri = LocalUriHandler.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(product.name, style = MaterialTheme.typography.titleSmall)
            Text(product.category, style = MaterialTheme.typography.labelSmall, color = V.Muted)
        }
        IconButton(onClick = onRefresh, enabled = enabled) { Icon(Icons.Filled.Sync, "Fetch quote for ${product.name}", tint = if (enabled) V.Primary else V.Muted) }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Column {
            Text("Catalog price", style = MaterialTheme.typography.labelSmall, color = V.Muted)
            Text(product.catalogPrice?.let { inr(it, 2) } ?: "Not provided", style = MaterialTheme.typography.bodyMedium)
            product.catalogUnit?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = V.Muted) }
        }
        Column(horizontalAlignment = Alignment.End) {
            Text("Source quote", style = MaterialTheme.typography.labelSmall, color = V.Muted)
            Text(product.latestQuote?.let { inr(it.price, 2) } ?: "Not available", style = MaterialTheme.typography.titleMedium, color = V.Primary)
            product.change?.changePct?.let { DeltaChip(it) }
        }
    }
    product.latestQuote?.let { quote ->
        TextButton(onClick = { runCatching { uri.openUri(quote.url) } }, contentPadding = PaddingValues(0.dp)) {
            Icon(Icons.Filled.OpenInNew, null, Modifier.size(13.dp)); Spacer(Modifier.width(5.dp)); Text(quote.source ?: "Open quote source", maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelSmall)
        }
        Text("Verify brand / pack / unit on the source.", style = MaterialTheme.typography.labelSmall, color = V.Muted)
        quote.observedAt?.let { Text("Source date: ${fetchedTime(it)}", style = MaterialTheme.typography.labelSmall, color = V.Muted) }
    } ?: Text(when (product.status) { "ERROR" -> "Search needs attention"; "NO_QUOTE" -> "No clear rupee quote returned"; else -> "Not checked yet" }, style = MaterialTheme.typography.labelSmall, color = V.Muted)
    product.lastCheckedAt?.let { Text("Fetched: ${fetchedTime(it)}", style = MaterialTheme.typography.labelSmall, color = V.Muted) }
    product.lastError?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = V.NegText) }
}
