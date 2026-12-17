package com.vyapaar.ai.ui.screens

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.VyapaarRepository
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

// ===================== Price Advisor =====================
class PriceViewModel(private val repo: VyapaarRepository) : ViewModel() {
    var query by mutableStateOf("")
    var products by mutableStateOf<UiState<List<Product>>>(UiState.Loading)
    var selected by mutableStateOf<Product?>(null)
    var research by mutableStateOf<UiState<Research>?>(null)
    private var searchJob: Job? = null

    init { search() }

    fun onQuery(q: String) { query = q; searchJob?.cancel(); searchJob = viewModelScope.launch { delay(300); search() } }

    fun search() = viewModelScope.launch {
        products = UiState.Loading
        repo.call { products(query, 40) }.fold({ products = UiState.Success(it) }, { products = UiState.Error(it.message ?: "") })
    }

    fun run(p: Product) {
        selected = p; research = UiState.Loading
        viewModelScope.launch {
            repo.call { research(ResearchRequest(p.productId, null)) }
                .fold({ research = UiState.Success(it) }, { research = UiState.Error(it.message ?: "Research failed") })
        }
    }
}

@Composable
fun PriceAdvisorScreen(nav: NavHostController) {
    val repo = LocalContainer.current.repo
    val vm: PriceViewModel = viewModel { PriceViewModel(repo) }
    Column(Modifier.fillMaxSize()) {
        SubHeader("Price Advisor", "Live competitor prices · Anakin") { nav.popBackStack() }
        Sheet {
            val sel = vm.selected
            if (sel == null) {
                Column(Modifier.padding(16.dp)) {
                    SearchField(vm.query, vm::onQuery, "Search your products")
                    Text("Pick a product to research competitor prices on the web.", style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 8.dp))
                }
                StateHost(vm.products, { vm.search() }, empty = { it.isEmpty() }, emptyText = "No products match") { list ->
                    LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        items(list, key = { it.productId }) { p -> ProductRow(p) { vm.run(p) } }
                    }
                }
            } else {
                Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    ProductRow(sel) {}
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinePill("Change product") { vm.selected = null; vm.research = null }
                        OutlinePill("Re-run research", trailing = Icons.Filled.Refresh) { vm.run(sel) }
                    }
                    when (val r = vm.research) {
                        null, UiState.Loading -> LoadingBox("Anakin is searching the web for ${sel.name}…")
                        is UiState.Error -> ErrorBox(r.message) { vm.run(sel) }
                        is UiState.Success -> ResearchResult(r.data)
                    }
                }
            }
        }
    }
}

@Composable
private fun ProductRow(p: Product, onClick: () -> Unit) {
    VCard(onClick = onClick, padding = 14.dp) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconBadge(Icons.Filled.Sell, V.Orange, V.OrangeBg, 34.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(p.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("${p.category} · stock ${p.stock}", style = MaterialTheme.typography.bodySmall)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(inr(p.sellingPrice), style = MaterialTheme.typography.titleSmall)
                Text("your price", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
            }
        }
    }
}

@Composable
private fun ResearchResult(r: Research) {
    val ctx = LocalContext.current
    fun open(url: String?) { if (!url.isNullOrBlank()) runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } }
    r.summary?.let { s ->
        VCard {
            Text("Market comparison", style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("Lowest" to s.min, "Average" to s.avg, "Highest" to s.max, "Yours" to s.yourPrice).forEach { (l, v) ->
                    Column(Modifier.weight(1f)) {
                        Text(l, style = MaterialTheme.typography.labelSmall.copy(color = V.Muted)); Text(inr(v), style = MaterialTheme.typography.titleSmall)
                    }
                }
            }
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically) { Text("vs average ", style = MaterialTheme.typography.bodySmall); DeltaChip(s.diffVsAvgPct) }
            Spacer(Modifier.height(8.dp))
            Text(s.insight, style = MaterialTheme.typography.bodyMedium)
        }
    } ?: VCard {
        Text(if (r.status == "NO_RESULTS") "No prices found" else "No clear prices found", style = MaterialTheme.typography.titleMedium)
        Text(r.error ?: "Anakin returned ${r.sources.size} sources but no rupee prices in a plausible range were found in their text. Open the sources below to check manually.",
            style = MaterialTheme.typography.bodySmall)
    }
    if (r.offers.isNotEmpty()) {
        Text("Prices found (${r.offers.size})", style = MaterialTheme.typography.titleMedium)
        r.offers.forEach { o ->
            VCard(padding = 12.dp, onClick = { open(o.url) }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(o.source, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text("“${o.matchedText}”", style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    }
                    Text(inr(o.price), style = MaterialTheme.typography.titleMedium)
                }
            }
        }
    }
    if (r.sources.isNotEmpty()) {
        Text("Sources (${r.sources.size})", style = MaterialTheme.typography.titleMedium)
        r.sources.forEach { s ->
            VCard(padding = 12.dp, onClick = { open(s.url) }) {
                Text(s.title ?: s.url ?: "Source", style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(s.url ?: "", style = MaterialTheme.typography.labelSmall.copy(color = V.Primary), maxLines = 1, overflow = TextOverflow.Ellipsis)
                s.snippet?.let { Text(it, style = MaterialTheme.typography.bodySmall, maxLines = 3, overflow = TextOverflow.Ellipsis) }
                (s.lastUpdated ?: s.date)?.let { Text("Updated: $it", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted)) }
            }
        }
    }
    Text("${r.engine ?: "Anakin"} · ${r.completedAt ?: ""}\n${r.note ?: ""}", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
}

