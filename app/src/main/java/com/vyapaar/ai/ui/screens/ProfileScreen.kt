package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import com.vyapaar.ai.BuildConfig
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.R0
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.ConnectionValidation
import com.vyapaar.ai.data.model.Health
import com.vyapaar.ai.data.model.User
import com.vyapaar.ai.goTab
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

class ProfileViewModel(private val c: AppContainer) : ViewModel() {
    var name by mutableStateOf(c.session.user.value?.name.orEmpty())
    var email by mutableStateOf(c.session.user.value?.email.orEmpty())
    var business by mutableStateOf(c.session.user.value?.businessName.orEmpty())
    var server by mutableStateOf(c.session.baseUrl)
    var phone by mutableStateOf(c.session.testPhone)
    var detailsError by mutableStateOf<String?>(null)
    var detailsSaved by mutableStateOf(false)
    var connectionError by mutableStateOf<String?>(null)
    var health by mutableStateOf<UiState<Health>>(UiState.Loading)
    private var healthJob: Job? = null
    val connectionDirty get() = server != c.session.baseUrl || phone != c.session.testPhone
    init { check() }
    fun saveDetails() {
        detailsSaved = false
        if (name.isBlank() || !email.contains('@')) { detailsError = "Enter your name and a valid email"; return }
        c.session.save(User(name.trim(), email.trim(), business.trim().ifBlank { "My Business" }))
        detailsError = null; detailsSaved = true
    }
    fun saveConnection() {
        connectionError = null
        val url = runCatching { ConnectionValidation.normalise(server) }.getOrElse { connectionError = it.message; return }
        val number = phone.filterNot { it.isWhitespace() }
        if (number.isNotBlank() && !Regex("^\\+[1-9]\\d{7,14}$").matches(number)) { connectionError = "Use +91XXXXXXXXXX for the test number"; return }
        c.session.baseUrl = url; c.session.testPhone = number
        server = c.session.baseUrl; phone = number
        check()
    }
    fun check() {
        healthJob?.cancel(); health = UiState.Loading
        healthJob = viewModelScope.launch {
            c.repo.call { health() }.fold({ health = UiState.Success(it) }, { health = UiState.Error(it.message ?: "Connection failed") })
        }
    }
}

