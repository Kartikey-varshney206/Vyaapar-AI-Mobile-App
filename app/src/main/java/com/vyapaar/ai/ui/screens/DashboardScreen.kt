package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.R0
import com.vyapaar.ai.data.model.Dashboard
import com.vyapaar.ai.data.model.SeriesPoint
import com.vyapaar.ai.goTab
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import java.time.LocalDate
import java.time.format.DateTimeFormatter

private val dayFmt = DateTimeFormatter.ofPattern("d MMM")

/** Group long series into at most [max] buckets (sums), so the chart stays readable. */
private fun bucket(series: List<SeriesPoint>, max: Int = 7): List<Triple<String, Double, Double>> {
    if (series.isEmpty()) return emptyList()
    val size = (series.size + max - 1) / max
    return series.chunked(size).map { c ->
        val lbl = runCatching { LocalDate.parse(c.first().date).format(dayFmt) }.getOrDefault(c.first().date)
        Triple(lbl, c.sumOf { it.revenue }, c.sumOf { it.grossProfit })
    }
}

@Composable
fun DashboardScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val user by c.session.user.collectAsState()
    val application = LocalContext.current.applicationContext as android.app.Application
    val voiceVm: AdvisorViewModel = viewModel(key = "home-boss-voice") { AdvisorViewModel(c, application) }
    ManageVoiceLifecycle(voiceVm)
    var period by rememberSaveable { mutableStateOf("all") }
    val vm = rememberLoader("dash-$period") { call { dashboard(period) } }
    val state by vm.state.collectAsState()
    val pending = (state as? UiState.Success)?.data?.pendingApprovals ?: 0

    Column(Modifier.fillMaxSize()) {
        AppHeader(initials(user?.name), onSearch = { nav.goTab(R0.ADVISOR) }, onBell = { nav.navigate(R0.APPROVALS) },
            onAvatar = { nav.goTab(R0.PROFILE) }, bellDot = pending > 0)
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 110.dp)) {
                Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 20.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Dashboard", style = MaterialTheme.typography.headlineMedium)
                        Text("Namaste, ${user?.name?.substringBefore(" ") ?: ""}", style = MaterialTheme.typography.bodySmall)
                    }
                    HomeVoiceButton(voiceVm)
                    Spacer(Modifier.width(8.dp))
                    OutlinePill("Ask AI") { nav.goTab(R0.ADVISOR) }
                }
                HomeVoicePanel(voiceVm)
                OwnerSupplySummary(nav)
                Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    VCard(padding = 12.dp, onClick = { nav.navigate(R0.ONBOARDING) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            IconBadge(Icons.Filled.MenuBook, V.Forest, V.LimeSoft, 34.dp)
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text("Khata onboarding", style = MaterialTheme.typography.titleSmall)
                                Text("Scan paper pages or find saved entries", style = MaterialTheme.typography.bodySmall)
                            }
                            Icon(Icons.Filled.ChevronRight, "Open khata", tint = V.Muted)
                        }
                    }
                }
                Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    VCard(padding = 12.dp, onClick = { nav.navigate(R0.EXCEL) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            IconBadge(Icons.Filled.TableView, V.Forest, V.LimeSoft, 34.dp)
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text("Excel Files", style = MaterialTheme.typography.titleSmall)
                                Text("Collections · Supplier quotes · Market prices", style = MaterialTheme.typography.bodySmall)
                            }
                            Icon(Icons.Filled.ChevronRight, "Open Excel files", tint = V.Muted)
                        }
                    }
                }
                HomeProductPrices { nav.navigate(R0.PRODUCT_PRICES) }
                Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("all" to "All period", "weekly" to "Last 7 days", "daily" to "Last day").forEach { (k, l) ->
                        OutlinePill(l, selected = period == k) { period = k }
                    }
                }
                StateHost(state, onRetry = { vm.load() }) { d -> DashboardBody(d, nav, period) }
            }
        }
    }
}

