package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.R0
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.goTab
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

// ===================== Call confirmation sheet =====================
data class CallTarget(val purpose: String, val targetId: String, val title: String, val supplierOrder: SupplierOrderCall? = null)

class CallSheetViewModel(private val c: AppContainer, val t: CallTarget) : ViewModel() {
    var phone by mutableStateOf(t.supplierOrder?.recipientPhone ?: c.session.testPhone)
    var preview by mutableStateOf<UiState<CallPreview>>(UiState.Loading)
    var placing by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)

    init {
        viewModelScope.launch {
            if (phone.isBlank()) c.repo.call { health() }.onSuccess { phone = it.defaultTestPhone ?: ""; c.session.testPhone = phone }
            loadPreview()
        }
    }

    private fun req(confirm: Boolean): CallRequest {
        val u = c.session.user.value
        return CallRequest(t.purpose, t.targetId, phone.ifBlank { "+910000000000" }, confirm, u?.name, u?.businessName)
    }

    fun loadPreview() = viewModelScope.launch {
        preview = UiState.Loading
        c.repo.call { t.supplierOrder?.let { previewSupplierOrderCall(it) } ?: callPreview(req(false)) }
            .fold({ preview = UiState.Success(it) }, { preview = UiState.Error(it.message ?: "") })
    }

    fun place(onPlaced: (CallRecord) -> Unit) {
        if (placing || (preview as? UiState.Success)?.data?.canCall != true) return
        if (!Regex("^\\+[1-9]\\d{7,14}$").matches(phone.replace(" ", ""))) { error = "Enter the number in +91XXXXXXXXXX format"; return }
        placing = true; error = null
        if (t.supplierOrder == null) c.session.testPhone = phone.replace(" ", "")
        viewModelScope.launch {
            c.repo.call { t.supplierOrder?.let { submitSupplierOrderCall(it.copy(confirm = true)) }
                ?: call(req(true).copy(phone = phone.replace(" ", ""))) }
                .onSuccess {
                    placing = false
                    if (it.status == "FAILED") error = "${it.provider ?: "Call provider"}: ${it.error}"
                    else {
                        com.vyapaar.ai.excel.ExcelSyncService.track(c.appContext, it.id)
                        onPlaced(it)
                    }
                }
                .onFailure { placing = false; error = it.message }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CallSheet(target: CallTarget, onDismiss: () -> Unit, onPlaced: (CallRecord) -> Unit) {
    val c = LocalContainer.current
    val vm: CallSheetViewModel = viewModel(key = "call-${target.purpose}-${target.targetId}-${target.supplierOrder?.hashCode()}") { CallSheetViewModel(c, target) }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = V.Surface) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 32.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(target.title, style = MaterialTheme.typography.titleLarge)
            when (val p = vm.preview) {
                UiState.Loading -> LoadingBox("Preparing call details…")
                is UiState.Error -> ErrorBox(p.message) { vm.loadPreview() }
                is UiState.Success -> {
                    Tag(p.data.agent)
                    VCard(padding = 12.dp) {
                        Text("What the agent will know", style = MaterialTheme.typography.titleSmall)
                        p.data.userData.forEach { (k, v) -> KeyValue(k.replace('_', ' '), v) }
                    }
                    if (!p.data.canCall) {
                        Text("Calling is unavailable", style = MaterialTheme.typography.titleSmall.copy(color = V.NegText))
                        val reasons = listOfNotNull(p.data.blockedReason) + p.data.configBlockers.orEmpty()
                        reasons.ifEmpty { listOf(p.data.warning) }.forEach { reason ->
                            Text(reason, style = MaterialTheme.typography.bodySmall.copy(color = V.NegText))
                        }
                        OutlinePill("Refresh connection", trailing = Icons.Filled.Refresh) { vm.loadPreview() }
                    }
                }
            }
            OutlinedTextField(vm.phone, { vm.phone = it }, label = { Text("Number to call (E.164)") }, singleLine = true, readOnly = target.supplierOrder != null,
                leadingIcon = { Icon(Icons.Filled.Phone, null, tint = V.Primary) },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth())
            vm.error?.let { Text(it, style = MaterialTheme.typography.bodyMedium.copy(color = V.NegText)) }
            val providerName = if (target.purpose == "COLLECTION") "ElevenLabs–Twilio" else "Bolna"
            Text(if (target.supplierOrder != null) "Confirm to call the supplier through $providerName."
                else "A real phone call will be requested through $providerName when you confirm. Use a consenting test recipient.", style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(onClick = onDismiss, shape = RoundedCornerShape(50), modifier = Modifier.weight(1f).height(46.dp)) { Text("Cancel") }
                PillButton(if (vm.placing) "Placing…" else "Confirm & call", Icons.Filled.Call, Modifier.weight(1f), enabled = !vm.placing && (vm.preview as? UiState.Success)?.data?.canCall == true) { vm.place(onPlaced) }
            }
        }
    }
}

