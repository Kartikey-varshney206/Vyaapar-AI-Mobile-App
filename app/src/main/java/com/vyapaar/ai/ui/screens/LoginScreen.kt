package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.ConnectionValidation
import com.vyapaar.ai.data.model.AndroidActivation
import com.vyapaar.ai.data.model.AndroidLogin
import com.vyapaar.ai.ui.components.BusinessMark
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.launch

class LoginViewModel(private val c: AppContainer) : ViewModel() {
    var name by mutableStateOf("Clover Enterprise")
    var password by mutableStateOf("")
    var code by mutableStateOf("")
    var role by mutableStateOf("owner")
    var setup by mutableStateOf(false)
    var server by mutableStateOf(c.session.baseUrl)
    var busy by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)
    var notice by mutableStateOf<String?>(null)

    fun selectRole(value: String) {
        if (busy || role == value) return
        role = value
        name = if (value == "owner") "Clover Enterprise" else ""
        password = ""
        code = ""
        setup = false
        error = null
        notice = null
    }

    fun submit(onDone: () -> Unit) {
        if (busy) return
        if (password.isBlank() || (if (setup) code.isBlank() else name.isBlank())) {
            error = if (setup) "Enter your invitation code and new password" else "Enter your account name and password"
            return
        }
        val url = runCatching { ConnectionValidation.normalise(server) }.getOrElse { error = it.message; return }
        busy = true
        error = null
        c.session.baseUrl = url
        viewModelScope.launch {
            try {
                if (setup) {
                    c.repo.call { androidActivate(AndroidActivation(code.trim(), password)) }.onSuccess { result ->
                        name = result.account
                        setup = false
                        password = ""
                        code = ""
                        notice = "Password set. Sign in to finish your supplier profile."
                    }.onFailure { error = it.message }
                } else {
                    c.repo.call { androidLogin(AndroidLogin(name.trim(), password, role)) }.onSuccess { result ->
                        c.session.signIn(result)
                        password = ""
                        onDone()
                    }.onFailure { error = it.message }
                }
            } finally {
                busy = false
            }
        }
    }
}

@Composable
fun LoginScreen(onDone: () -> Unit) {
    val container = LocalContainer.current
    val vm: LoginViewModel = viewModel { LoginViewModel(container) }
    Column(Modifier.fillMaxSize().background(V.Forest).statusBarsPadding().imePadding().verticalScroll(rememberScrollState())) {
        Column(Modifier.padding(24.dp)) {
            Spacer(Modifier.height(24.dp))
            Box(Modifier.size(64.dp).clip(CircleShape).background(V.Lime), contentAlignment = Alignment.Center) { BusinessMark(64.dp) }
            Spacer(Modifier.height(20.dp))
            Text("Vyapaar AI", style = MaterialTheme.typography.displaySmall.copy(color = Color.White))
            Text("Clover Enterprise", style = MaterialTheme.typography.bodyLarge.copy(color = V.Lime))
            Spacer(Modifier.height(16.dp))
        }
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)).background(V.Surface).padding(24.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = vm.role == "owner", onClick = { vm.selectRole("owner") }, label = { Text("SME Owner") })
                FilterChip(selected = vm.role == "supplier", onClick = { vm.selectRole("supplier") }, label = { Text("Supplier") })
            }
            Text(if (vm.setup) "Set your password" else "Sign in", style = MaterialTheme.typography.headlineSmall)
            if (vm.setup) {
                LoginField("Invitation code", vm.code) { vm.code = it }
            } else {
                LoginField(if (vm.role == "owner") "Business name" else "Supplier name or ID", vm.name) { vm.name = it }
            }
            LoginField(if (vm.setup) "New password" else "Password", vm.password, KeyboardType.Password) { vm.password = it }
            LoginField("Backend URL", vm.server, KeyboardType.Uri) { vm.server = it }
            vm.notice?.let { Text(it, color = V.PosText) }
            vm.error?.let { Text(it, color = V.NegText) }
            Spacer(Modifier.height(16.dp))
            Button(onClick = { vm.submit(onDone) }, enabled = !vm.busy,
                colors = ButtonDefaults.buttonColors(containerColor = V.Primary), modifier = Modifier.fillMaxWidth().height(52.dp)) {
                Text(if (vm.busy) "Please wait…" else if (vm.setup) "Set password" else "Sign in")
            }
            if (vm.role == "supplier") TextButton(enabled = !vm.busy, onClick = {
                vm.setup = !vm.setup
                vm.password = ""
                vm.error = null
                vm.notice = null
            }) { Text(if (vm.setup) "Back to sign in" else "First time here? Set your password") }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun LoginField(label: String, value: String, type: KeyboardType = KeyboardType.Text, onChange: (String) -> Unit) {
    OutlinedTextField(value, onChange, label = { Text(label) }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = type), shape = RoundedCornerShape(16.dp),
        visualTransformation = if (type == KeyboardType.Password) PasswordVisualTransformation() else VisualTransformation.None,
        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White,
            focusedBorderColor = V.Primary, unfocusedBorderColor = V.Line),
        modifier = Modifier.fillMaxWidth().padding(vertical = 5.dp))
}
