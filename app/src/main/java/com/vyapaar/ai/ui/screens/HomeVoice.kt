package com.vyapaar.ai.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import com.vyapaar.ai.voice.ElevenLabsVoice

@Composable
internal fun HomeVoiceButton(vm: AdvisorViewModel) {
    val context = LocalContext.current
    val status by vm.voice.status.collectAsState()
    val active = vm.voiceStarting || status !in setOf(ElevenLabsVoice.Status.IDLE, ElevenLabsVoice.Status.ERROR)
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (allowed) vm.startVoice() else vm.voiceError = "Allow microphone access to talk to your Boss Agent."
    }
    FilledTonalIconButton(onClick = {
        if (active) vm.stopVoice()
        else if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) vm.startVoice()
        else permission.launch(Manifest.permission.RECORD_AUDIO)
    }, modifier = Modifier.size(48.dp), colors = IconButtonDefaults.filledTonalIconButtonColors(containerColor = if (active) V.Primary else V.LimeSoft, contentColor = if (active) androidx.compose.ui.graphics.Color.White else V.Primary)) {
        if (vm.voiceStarting || status == ElevenLabsVoice.Status.CONNECTING) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp, color = androidx.compose.ui.graphics.Color.White)
        else Icon(if (active) Icons.Filled.MicOff else Icons.Filled.Mic, if (active) "End Boss Agent voice conversation" else "Talk to Boss Agent")
    }
}

@Composable
internal fun HomeVoicePanel(vm: AdvisorViewModel) {
    val status by vm.voice.status.collectAsState()
    val lines by vm.voice.lines.collectAsState()
    val audioError by vm.voice.error.collectAsState()
    val error = audioError ?: vm.voiceError
    if (vm.voiceStarting || status != ElevenLabsVoice.Status.IDLE || error != null || vm.ledgerNotice != null) {
        Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
            VCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconBadge(Icons.Filled.GraphicEq, V.Primary, V.LimeSoft, 30.dp)
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text("Boss Agent · ElevenLabs", style = MaterialTheme.typography.titleSmall)
                        Text(if (vm.voiceStarting) "Connecting…" else when (status) {
                            ElevenLabsVoice.Status.CONNECTING -> "Connecting…"
                            ElevenLabsVoice.Status.LISTENING -> "Listening — speak naturally"
                            ElevenLabsVoice.Status.SPEAKING -> "Your advisor is speaking"
                            ElevenLabsVoice.Status.ERROR -> "Voice needs attention"
                            ElevenLabsVoice.Status.IDLE -> "Tap the mic to reconnect"
                        }, style = MaterialTheme.typography.bodySmall)
                    }
                    if (status !in setOf(ElevenLabsVoice.Status.IDLE, ElevenLabsVoice.Status.ERROR) || vm.voiceStarting) IconButton(onClick = { vm.stopVoice() }) { Icon(Icons.Filled.Close, "End voice", tint = V.Muted) }
                }
                lines.takeLast(2).forEach { line ->
                    Spacer(Modifier.height(8.dp))
                    Text(if (line.fromUser) "You" else "Advisor", style = MaterialTheme.typography.labelSmall, color = V.Primary)
                    Text(line.text, style = MaterialTheme.typography.bodyMedium)
                }
                error?.let { Spacer(Modifier.height(8.dp)); Text(it, style = MaterialTheme.typography.bodySmall, color = V.NegText) }
                vm.ledgerNotice?.let { Spacer(Modifier.height(8.dp)); Text(it, style = MaterialTheme.typography.bodyMedium, color = V.Primary) }
                Spacer(Modifier.height(8.dp))
                Text("Tap the mic again to end. You can start a new conversation whenever you need.", style = MaterialTheme.typography.labelSmall, color = V.Muted)
            }
        }
    }
}
