package com.vyapaar.ai.ui.screens

import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.EventAvailable
import androidx.compose.material.icons.filled.Storefront
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.R0
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.goTab
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private const val AwaitingSupplier = "Awaiting supplier"
private val India = ZoneId.of("Asia/Kolkata")
private val DeliveryInput = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")
private val DeliveryDisplay = DateTimeFormatter.ofPattern("d MMM yyyy, h:mm a")

private fun deliveryLabel(value: String): String = runCatching {
    OffsetDateTime.parse(value).atZoneSameInstant(India).format(DeliveryDisplay) + " IST"
}.getOrDefault(value)

@Composable
private fun refreshSupplierState(reload: () -> Unit) {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val current by rememberUpdatedState(reload)
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                delay(15_000)
                current()
            }
        }
    }
}

@Composable
fun OwnerSupplySummary(nav: NavHostController) {
    val loader = rememberLoader("clover-owner-supply-summary") { call { portalSuppliers() to supplierOrders() } }
    refreshSupplierState { loader.load(silent = true) }
    val state by loader.state.collectAsState()
    val data = (state as? UiState.Success)?.data
    fun supplierSummary(): String = data?.first?.filterNot { it.existing }?.let { recent ->
        if (recent.isEmpty()) "No new suppliers yet"
        else "${recent.size} added · ${recent.count { it.onboarded }} onboarded"
    } ?: "View new and existing suppliers"
    fun ordersSummary(): String = data?.second?.let { orders ->
        val accepted = orders.filter { it.state == "Accepted" }
        val next = accepted.mapNotNull { it.deliveryAt }
            .mapNotNull { runCatching { OffsetDateTime.parse(it) }.getOrNull() }
            .filter { it.isAfter(OffsetDateTime.now()) }.minByOrNull { it.toInstant() }
        val counts = "${accepted.size} accepted · ${orders.count { it.state == AwaitingSupplier }} awaiting supplier"
        next?.let { "$counts\nNext delivery ${deliveryLabel(it.toString())}" } ?: counts
    } ?: "Review orders and supplier responses"
    Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        VCard(onClick = { nav.goTab(R0.SUPPLIERS) }) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconBadge(Icons.Filled.Storefront, V.Forest, V.LimeSoft, 34.dp)
                Spacer(Modifier.width(12.dp))
                Column { Text("New suppliers", style = MaterialTheme.typography.titleSmall); Text(supplierSummary(), style = MaterialTheme.typography.bodySmall) }
            }
        }
        VCard(onClick = { nav.navigate(R0.DELIVERIES) }) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconBadge(Icons.Filled.EventAvailable, V.Forest, V.LimeSoft, 34.dp)
                Spacer(Modifier.width(12.dp))
                Column { Text("Orders & deliveries", style = MaterialTheme.typography.titleSmall); Text(ordersSummary(), style = MaterialTheme.typography.bodySmall) }
            }
        }
    }
}

