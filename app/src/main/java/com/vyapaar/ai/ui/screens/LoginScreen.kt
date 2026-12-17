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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.SessionStore
import com.vyapaar.ai.data.model.LoginRequest
import com.vyapaar.ai.ui.components.BusinessMark
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.launch

class LoginViewModel(private val c: AppContainer) : ViewModel() {
    var name by mutableStateOf("")
    var email by mutableStateOf("")
    var business by mutableStateOf("")
    var server by mutableStateOf(c.session.baseUrl)
    var busy by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)

    fun submit(onDone: () -> Unit) {
        if (name.isBlank() || !email.contains("@")) { error = "Enter your name and a valid email"; return }
        busy = true; error = null
        c.session.baseUrl = server
        viewModelScope.launch {
            c.repo.call { login(LoginRequest(name.trim(), email.trim(), business.trim().ifBlank { null })) }
                .onSuccess { r ->
                    c.repo.call { health() }.onSuccess { h -> if (c.session.testPhone.isBlank()) c.session.testPhone = h.defaultTestPhone ?: "" }
                    c.session.save(r.user); busy = false; onDone()
                }
                .onFailure { busy = false; error = it.message }
        }
    }
}

@Composable
fun LoginScreen(onDone: () -> Unit) {
    val c = LocalContainer.current
    val vm: LoginViewModel = viewModel { LoginViewModel(c) }
    Column(Modifier.fillMaxSize().background(V.Forest).statusBarsPadding().imePadding().verticalScroll(rememberScrollState())) {
        Column(Modifier.padding(24.dp)) {
            Spacer(Modifier.height(24.dp))
            Box(Modifier.size(64.dp).clip(CircleShape).background(V.Lime), contentAlignment = Alignment.Center) {
                BusinessMark(64.dp)
            }
            Spacer(Modifier.height(20.dp))
            Text("Vyapaar AI", style = MaterialTheme.typography.displaySmall.copy(color = Color.White))
            Text("Your AI business partner — 5 agents, one advisor.", style = MaterialTheme.typography.bodyLarge.copy(color = V.Lime))
            Spacer(Modifier.height(20.dp))
        }
        Column(Modifier.fillMaxWidth().weight(1f, fill = false).clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)).background(V.Surface).padding(24.dp)) {
            Text("Sign in", style = MaterialTheme.typography.headlineSmall)
            Text("Demo login — no password needed.", style = MaterialTheme.typography.bodySmall)
            Spacer(Modifier.height(16.dp))
            Field("Your name", vm.name, Icons.Filled.Person) { vm.name = it }
            Field("Email", vm.email, Icons.Filled.Email, KeyboardType.Email) { vm.email = it }
            Field("Business name (optional)", vm.business, Icons.Filled.Storefront) { vm.business = it }
            Field("Server URL", vm.server, Icons.Filled.Dns, KeyboardType.Uri) { vm.server = it }
            Text("Wi-Fi / hotspot / Ethernet: use the current laptop URL shown by show_backend_connections.bat.", style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
            Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                AssistChip(onClick = { vm.server = c.session.baseUrl }, label = { Text("Saved connection") })
                AssistChip(onClick = { vm.server = "http://10.0.2.2:8000/" }, label = { Text("Emulator") })
            }
            vm.error?.let { Spacer(Modifier.height(10.dp)); Text(it, color = V.NegText, style = MaterialTheme.typography.bodyMedium.copy(color = V.NegText)) }
            Spacer(Modifier.height(18.dp))
            Button(onClick = { vm.submit(onDone) }, enabled = !vm.busy, shape = RoundedCornerShape(50),
                colors = ButtonDefaults.buttonColors(containerColor = V.Primary), modifier = Modifier.fillMaxWidth().height(52.dp)) {
                if (vm.busy) CircularProgressIndicator(color = Color.White, strokeWidth = 2.dp, modifier = Modifier.size(20.dp))
                else Text("Continue", style = MaterialTheme.typography.labelLarge.copy(color = Color.White))
            }
            Spacer(Modifier.height(40.dp))
        }
    }
}

@Composable
private fun Field(label: String, value: String, icon: androidx.compose.ui.graphics.vector.ImageVector, type: KeyboardType = KeyboardType.Text, onChange: (String) -> Unit) {
    OutlinedTextField(value, onChange, label = { Text(label) }, leadingIcon = { Icon(icon, null, tint = V.Primary) }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = type), shape = RoundedCornerShape(16.dp),
        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White, focusedBorderColor = V.Primary, unfocusedBorderColor = V.Line),
        modifier = Modifier.fillMaxWidth().padding(vertical = 5.dp))
}