// ===================== Growth Simulator =====================
class GrowthViewModel(private val repo: VyapaarRepository) : ViewModel() {
    var baseline by mutableStateOf<UiState<Baseline>>(UiState.Loading)
    var pct by mutableFloatStateOf(10f)
    var category by mutableStateOf<String?>(null)
    var sim by mutableStateOf<UiState<Simulation>?>(null)

    init { loadBaseline() }

    fun loadBaseline() = viewModelScope.launch {
        baseline = UiState.Loading
        repo.call { baseline(null) }.fold({ baseline = UiState.Success(it) }, { baseline = UiState.Error(it.message ?: "") })
    }

    fun run() = viewModelScope.launch {
        sim = UiState.Loading
        repo.call { simulate(SimRequest(pct.toDouble(), category)) }.fold({ sim = UiState.Success(it) }, { sim = UiState.Error(it.message ?: "") })
    }
}

@Composable
fun GrowthScreen(nav: NavHostController) {
    val repo = LocalContainer.current.repo
    val vm: GrowthViewModel = viewModel { GrowthViewModel(repo) }
    Column(Modifier.fillMaxSize()) {
        SubHeader("Growth Simulator", "What-if on your real sales") { nav.popBackStack() }
        Sheet {
            StateHost(vm.baseline, { vm.loadBaseline() }) { b ->
                Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    VCard {
                        Text("Baseline (actual)", style = MaterialTheme.typography.titleMedium)
                        Text("${b.period?.firstOrNull() ?: ""} → ${b.period?.lastOrNull() ?: ""}", style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(8.dp))
                        KeyValue("Revenue", inr(b.revenue)); KeyValue("Gross profit", inr(b.grossProfit))
                        KeyValue("Gross margin", "%.1f%%".format(b.grossMarginPct)); KeyValue("Units sold", "%,d".format(b.units))
                    }
                    VCard {
                        Text("Price change", style = MaterialTheme.typography.titleMedium)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text((if (vm.pct > 0) "+" else "") + "%.0f%%".format(vm.pct), style = MaterialTheme.typography.headlineMedium, modifier = Modifier.width(96.dp))
                            Slider(vm.pct, { vm.pct = Math.round(it).toFloat() }, valueRange = -30f..30f, steps = 59, modifier = Modifier.weight(1f),
                                colors = SliderDefaults.colors(thumbColor = V.Forest, activeTrackColor = V.Primary, inactiveTrackColor = V.LimeSoft))
                        }
                        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf(-20f, -10f, 10f, 20f).forEach { v -> OutlinePill((if (v > 0) "+" else "") + "${v.toInt()}%", selected = vm.pct == v) { vm.pct = v } }
                        }
                        Spacer(Modifier.height(10.dp))
                        Text("Category", style = MaterialTheme.typography.titleSmall)
                        Row(Modifier.horizontalScroll(rememberScrollState()).padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            OutlinePill("All", selected = vm.category == null) { vm.category = null }
                            b.categories.forEach { cat -> OutlinePill(cat.name, selected = vm.category == cat.id) { vm.category = cat.id } }
                        }
                        Spacer(Modifier.height(12.dp))
                        PillButton("Run simulation", Icons.Filled.PlayArrow, Modifier.fillMaxWidth()) { vm.run() }
                    }
                    when (val s = vm.sim) {
                        null -> {}
                        UiState.Loading -> LoadingBox("Simulating…")
                        is UiState.Error -> ErrorBox(s.message) { vm.run() }
                        is UiState.Success -> SimResult(s.data)
                    }
                    if (b.initiatives.isNotEmpty()) {
                        Text("Past growth initiatives", style = MaterialTheme.typography.titleMedium)
                        b.initiatives.take(6).forEach { i ->
                            VCard(padding = 12.dp) {
                                Text(i["Title"] ?: "", style = MaterialTheme.typography.titleSmall)
                                Text("${i["Status"] ?: ""} · target ${i["TargetValuePercent"] ?: "-"}% · actual ${i["ActualValuePercent"] ?: "-"}%", style = MaterialTheme.typography.bodySmall)
                                i["Notes"]?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SimResult(s: Simulation) {
    VCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Result", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            if (s.isEstimate) Tag("Simulated estimate", V.Forest, V.YellowBg)
        }
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            Column { Text("Revenue", style = MaterialTheme.typography.bodySmall); DeltaChip(s.change.revenuePct) }
            Column { Text("Gross profit", style = MaterialTheme.typography.bodySmall); DeltaChip(s.change.grossProfitPct) }
        }
        Spacer(Modifier.height(8.dp))
        CompareBar("Revenue", s.baseline.revenue, s.simulated.revenue)
        CompareBar("Gross profit", s.baseline.grossProfit, s.simulated.grossProfit)
        KeyValue("Units (actual → est.)", "%,d → %,d".format(s.baseline.units, s.simulated.units))
        KeyValue("Margin (actual → est.)", "%.1f%% → %.1f%%".format(s.baseline.grossMarginPct, s.simulated.grossMarginPct))
        Spacer(Modifier.height(8.dp))
        Text("Assumptions", style = MaterialTheme.typography.titleSmall)
        s.assumptions.forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
    }
}