@Composable
fun SupplierDirectoryScreen(nav: NavHostController) {
    val app = LocalContainer.current
    val scope = rememberCoroutineScope()
    val loader = rememberLoader("clover-suppliers") { call { portalSuppliers() } }
    val state by loader.state.collectAsState()
    var name by rememberSaveable { mutableStateOf("") }
    var search by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var invitation by remember { mutableStateOf<Pair<PortalSupplier, String>?>(null) }
    var orderSupplier by remember { mutableStateOf<PortalSupplier?>(null) }
    var orderDetails by remember { mutableStateOf("") }
    var orderCall by remember { mutableStateOf<CallTarget?>(null) }
    orderCall?.let { target ->
        CallSheet(target, onDismiss = { orderCall = null }, onPlaced = { orderCall = null; nav.goTab(R0.CALLS) })
    }
    orderSupplier?.let { supplier ->
        AlertDialog(onDismissRequest = { orderSupplier = null }, title = { Text("Call ${supplier.name}") },
            text = { WorkspaceField("Proposed items and quantities", orderDetails, multiline = true) { orderDetails = it } },
            confirmButton = {
                TextButton(enabled = orderDetails.isNotBlank() && orderDetails.length <= 4000, onClick = {
                    supplier.profile?.phone?.let { phone ->
                        orderCall = CallTarget("SUPPLIER", supplier.id, "Call ${supplier.name}",
                            SupplierOrderCall(supplier.id, orderDetails.trim(), phone))
                    }
                    orderSupplier = null
                }) { Text("Review call") }
            }, dismissButton = { TextButton(onClick = { orderSupplier = null }) { Text("Cancel") } })
    }
    invitation?.let { (supplier, code) ->
        AlertDialog(onDismissRequest = { invitation = null }, title = { Text("Supplier invitation") },
            text = {
                SelectionContainer {
                    Text("${supplier.name}\nSupplier ID ${supplier.id}\nOne-time code ${code}\nExpires in 24 hours.")
                }
            }, confirmButton = { TextButton(onClick = { invitation = null }) { Text("Done") } })
    }
    Column(Modifier.fillMaxSize()) {
        SubHeader("Suppliers", "Clover Enterprise") { nav.goTab(R0.HOME) }
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 90.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                VCard {
                    Text("Add supplier", style = MaterialTheme.typography.titleMedium)
                    WorkspaceField("Company name", name) { name = it }
                    PillButton("Create supplier", enabled = name.isNotBlank() && !busy) {
                        busy = true
                        scope.launch {
                            app.repo.call { createSupplier(SupplierNameRequest(name.trim())) }
                                .onSuccess { name = ""; message = "Supplier added."; loader.load() }
                                .onFailure { message = it.message }
                            busy = false
                        }
                    }
                }
                message?.let { Text(it) }
                WorkspaceField("Search suppliers", search) { search = it }
                StateHost(state, onRetry = { loader.load() }) { suppliers ->
                    for ((existing, heading) in listOf(false to "New suppliers", true to "Existing suppliers")) {
                        Text(heading, style = MaterialTheme.typography.titleLarge)
                        val group = suppliers.filter { it.existing == existing &&
                            (it.name.contains(search.trim(), true) || it.id.contains(search.trim(), true)) }
                        if (group.isEmpty()) Text("No matching suppliers", color = V.Muted)
                        group.forEach { supplier ->
                            VCard {
                                Text(supplier.name, style = MaterialTheme.typography.titleMedium)
                                Text("${supplier.id} · ${if (supplier.onboarded) "Onboarded" else "Onboarding pending"}", color = V.Muted)
                                supplier.profile?.let { profile ->
                                    Text("${profile.contact} · ${profile.email}", style = MaterialTheme.typography.bodySmall)
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    if (supplier.existing) TextButton(onClick = { nav.navigate("supplier/${Uri.encode(supplier.id)}") }) { Text("Details & calls") }
                                    if (supplier.onboarded && supplier.profile?.phone?.isNotBlank() == true) {
                                        TextButton(onClick = { orderDetails = ""; orderSupplier = supplier }) { Text("Call about an order") }
                                    }
                                    if (!supplier.onboarded) TextButton(enabled = !busy, onClick = {
                                        busy = true
                                        scope.launch {
                                            app.repo.call { inviteSupplier(supplier.id) }
                                                .onSuccess { invitation = supplier to it.code }
                                                .onFailure { message = it.message }
                                            busy = false
                                        }
                                    }) { Text("Get invitation") }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun OwnerDeliveriesScreen(nav: NavHostController) {
    val app = LocalContainer.current
    val scope = rememberCoroutineScope()
    val loader = rememberLoader("clover-owner-deliveries") { call { supplierOrders() to verifiedSupplierCalls() } }
    refreshSupplierState { loader.load(silent = true) }
    val state by loader.state.collectAsState()
    var supplierId by rememberSaveable { mutableStateOf("") }
    var callId by rememberSaveable { mutableStateOf<String?>(null) }
    var items by rememberSaveable { mutableStateOf("") }
    var delivery by rememberSaveable { mutableStateOf("") }
    var instructions by rememberSaveable { mutableStateOf("") }
    var expanded by rememberSaveable { mutableStateOf(false) }
    var choosingCall by remember { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val calls = (state as? UiState.Success)?.data?.second.orEmpty()
    val selected = calls.find { it.id == callId }
    if (choosingCall) AlertDialog(onDismissRequest = { choosingCall = false }, title = { Text("Verified supplier calls") },
        text = {
            Column(Modifier.heightIn(max = 320.dp).verticalScroll(rememberScrollState())) {
                if (calls.isEmpty()) Text("No verified supplier transcripts yet.")
                calls.forEach { call ->
                    TextButton(onClick = {
                        callId = call.id
                        supplierId = call.supplierId
                        items = call.suggestedItems
                        delivery = call.suggestedDelivery.replace('T', ' ')
                        choosingCall = false
                    }) { Text("${call.supplierId} · ${call.id}") }
                }
            }
        }, confirmButton = { TextButton(onClick = { choosingCall = false }) { Text("Close") } })
    Column(Modifier.fillMaxSize()) {
        SubHeader("Orders & deliveries") { nav.popBackStack() }
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinePill(if (expanded) "Hide order form" else "Review and send order") { expanded = !expanded }
                    TextButton(onClick = { loader.load() }) { Text("Refresh") }
                }
                if (expanded) VCard {
                    TextButton(onClick = { choosingCall = true }) { Text("Select verified call") }
                    selected?.let {
                        Text(it.transcript, style = MaterialTheme.typography.bodySmall)
                        TextButton(onClick = { callId = null }) { Text("Remove linked call") }
                    }
                    WorkspaceField("Supplier ID", supplierId) { supplierId = it }
                    WorkspaceField("Items, quantities and quoted prices", items, multiline = true) { items = it }
                    WorkspaceField("Delivery date and time in India (YYYY-MM-DD HH:mm)", delivery) { delivery = it }
                    WorkspaceField("Delivery notes", instructions, multiline = true) { instructions = it }
                    PillButton("Send to supplier", enabled = !saving && supplierId.isNotBlank() && items.isNotBlank() && delivery.isNotBlank()) {
                        val deadline = runCatching { LocalDateTime.parse(delivery.trim().replace(' ', 'T')).atZone(India).toOffsetDateTime() }.getOrNull()
                        if (deadline == null) {
                            message = "Enter a valid delivery date and time."
                        } else {
                            saving = true
                            val request = CreateSupplierOrder(supplierId.trim().uppercase(), callId, items.trim(), deadline.toString(), instructions.trim())
                            scope.launch {
                                app.repo.call { createSupplierOrder(request) }
                                    .onSuccess {
                                        message = "Order sent."; expanded = false; items = ""; delivery = ""
                                        instructions = ""; supplierId = ""; callId = null; loader.load()
                                    }.onFailure { message = it.message }
                                saving = false
                            }
                        }
                    }
                }
                message?.let { Text(it) }
                StateHost(state, onRetry = { loader.load() }) { (orders, _) ->
                    if (orders.isEmpty()) Text("No deliveries yet", color = V.Muted)
                    orders.forEach { OrderCard(it, owner = true) }
                }
            }
        }
    }
}

@Composable
fun SupplierWorkspaceScreen(onLogout: () -> Unit) {
    val app = LocalContainer.current
    val scope = rememberCoroutineScope()
    val loader = rememberLoader("clover-supplier-workspace") { call { androidAccount() to supplierOrders() } }
    refreshSupplierState { loader.load(silent = true) }
    val state by loader.state.collectAsState()
    var page by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var approvalId by rememberSaveable { mutableStateOf<String?>(null) }
    var deliveryInput by rememberSaveable { mutableStateOf("") }
    var deliveryError by rememberSaveable { mutableStateOf<String?>(null) }

    fun submitDecision(orderId: String, decision: SupplierOrderDecision) {
        busy = true
        scope.launch {
            app.repo.call { decideSupplierOrder(orderId, decision) }
                .onSuccess {
                    message = "Response sent to Clover Enterprise."
                    approvalId = null
                    loader.load()
                }
                .onFailure {
                    if (approvalId == orderId) deliveryError = it.message else message = it.message
                }
            busy = false
        }
    }

    approvalId?.let { orderId ->
        AlertDialog(onDismissRequest = { if (!busy) approvalId = null },
            title = { Text("When can you deliver?") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    WorkspaceField("India time (YYYY-MM-DD HH:mm)", deliveryInput) {
                        deliveryInput = it
                        deliveryError = null
                    }
                    deliveryError?.let { Text(it, color = V.NegText) }
                }
            },
            confirmButton = {
                TextButton(enabled = !busy && deliveryInput.isNotBlank(), onClick = {
                    val delivery = runCatching {
                        LocalDateTime.parse(deliveryInput.trim().replace(' ', 'T')).atZone(India).toOffsetDateTime()
                    }.getOrNull()
                    if (delivery == null || !delivery.isAfter(OffsetDateTime.now())) {
                        deliveryError = "Enter a future delivery date and time."
                    } else {
                        submitDecision(orderId, SupplierOrderDecision("Accepted", delivery.toString()))
                    }
                }) { Text("Confirm delivery") }
            }, dismissButton = {
                TextButton(enabled = !busy, onClick = { approvalId = null }) { Text("Cancel") }
            })
    }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().background(V.Forest).statusBarsPadding().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Supplier dashboard", color = Color.White, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            TextButton(onClick = onLogout) { Text("Sign out", color = V.Lime) }
        }
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                message?.let { Text(it) }
                StateHost(state, onRetry = { loader.load() }) { (account, orders) ->
                    Text(account.name, style = MaterialTheme.typography.headlineSmall)
                    val profile = page == "profile" || !account.onboarded
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinePill("Notifications (${orders.count { it.state == AwaitingSupplier }})", selected = !profile) { if (account.onboarded) page = "orders" }
                        OutlinePill("Profile", selected = profile) { page = "profile" }
                    }
                    if (profile) SupplierOnboardingForm(account, busy) { request ->
                        busy = true
                        scope.launch {
                            app.repo.call { saveSupplierProfile(request) }
                                .onSuccess { message = "Supplier profile saved."; page = "orders"; loader.load() }
                                .onFailure { message = it.message }
                            busy = false
                        }
                    } else {
                        TextButton(onClick = { loader.load() }) { Text("Refresh orders") }
                        if (orders.isEmpty()) Text("No order notifications yet", color = V.Muted)
                        orders.forEach { order ->
                            OrderCard(order, owner = false) {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    TextButton(enabled = !busy, onClick = {
                                        deliveryInput = order.deliveryAt?.let {
                                            runCatching { OffsetDateTime.parse(it).atZoneSameInstant(India).format(DeliveryInput) }.getOrNull()
                                        }.orEmpty()
                                        deliveryError = null
                                        approvalId = order.id
                                    }) { Text("Approve order") }
                                    TextButton(enabled = !busy, onClick = {
                                        submitDecision(order.id, SupplierOrderDecision("Declined"))
                                    }) { Text("Decline") }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SupplierOnboardingForm(account: AndroidAccount, busy: Boolean, save: (SupplierOnboarding) -> Unit) {
    val profile = account.profile ?: SupplierOnboarding()
    var contact by rememberSaveable(account.id) { mutableStateOf(profile.contact) }
    var email by rememberSaveable(account.id) { mutableStateOf(profile.email) }
    var phone by rememberSaveable(account.id) { mutableStateOf(profile.phone) }
    var address by rememberSaveable(account.id) { mutableStateOf(profile.address) }
    var categories by rememberSaveable(account.id) { mutableStateOf(profile.categories) }
    var area by rememberSaveable(account.id) { mutableStateOf(profile.deliveryArea) }
    var gstin by rememberSaveable(account.id) { mutableStateOf(profile.gstin) }
    VCard {
        Text(if (account.onboarded) "Business details" else "Complete supplier onboarding", style = MaterialTheme.typography.titleMedium)
        WorkspaceField("Contact person", contact) { contact = it }
        WorkspaceField("Business email", email) { email = it }
        WorkspaceField("Phone number with country code", phone) { phone = it }
        WorkspaceField("Business address", address) { address = it }
        WorkspaceField("Product categories", categories) { categories = it }
        WorkspaceField("Delivery area", area) { area = it }
        WorkspaceField("GSTIN (optional)", gstin) { gstin = it }
        PillButton("Save profile", enabled = !busy && listOf(contact, email, phone, address, categories, area).all { it.isNotBlank() }) {
            save(SupplierOnboarding(contact.trim(), email.trim(), phone.trim(), address.trim(), categories.trim(), area.trim(), gstin.trim()))
        }
    }
}

@Composable
private fun OrderCard(order: SupplierOrder, owner: Boolean, actions: @Composable () -> Unit = {}) {
    VCard {
        Text(order.state, style = MaterialTheme.typography.titleMedium)
        if (owner) Text(order.supplierId, color = V.Muted)
        order.deliveryAt?.let { Text("${if (order.state == "Accepted") "Delivery confirmed for" else "Requested delivery"} ${deliveryLabel(it)}") }
            ?: Text("Supplier to confirm delivery time", color = V.Muted)
        Text(order.items)
        if (order.instructions.isNotBlank()) Text(order.instructions, style = MaterialTheme.typography.bodySmall)
        order.responseAt?.let { Text("Responded ${deliveryLabel(it)}", style = MaterialTheme.typography.bodySmall) }
        if (order.state == AwaitingSupplier) actions()
    }
}

@Composable
private fun WorkspaceField(label: String, value: String, multiline: Boolean = false, update: (String) -> Unit) {
    OutlinedTextField(value, update, label = { Text(label) }, singleLine = !multiline, modifier = Modifier.fillMaxWidth())
}