@Composable
private fun rememberCallSheet(nav: NavHostController): MutableState<CallTarget?> {
    val s = remember { mutableStateOf<CallTarget?>(null) }
    s.value?.let { t -> CallSheet(t, onDismiss = { s.value = null }, onPlaced = { s.value = null; nav.goTab(R0.CALLS) }) }
    return s
}

// ===================== Suppliers (Aarav) =====================
@Composable
fun SuppliersScreen(nav: NavHostController) {
    var q by remember { mutableStateOf("") }
    val vm = rememberLoader("suppliers") { call { suppliers("") } }
    val st by vm.state.collectAsState()
    Column(Modifier.fillMaxSize()) {
        SubHeader("Supplier Intelligence", "Aarav · Bolna supplier calls") { nav.popBackStack() }
        Sheet {
            Box(Modifier.padding(16.dp)) { SearchField(q, { q = it }, "Search suppliers or category") }
            StateHost(st, { vm.load() }, empty = { it.isEmpty() }) { all ->
                val list = all.filter { q.isBlank() || it.name.contains(q, true) || it.category.contains(q, true) || it.contactPerson.contains(q, true) }
                LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(list, key = { it.supplierId }) { s ->
                        VCard(padding = 14.dp, onClick = { nav.navigate("supplier/${s.supplierId}") }) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                IconBadge(Icons.Filled.LocalShipping, V.Indigo, V.IndigoBg, 34.dp)
                                Spacer(Modifier.width(12.dp))
                                Column(Modifier.weight(1f)) {
                                    Text(s.name, style = MaterialTheme.typography.titleSmall)
                                    Text("${s.contactPerson} · ${s.category}", style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                }
                                Column(horizontalAlignment = Alignment.End) {
                                    Text(inrShort(s.totalSpend), style = MaterialTheme.typography.titleSmall)
                                    Text("${s.poCount} POs", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
                                }
                            }
                            Spacer(Modifier.height(6.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                val (f, b) = if (s.reliability >= 7) V.PosText to V.PosBg else if (s.reliability >= 5) V.Forest to V.YellowBg else V.NegText to V.NegBg
                                Tag("Reliability ${s.reliability}/10", f, b)
                                s.lastPo?.let { Tag("Last PO $it", V.Muted, V.Surface) }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun SupplierDetailScreen(nav: NavHostController, id: String) {
    val vm = rememberLoader("supplier-$id") { call { supplier(id) } }
    val st by vm.state.collectAsState()
    val sheet = rememberCallSheet(nav)
    Column(Modifier.fillMaxSize()) {
        SubHeader((st as? UiState.Success)?.data?.name ?: "Supplier", id) { nav.popBackStack() }
        Sheet {
            StateHost(st, { vm.load() }) { s ->
                Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    VCard {
                        KeyValue("Contact", s.contactPerson); KeyValue("Category", s.category); KeyValue("Phone (dataset)", s.phone)
                        KeyValue("Email", s.email); KeyValue("Reliability", "${s.reliability}/10"); KeyValue("Total spend", inr(s.totalSpend))
                    }
                    if (s.lowStock.isNotEmpty()) {
                        Text("Low stock from this supplier (${s.lowStock.size})", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) { s.lowStock.forEach { p -> KeyValue(p.name, "${p.stock} / reorder ${p.reorderPoint}") } }
                    }
                    Text("Purchase orders", style = MaterialTheme.typography.titleMedium)
                    s.purchaseOrders.take(15).forEach { po ->
                        VCard(padding = 12.dp) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text("${po["PO_ID"]} · ${po["ProductName"] ?: ""}", style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text("${po["PODate"]} · qty ${po["QuantityOrdered"]} · ${inr(po["TotalAmountSpent"]?.toDoubleOrNull() ?: 0.0)}", style = MaterialTheme.typography.bodySmall)
                                }
                                FilledTonalIconButton(onClick = { sheet.value = CallTarget("SUPPLIER", po["PO_ID"] ?: "", "Call via Aarav · ${po["PO_ID"]}") },
                                    colors = IconButtonDefaults.filledTonalIconButtonColors(containerColor = V.LimeSoft)) {
                                    Icon(Icons.Filled.Call, "Call via Aarav", tint = V.Forest)
                                }
                            }
                        }
                    }
                    if (s.interactions.isNotEmpty()) {
                        Text("Interaction history", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) {
                            s.interactions.take(10).forEach { i -> TimelineRow(i["Date"] ?: "", "${i["EventType"] ?: ""} · ${i["Channel"] ?: ""}", i["Notes"]) }
                        }
                    }
                    if (s.calls.isNotEmpty()) { Text("Aarav calls", style = MaterialTheme.typography.titleMedium); s.calls.forEach { CallRow(it) {} } }
                }
            }
        }
    }
}

@Composable
fun TimelineRow(date: String, title: String, notes: String?) {
    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Box(Modifier.padding(top = 5.dp).size(8.dp).clip(RoundedCornerShape(50)).background(V.Lime))
        Spacer(Modifier.width(10.dp))
        Column {
            Text(title, style = MaterialTheme.typography.titleSmall)
            Text(date + (notes?.let { " · $it" } ?: ""), style = MaterialTheme.typography.bodySmall)
        }
    }
}

// ===================== Collections (Kartikey / ElevenLabs) =====================
@Composable
fun CollectionsScreen(nav: NavHostController) {
    var filter by remember { mutableStateOf("high") }
    var q by remember { mutableStateOf("") }
    val vm = rememberLoader("col-$filter") { call { collections(filter, "") } }
    val st by vm.state.collectAsState()
    Column(Modifier.fillMaxSize()) {
        SubHeader("Collection Agent", "Kartikey · ElevenLabs–Twilio follow-ups") { nav.popBackStack() }
        Sheet {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                SearchField(q, { q = it }, "Search customer, shop or invoice")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("high" to "High risk", "overdue" to "Overdue", "all" to "All").forEach { (k, l) -> OutlinePill(l, filter == k) { filter = k } }
                }
            }
            StateHost(st, { vm.load() }, empty = { it.items.isEmpty() }, emptyText = "No receivables in this filter") { d ->
                val list = d.items.filter { q.isBlank() || it.customerName.contains(q, true) || it.shopName.contains(q, true) || it.invoiceId.contains(q, true) }
                LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    item {
                        VCard {
                            Text("Outstanding", style = MaterialTheme.typography.bodySmall)
                            Text(inr(d.total), style = MaterialTheme.typography.headlineSmall)
                            Text("${d.count} invoices · as of ${d.meta.asOf}", style = MaterialTheme.typography.bodySmall)
                            Text(d.meta.note, style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
                        }
                    }
                    items(list, key = { it.invoiceId }) { r ->
                        val (f, b) = riskColors(r.riskTier)
                        VCard(padding = 14.dp, onClick = { nav.navigate("collection/${r.invoiceId}") }) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(r.shopName, style = MaterialTheme.typography.titleSmall)
                                    Text("${r.customerName} · ${r.invoiceId}", style = MaterialTheme.typography.bodySmall)
                                }
                                Column(horizontalAlignment = Alignment.End) {
                                    Text(inr(r.amount), style = MaterialTheme.typography.titleSmall)
                                    Text(if (r.daysOverdue > 0) "${r.daysOverdue} days overdue" else "Not overdue at snapshot", style = MaterialTheme.typography.labelSmall.copy(color = if (r.daysOverdue > 0) V.NegText else V.Muted))
                                }
                            }
                            Spacer(Modifier.height(6.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                Tag("${r.riskTier ?: "Unrated"} risk", f, b); r.preferredChannel?.let { Tag(it, V.Muted, V.Surface) }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun CollectionDetailScreen(nav: NavHostController, id: String) {
    val vm = rememberLoader("colx-$id") { call { collection(id) } }
    val st by vm.state.collectAsState()
    val sheet = rememberCallSheet(nav)
    Column(Modifier.fillMaxSize()) {
        SubHeader((st as? UiState.Success)?.data?.shopName ?: "Invoice", id) { nav.popBackStack() }
        Sheet {
            StateHost(st, { vm.load() }) { d ->
                Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    VCard {
                        Text("Amount due", style = MaterialTheme.typography.bodySmall)
                        Text(inr(d.amount, 2), style = MaterialTheme.typography.headlineMedium)
                        Spacer(Modifier.height(6.dp))
                        KeyValue("Customer", d.customerName); KeyValue("Invoice date", d.invoiceDate); KeyValue("Due date", d.dueDate)
                        KeyValue("Days overdue", d.daysOverdue.toString()); KeyValue("Risk tier", d.riskTier ?: "-"); KeyValue("Preferred channel", d.preferredChannel ?: "-")
                        d.riskProfile?.let { rp ->
                            KeyValue("Credit limit", inr(rp["CreditLimit"]?.toDoubleOrNull() ?: 0.0))
                            KeyValue("Reliability score", rp["PaymentReliabilityScore"] ?: "-")
                            KeyValue("Overdue invoices", rp["OverdueInvoices"] ?: "-")
                        }
                        Spacer(Modifier.height(10.dp))
                        PillButton(if (d.optedOut) "Customer opted out" else "Call via Kartikey", Icons.Filled.Call, Modifier.fillMaxWidth(), enabled = !d.optedOut && d.amount > 0) {
                            sheet.value = CallTarget("COLLECTION", d.invoiceId, "Collection call · ${d.shopName}")
                        }
                    }
                    d.meta?.let { SourceNote("Collection snapshot ${it.asOf}. ${it.note}") }
                    d.promises?.takeIf { it.isNotEmpty() }?.let { rows ->
                        Text("Supplied promises (not proof of payment)", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) { rows.forEach { p -> TimelineRow(p["PromisedPaymentDate"] ?: "", "${p["Outcome"]} · ${p["PromisedAmount"]} INR", "Logged ${p["PromiseLoggedDate"]}; supplied history may follow the snapshot") } }
                    }
                    d.payments?.takeIf { it.isNotEmpty() }?.let { rows ->
                        Text("Generated payment references (demo)", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) { rows.forEach { p -> TimelineRow(p["PaymentDate"] ?: "", "${p["AmountPaid"]} INR · ${p["PaymentMode"]}", p["ReferenceNo"]) } }
                    }
                    d.historicalCallLogs?.takeIf { it.isNotEmpty() }?.let { rows ->
                        Text("Generated historical call logs", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) { rows.take(10).forEach { p -> TimelineRow(p["Date"] ?: "", p["CallOutcome"] ?: "", p["Summary"]) } }
                    }
                    d.outcomes?.takeIf { it.isJsonArray && it.asJsonArray.size() > 0 }?.let {
                        Text("Recorded follow-up reports (not reconciled)", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) { Text(it.toString(), style = MaterialTheme.typography.bodySmall) }
                    }
                    if (d.interactions.isNotEmpty()) {
                        Text("Follow-up history", style = MaterialTheme.typography.titleMedium)
                        VCard(padding = 12.dp) {
                            d.interactions.forEach { i -> TimelineRow(i["Date"] ?: "", "${i["ActionType"] ?: ""} · ${i["Channel"] ?: ""}", listOfNotNull(i["Notes"], i["Status"]).joinToString(" · ")) }
                        }
                    }
                    if (d.calls.isNotEmpty()) { Text("Live-provider collection calls", style = MaterialTheme.typography.titleMedium); d.calls.forEach { CallRow(it) {} } }
                }
            }
        }
    }
}

// ===================== Ledger (Priya) =====================
@Composable
fun LedgerScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val vm: LedgerViewModel = viewModel { LedgerViewModel(c) }
    val st = vm.state
    val sheet = rememberCallSheet(nav)
    var tab by remember { mutableStateOf(0) }
    var addStatement by remember { mutableStateOf(false) }
    val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    LaunchedEffect(owner) {
        owner.lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.STARTED) {
            while (isActive) { delay(4000); vm.load(silent = true) }
        }
    }
    if (addStatement) AlertDialog(onDismissRequest = { if (!vm.saving) addStatement = false },
        title = { Text("Add a Ledger statement") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Record a clear name and amount owed to you. The entry will be marked Needs review.")
                OutlinedTextField(vm.statement, { vm.statement = it.take(2000) }, label = { Text("Name owes me amount rupees") }, minLines = 3, modifier = Modifier.fillMaxWidth())
                vm.entryError?.let { Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall) }
            }
        }, confirmButton = { TextButton(onClick = { vm.recordStatement { addStatement = false } }, enabled = !vm.saving && vm.statement.isNotBlank()) { Text(if (vm.saving) "Saving…" else "Save entry") } },
        dismissButton = { TextButton(onClick = { addStatement = false }, enabled = !vm.saving) { Text("Cancel") } })
    Column(Modifier.fillMaxSize()) {
        SubHeader("Ledger Agent", "Priya · calls you to update the books") { nav.popBackStack() }
        Sheet {
            StateHost(st, { vm.load() }) { l ->
                LazyColumn(contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    item {
                        VCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                IconBadge(Icons.Filled.PostAdd, V.Primary, V.LimeSoft)
                                Spacer(Modifier.width(10.dp))
                                Column(Modifier.weight(1f)) {
                                    Text("New entries", style = MaterialTheme.typography.titleLarge)
                                    Text("From your voice and statements", style = MaterialTheme.typography.bodySmall)
                                }
                                Tag((l.newEntryCount ?: l.newEntries.orEmpty().size).toString())
                            }
                            Spacer(Modifier.height(8.dp))
                            Text("Say a person's name and the amount they owe you through the Home mic, Boss voice or Priya's call. New notes appear here, separate from recorded book balances.", style = MaterialTheme.typography.bodySmall)
                            Spacer(Modifier.height(10.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinePill("Add statement", trailing = Icons.Filled.Add) { addStatement = true }
                                OutlinePill("Refresh", trailing = Icons.Filled.Refresh) { vm.load(silent = true) }
                            }
                            if (l.newEntries == null) { Spacer(Modifier.height(6.dp)); Text("Restart the updated backend to enable voice entries.", color = V.NegText, style = MaterialTheme.typography.bodySmall) }
                            else if (l.newEntries.isEmpty()) { Spacer(Modifier.height(6.dp)); Text("No new voice entries yet.", style = MaterialTheme.typography.bodySmall) }
                            vm.refreshError?.let { Spacer(Modifier.height(6.dp)); Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall) }
                        }
                    }
                    items(l.newEntries.orEmpty(), key = { "voice-${it.id}" }) { e ->
                        VCard(padding = 14.dp) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(e.party, style = MaterialTheme.typography.titleMedium)
                                    Text("Receivable · User-stated", style = MaterialTheme.typography.bodySmall)
                                }
                                Text(inr(e.amount, if (e.amount % 1.0 == 0.0) 0 else 2), style = MaterialTheme.typography.titleMedium, color = V.Primary)
                            }
                            Spacer(Modifier.height(8.dp))
                            Tag("Needs review", V.Orange, V.OrangeBg)
                            Spacer(Modifier.height(8.dp))
                            Text(e.statement, style = MaterialTheme.typography.bodyMedium)
                            val source = when (e.source) { "BOSS_VOICE" -> "Boss voice"; "BOSS_CHAT" -> "Boss chat"; "BOLNA_PRIYA" -> "Priya call"; else -> "Your statement" }
                            val time = remember(e.createdAt) { runCatching { java.time.OffsetDateTime.parse(e.createdAt).atZoneSameInstant(java.time.ZoneId.systemDefault()).format(java.time.format.DateTimeFormatter.ofPattern("d MMM, h:mm a")) }.getOrDefault(e.createdAt) }
                            Spacer(Modifier.height(6.dp))
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("$source · $time", style = MaterialTheme.typography.labelSmall, color = V.Muted, modifier = Modifier.weight(1f))
                                TextButton(onClick = { vm.dismiss(e.id) }, enabled = vm.busyEntry == null) { Text(if (vm.busyEntry == e.id) "Dismissing…" else "Dismiss") }
                            }
                        }
                    }
                    item {
                        VCard {
                            Text("Books summary", style = MaterialTheme.typography.titleLarge)
                            Spacer(Modifier.height(6.dp))
                            KeyValue("Sales invoiced", inr(l.summary.salesInvoiced)); KeyValue("Purchases", inr(l.summary.purchases))
                            KeyValue("Expenses", inr(l.summary.expenses)); KeyValue("Net", inr(l.summary.net))
                            KeyValue("Pending entries", l.summary.pendingEntries.toString()); KeyValue("Last entry", l.summary.lastUpdateDate ?: "-")
                            Spacer(Modifier.height(10.dp))
                            PillButton("Ask Priya to call me", Icons.Filled.PhoneInTalk, Modifier.fillMaxWidth()) {
                                sheet.value = CallTarget("LEDGER", "ledger", "Ledger update call · Priya")
                            }
                        }
                    }
                    item {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinePill("Pending (${l.pending.size})", tab == 0) { tab = 0 }
                            OutlinePill("Recent entries", tab == 1) { tab = 1 }
                            OutlinePill("Priya calls (${l.calls.size})", tab == 2) { tab = 2 }
                        }
                    }
                    when (tab) {
                        0, 1 -> items(if (tab == 0) l.pending else l.entries) { e ->
                            VCard(padding = 12.dp) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Column(Modifier.weight(1f)) {
                                        Text("${e.type} · ${e.ref}", style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        Text("${e.date} · ${e.party}", style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                    Column(horizontalAlignment = Alignment.End) {
                                        if (e.credit > 0) Text("+" + inr(e.credit), style = MaterialTheme.typography.titleSmall.copy(color = V.PosText))
                                        if (e.debit > 0) Text("−" + inr(e.debit), style = MaterialTheme.typography.titleSmall.copy(color = V.NegText))
                                        val (f, b) = statusColors(e.status); Tag(e.status, f, b)
                                    }
                                }
                            }
                        }
                        else -> if (l.calls.isEmpty()) item { EmptyBox("No Priya calls yet") } else items(l.calls) { CallRow(it) {} }
                    }
                }
            }
        }
    }
}