@Composable
private fun DashboardBody(d: Dashboard, nav: NavHostController, period: String) {
    val k = d.kpis.associateBy { it.key }
    Text("${d.period.label} · ${d.period.from} → ${d.period.to}", style = MaterialTheme.typography.labelMedium.copy(color = V.Muted), modifier = Modifier.padding(horizontal = 16.dp))
    Spacer(Modifier.height(10.dp))
    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            k["revenue"]?.let { KpiCard(it.label, inrShort(it.value), it.sub ?: it.vs, it.deltaPct, Icons.Filled.Payments, V.Orange, V.OrangeBg, Modifier.weight(1f)) }
            k["gross_profit"]?.let { KpiCard(it.label, inrShort(it.value), it.sub, it.deltaPct, Icons.Filled.TrendingUp, V.Primary, V.PosBg, Modifier.weight(1f), onClick = { nav.navigate(R0.GROWTH) }) }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            k["pending"]?.let { KpiCard("Pending Dues", inrShort(it.value), it.sub, it.deltaPct, Icons.Filled.AccountBalanceWallet, V.NegText, V.NegBg, Modifier.weight(1f), onClick = { nav.navigate(R0.COLLECTIONS) }) }
            k["low_stock"]?.let { KpiCard("Low Stock", it.display, it.sub, it.deltaPct, Icons.Filled.Inventory2, V.Indigo, V.IndigoBg, Modifier.weight(1f), onClick = { nav.navigate(R0.SUPPLIERS) }) }
        }
    }
    Spacer(Modifier.height(14.dp))
    // analytics card
    val b = bucket(d.series)
    Box(Modifier.padding(horizontal = 16.dp)) {
        VCard {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Sales Analytics", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                IconBadge(Icons.Filled.BarChart, V.Forest, V.LimeSoft, 32.dp)
            }
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Tag("Revenue (top)", V.Forest, V.LimeSoft); Tag("Gross profit (bottom)", V.Muted, V.Line)
            }
            Spacer(Modifier.height(14.dp))
            if (b.size >= 2) {
                val hi = b.indices.maxByOrNull { b[it].second } ?: 0
                HatchedBandChart(b.map { it.second }, b.map { it.third }, b.map { it.first }, hi, inrShort(b[hi].second))
                if (d.series.size > b.size) Text("Grouped into ${b.size} periods of ~${(d.series.size + 6) / 7} sale days", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted), modifier = Modifier.padding(top = 6.dp))
            } else EmptyBox(if (period == "all") "No sales in this period" else "Only ${d.series.size} sale day in this window — switch to All period")
        }
    }
    SectionTitle("Agents", "See all") { nav.goTab(R0.AGENTS) }
    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        d.agents.forEach { a ->
            val (ic, tint, bg) = agentStyle(a.key)
            Column(Modifier.width(132.dp).clip(RoundedCornerShape(20.dp)).background(Color.White).clickable { nav.navigate(agentRoute(a.key)) }.padding(12.dp)) {
                IconBadge(ic, tint, bg, 32.dp)
                Spacer(Modifier.height(8.dp))
                Text(a.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(a.tech, style = MaterialTheme.typography.labelSmall.copy(color = V.Muted), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
    SectionTitle("Top products")
    Box(Modifier.padding(horizontal = 16.dp)) {
        VCard {
            d.topProducts.forEachIndexed { i, p ->
                Row(Modifier.fillMaxWidth().padding(vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(28.dp).clip(CircleShape).background(if (i == 0) V.Lime else V.Surface), contentAlignment = Alignment.Center) {
                        Text("${i + 1}", style = MaterialTheme.typography.labelMedium.copy(fontWeight = FontWeight.Bold))
                    }
                    Spacer(Modifier.width(10.dp))
                    Text(p.name, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(inrShort(p.revenue), style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
    if (d.pendingApprovals > 0) {
        Spacer(Modifier.height(12.dp))
        Box(Modifier.padding(horizontal = 16.dp)) {
            VCard(onClick = { nav.navigate(R0.APPROVALS) }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconBadge(Icons.Filled.Approval, V.Yellow, V.YellowBg, 34.dp)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text("${d.pendingApprovals} agent actions need approval", style = MaterialTheme.typography.titleSmall)
                        Text("Review what your agents propose", style = MaterialTheme.typography.bodySmall)
                    }
                    Icon(Icons.Filled.ChevronRight, null, tint = V.Muted)
                }
            }
        }
    }
    SourceNote("Source: ${d.meta.source} · as of ${d.meta.asOf}. ${d.meta.note}")
    d.collectionMeta?.let { SourceNote("Collections uses a separate snapshot: ${it.asOf}. ${it.note}") }
}

fun agentRoute(key: String) = when (key) {
    "price" -> R0.PRICE; "growth" -> R0.GROWTH; "supplier" -> R0.SUPPLIERS
    "collection" -> R0.COLLECTIONS; "ledger" -> R0.LEDGER; else -> R0.ADVISOR
}

fun agentStyle(key: String): Triple<ImageVector, Color, Color> = when (key) {
    "price" -> Triple(Icons.Filled.Sell, V.Orange, V.OrangeBg)
    "growth" -> Triple(Icons.Filled.QueryStats, V.Primary, V.PosBg)
    "supplier" -> Triple(Icons.Filled.LocalShipping, V.Indigo, V.IndigoBg)
    "collection" -> Triple(Icons.Filled.CurrencyRupee, V.NegText, V.NegBg)
    "ledger" -> Triple(Icons.Filled.MenuBook, V.Teal, V.TealBg)
    else -> Triple(Icons.Filled.GraphicEq, V.Forest, V.Lime)
}

private data class AgentInfo(val key: String, val name: String, val who: String, val tech: String, val desc: String)
private val agentInfos = listOf(
    AgentInfo("advisor", "AI Advisor", "Boss Agent", "ElevenLabs voice", "Talk or type. Routes your question to the right agent and answers with real numbers."),
    AgentInfo("price", "Price Advisor", "Market research", "Anakin web search", "Finds live competitor prices for your products and compares them with yours."),
    AgentInfo("growth", "Growth Simulator", "What-if", "Business data", "Simulate price changes and see the estimated impact on revenue and gross profit."),
    AgentInfo("supplier", "Supplier Intelligence", "Aarav", "Bolna voice call", "Supplier records, purchase orders, low stock — and PO follow-up calls by Aarav."),
    AgentInfo("collection", "Collection Agent", "Kartikey", "ElevenLabs–Twilio", "Supplied receivables, promises and histories. Kartikey records customer reports; payment verification and settlement approval stay with the owner."),
    AgentInfo("ledger", "Ledger Agent", "Priya", "Bolna voice call", "Ledger summary and pending entries — Priya calls you to update the books."),
)

@Composable
fun AgentsScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val user by c.session.user.collectAsState()
    Column(Modifier.fillMaxSize()) {
        AppHeader(initials(user?.name), onSearch = { nav.goTab(R0.ADVISOR) }, onBell = { nav.navigate(R0.APPROVALS) }, onAvatar = { nav.goTab(R0.PROFILE) }, bellDot = false)
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 100.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Your AI team", style = MaterialTheme.typography.headlineMedium)
                Text("Five specialists, coordinated by the AI Advisor.", style = MaterialTheme.typography.bodySmall)
                agentInfos.forEach { a ->
                    val (ic, tint, bg) = agentStyle(a.key)
                    VCard(onClick = { nav.navigate(agentRoute(a.key)) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            IconBadge(ic, tint, bg, 40.dp)
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text(a.name, style = MaterialTheme.typography.titleMedium)
                                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { Tag(a.who); Tag(a.tech, V.Muted, V.Surface) }
                            }
                            Icon(Icons.Filled.ChevronRight, null, tint = V.Muted)
                        }
                        Spacer(Modifier.height(8.dp))
                        Text(a.desc, style = MaterialTheme.typography.bodyMedium.copy(color = V.Muted))
                    }
                }
                VCard(onClick = { nav.navigate(R0.APPROVALS) }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(Icons.Filled.Approval, V.Yellow, V.YellowBg, 40.dp)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text("Approvals", style = MaterialTheme.typography.titleMedium)
                            Text("Actions proposed by agents waiting for you", style = MaterialTheme.typography.bodySmall)
                        }
                        Icon(Icons.Filled.ChevronRight, null, tint = V.Muted)
                    }
                }
            }
        }
    }
}