@Composable
fun ProfileScreen(nav: NavHostController, onLogout: () -> Unit) {
    val c = LocalContainer.current
    val user by c.session.user.collectAsState()
    val vm: ProfileViewModel = viewModel { ProfileViewModel(c) }
    var showIntegrations by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        AppHeader(initials(user?.name), { nav.goTab(R0.ADVISOR) }, { nav.navigate(R0.APPROVALS) }, {}, false)
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp).padding(bottom = 112.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Text("My profile", style = MaterialTheme.typography.headlineMedium)
                Text("Your business details and connection, in one place.", style = MaterialTheme.typography.bodySmall)
                VCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(66.dp).clip(CircleShape).background(V.LimeSoft), contentAlignment = Alignment.Center) {
                            Text(initials(user?.name), style = MaterialTheme.typography.headlineSmall, color = V.Primary)
                        }
                        Spacer(Modifier.width(14.dp))
                        Column(Modifier.weight(1f)) {
                            Text(user?.name.orEmpty(), style = MaterialTheme.typography.titleLarge)
                            Text(user?.businessName.orEmpty(), style = MaterialTheme.typography.bodyMedium)
                            Text(user?.email.orEmpty(), style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                VCard {
                    ProfileSectionHeading("Personal & business", Icons.Filled.ManageAccounts)
                    ProfileField("Full name", vm.name, Icons.Filled.Person) { vm.name = it; vm.detailsSaved = false }
                    ProfileField("Email", vm.email, Icons.Filled.Email, KeyboardType.Email) { vm.email = it; vm.detailsSaved = false }
                    ProfileField("Business name", vm.business, Icons.Filled.Storefront) { vm.business = it; vm.detailsSaved = false }
                    vm.detailsError?.let { Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall) }
                    if (vm.detailsSaved) Tag("Details saved on this device", V.PosText, V.PosBg)
                    Spacer(Modifier.height(10.dp))
                    PillButton("Save details", Icons.Filled.Check, Modifier.fillMaxWidth()) { vm.saveDetails() }
                }
                VCard {
                    ProfileSectionHeading("Backend connection", Icons.Filled.Wifi)
                    Text("Wi-Fi, phone hotspot or Ethernet — use the current laptop address.", style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(8.dp))
                    if (vm.connectionDirty) Tag("Changes not saved", V.Forest, V.YellowBg)
                    else when (val status = vm.health) {
                        UiState.Loading -> Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp); Spacer(Modifier.width(8.dp)); Text("Checking connection…", style = MaterialTheme.typography.bodySmall)
                        }
                        is UiState.Success -> Tag(if (status.data.ok) "Backend connected" else "Backend not ready", V.PosText, V.PosBg)
                        is UiState.Error -> Tag("Connection needs attention", V.NegText, V.NegBg)
                    }
                    ProfileField("Backend URL", vm.server, Icons.Filled.Dns, KeyboardType.Uri) { vm.server = it }
                    ProfileField("Default test-call number", vm.phone, Icons.Filled.Phone, KeyboardType.Phone) { vm.phone = it }
                    Text("After changing networks, run show_backend_connections.bat on the laptop and enter its matching URL here.", style = MaterialTheme.typography.labelSmall, color = V.Muted)
                    vm.connectionError?.let { Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall) }
                    (vm.health as? UiState.Error)?.let { Text(it.message, color = V.NegText, style = MaterialTheme.typography.bodySmall) }
                    Spacer(Modifier.height(10.dp))
                    PillButton("Save & test connection", Icons.Filled.Sync, Modifier.fillMaxWidth(), enabled = vm.health !is UiState.Loading || vm.connectionDirty) { vm.saveConnection() }
                }
                (vm.health as? UiState.Success)?.data?.let { h ->
                    VCard {
                        ProfileSectionHeading("Data & integrations", Icons.Filled.Hub)
                        Text(h.source.replace('-', ' '), style = MaterialTheme.typography.titleSmall)
                        Text(h.sourceDetail, style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(10.dp))
                        OutlinePill(if (showIntegrations) "Hide integrations" else "Show integrations", trailing = Icons.Filled.ExpandMore) { showIntegrations = !showIntegrations }
                        if (showIntegrations) h.integrations?.forEach { (key, value) ->
                            Spacer(Modifier.height(8.dp))
                            Text(key.replace('_', ' '), style = MaterialTheme.typography.labelMedium, color = V.Muted)
                            Text(value.toString(), style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
                VCard {
                    ProfileSectionHeading("Merchant AI Box", Icons.Filled.Speaker)
                    Text("Your separate Raspberry Pi 4 voice companion connects to the same Vyapaar AI backend.", style = MaterialTheme.typography.bodySmall)
                }
                OutlinedButton(onClick = onLogout, shape = RoundedCornerShape(50), modifier = Modifier.fillMaxWidth().height(48.dp)) {
                    Icon(Icons.Filled.Logout, null, tint = V.NegText); Spacer(Modifier.width(8.dp)); Text("Log out", color = V.NegText)
                }
                Text("Vyapaar AI · ${BuildConfig.VERSION_NAME}", style = MaterialTheme.typography.labelSmall, color = V.Muted)
            }
        }
    }
}

@Composable
private fun ProfileSectionHeading(title: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(bottom = 10.dp)) {
        IconBadge(icon, V.Primary, V.LimeSoft, 28.dp); Spacer(Modifier.width(10.dp)); Text(title, style = MaterialTheme.typography.titleMedium)
    }
}
@Composable
private fun ProfileField(label: String, value: String, icon: androidx.compose.ui.graphics.vector.ImageVector, type: KeyboardType = KeyboardType.Text, onChange: (String) -> Unit) {
    OutlinedTextField(value, onChange, label = { Text(label) }, singleLine = true, leadingIcon = { Icon(icon, null, tint = V.Primary) },
        keyboardOptions = KeyboardOptions(keyboardType = type), shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth().padding(vertical = 5.dp))
}