// ===================== Calls center =====================
@Composable
fun CallsScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val user by c.session.user.collectAsState()
    val vm = rememberLoader("calls") { call { calls() } }
    val st by vm.state.collectAsState()
    var open by remember { mutableStateOf<CallRecord?>(null) }
    // poll while any call is still in progress
    LaunchedEffect(st) {
        val active = (st as? UiState.Success)?.data?.any { it.status !in setOf("COMPLETED", "FAILED", "NO_ANSWER", "BUSY", "SUBMISSION_UNKNOWN", "SUBMITTED_UNTRACKED") } == true
        if (active) { delay(5000); if (isActive) vm.load(silent = true) }
    }
    Column(Modifier.fillMaxSize()) {
        AppHeader(initials(user?.name), onSearch = { nav.goTab(R0.ADVISOR) }, onBell = { nav.navigate(R0.APPROVALS) }, onAvatar = { nav.goTab(R0.PROFILE) }, bellDot = false)
        Sheet {
            Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Calls", style = MaterialTheme.typography.headlineMedium)
                    Text("Kartikey: ElevenLabs · Aarav / Priya: Bolna", style = MaterialTheme.typography.bodySmall)
                }
                OutlinePill("Refresh", trailing = Icons.Filled.Refresh) { vm.load() }
            }
            StateHost(st, { vm.load() }, empty = { it.isEmpty() }, emptyText = "No calls yet. Start one from Collections, Suppliers or Ledger.") { list ->
                LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 110.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(list, key = { it.id }) { CallRow(it) { open = it } }
                }
            }
        }
    }
    open?.let { CallDetailDialog(it) { open = null } }
}

@Composable
fun CallRow(cr: CallRecord, onClick: () -> Unit) {
    val (f, b) = statusColors(cr.status)
    val (ic, tint, bg) = agentStyle(when (cr.purpose) { "COLLECTION" -> "collection"; "SUPPLIER" -> "supplier"; else -> "ledger" })
    VCard(padding = 14.dp, onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconBadge(ic, tint, bg, 34.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text("${cr.agent} · ${cr.provider ?: "Bolna (legacy)"}", style = MaterialTheme.typography.titleSmall)
                Text(cr.target?.get("label") ?: cr.phone, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("${cr.phone} · ${cr.createdAt.replace('T', ' ')}", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
            }
            Tag(cr.status.replace('_', ' '), f, b)
        }
        cr.error?.let { Text(it, style = MaterialTheme.typography.bodySmall.copy(color = V.NegText), maxLines = 2, overflow = TextOverflow.Ellipsis) }
    }
}

// ===================== Approvals =====================
class ApprovalsViewModel(private val c: AppContainer) : ViewModel() {
    var state by mutableStateOf<UiState<List<Approval>>>(UiState.Loading)
    var busy by mutableStateOf<String?>(null)
    init { load() }
    fun load() = viewModelScope.launch {
        c.repo.call { approvals() }.fold({ state = UiState.Success(it) }, { state = UiState.Error(it.message ?: "") })
    }
    fun decide(id: String, d: String) = viewModelScope.launch {
        busy = id
        c.repo.call { decide(id, DecisionRequest(d, c.session.user.value?.name)) }
        busy = null; load()
    }
}

@Composable
fun ApprovalsScreen(nav: NavHostController) {
    val c = LocalContainer.current
    val vm: ApprovalsViewModel = viewModel { ApprovalsViewModel(c) }
    var showAll by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        SubHeader("Approvals", "Actions proposed by your agents") { nav.popBackStack() }
        Sheet {
            Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinePill("Needs approval", !showAll) { showAll = false }; OutlinePill("All", showAll) { showAll = true }
            }
            StateHost(vm.state, { vm.load() }, empty = { l -> l.none { showAll || it.status == "Pending Approval" } }, emptyText = "All caught up") { all ->
                val list = all.filter { showAll || it.status == "Pending Approval" }
                LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(list, key = { it.actionId }) { a ->
                        val (f, b) = riskColors(a.riskTier)
                        val (sf, sb) = statusColors(a.status)
                        VCard(padding = 14.dp) {
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { Tag(a.agentType); Tag("${a.riskTier} risk", f, b); Tag(a.status, sf, sb) }
                            Spacer(Modifier.height(8.dp))
                            Text(a.actionType, style = MaterialTheme.typography.titleMedium)
                            Text("${a.entityName} · ${a.entityId} · ${a.proposedDate}", style = MaterialTheme.typography.bodySmall)
                            Spacer(Modifier.height(4.dp))
                            Text(a.reasoning, style = MaterialTheme.typography.bodyMedium.copy(color = V.Muted))
                            if (a.status == "Pending Approval") {
                                Spacer(Modifier.height(10.dp))
                                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    OutlinedButton(onClick = { vm.decide(a.actionId, "reject") }, enabled = vm.busy == null, shape = RoundedCornerShape(50), modifier = Modifier.weight(1f)) { Text("Reject", color = V.NegText) }
                                    PillButton("Approve", Icons.Filled.Check, Modifier.weight(1f), enabled = vm.busy == null) { vm.decide(a.actionId, "approve") }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
