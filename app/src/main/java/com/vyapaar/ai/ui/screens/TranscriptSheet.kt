package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.google.gson.GsonBuilder
import com.vyapaar.ai.data.model.CallRecord
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import java.util.Locale

@Composable
internal fun CallDetailDialog(cr: CallRecord, onDismiss: () -> Unit) {
    val clipboard = LocalClipboardManager.current
    val uriHandler = LocalUriHandler.current
    var copied by remember { mutableStateOf(false) }
    val turns = cr.transcriptTurns.orEmpty()
    val text = cr.transcriptText?.takeIf { it.isNotBlank() } ?: cr.transcript?.takeIf { !it.isJsonNull }?.let {
        if (it.isJsonPrimitive && it.asJsonPrimitive.isString) it.asString else GsonBuilder().setPrettyPrinting().create().toJson(it)
    }.orEmpty()
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.fillMaxWidth().fillMaxHeight(.92f).padding(12.dp), shape = RoundedCornerShape(26.dp), color = V.Surface) {
            Column(Modifier.padding(16.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("${cr.agent} call", style = MaterialTheme.typography.titleLarge)
                        Text(cr.phone, style = MaterialTheme.typography.bodySmall)
                    }
                    IconButton(onClick = onDismiss) { Icon(Icons.Filled.Close, "Close transcript") }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    val (fg, bg) = statusColors(cr.status)
                    Tag(cr.status.replace('_', ' '), fg, bg)
                    Tag(cr.provider ?: "Bolna", V.Muted, V.Line)
                }
                Spacer(Modifier.height(8.dp))
                LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    cr.error?.let { item { Text(it, color = V.NegText, style = MaterialTheme.typography.bodyMedium) } }
                    cr.pollError?.let { item { Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall) } }
                    item { Text("Conversation", style = MaterialTheme.typography.titleMedium) }
                    if (turns.isNotEmpty()) items(turns) { turn ->
                        val agent = turn.role == "agent"
                        val label = when (turn.role) { "agent" -> cr.agent; "user" -> "Recipient"; else -> turn.speaker ?: "Transcript" }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = if (agent) Arrangement.Start else if (turn.role == "user") Arrangement.End else Arrangement.Start) {
                            Column(Modifier.widthIn(max = 310.dp).clip(RoundedCornerShape(18.dp)).background(if (agent) V.LimeSoft else V.Card).padding(12.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(label, style = MaterialTheme.typography.labelMedium, color = V.Primary, modifier = Modifier.weight(1f))
                                    turn.timestampSeconds?.takeIf { it.isFinite() && it >= 0 }?.let { seconds ->
                                        Text(String.format(Locale.ROOT, "%02d:%02d", seconds.toInt() / 60, seconds.toInt() % 60), style = MaterialTheme.typography.labelSmall, color = V.Muted)
                                    }
                                }
                                Spacer(Modifier.height(5.dp))
                                SelectionContainer { Text(turn.text, style = MaterialTheme.typography.bodyMedium) }
                            }
                        }
                    } else item {
                        VCard {
                            SelectionContainer { Text(text.ifBlank { if (cr.status == "COMPLETED") "No transcript was returned by the provider." else "The provider transcript will appear when available." }, style = MaterialTheme.typography.bodyMedium) }
                        }
                    }
                    cr.extractedData?.takeIf { !it.isJsonNull }?.let { data -> item {
                        VCard {
                            Text("Call summary / extracted details", style = MaterialTheme.typography.titleSmall)
                            Spacer(Modifier.height(8.dp))
                            if (data.isJsonObject) data.asJsonObject.entrySet().forEach { (key, value) ->
                                Text(key.replace('_', ' '), style = MaterialTheme.typography.labelMedium, color = V.Muted)
                                SelectionContainer { Text(if (value.isJsonPrimitive) value.asString else GsonBuilder().setPrettyPrinting().create().toJson(value), style = MaterialTheme.typography.bodyMedium) }
                                Spacer(Modifier.height(8.dp))
                            } else SelectionContainer { Text(GsonBuilder().setPrettyPrinting().create().toJson(data), style = MaterialTheme.typography.bodyMedium) }
                        }
                    } }
                    item {
                        Text("Provider transcripts are formatted without rewriting the spoken words.", style = MaterialTheme.typography.labelSmall, color = V.Muted)
                        if (cr.provider == "elevenlabs") Text("A completed conversation is not payment verification.", style = MaterialTheme.typography.labelSmall, color = V.Muted)
                    }
                    item {
                        Text("Conversation / execution ID", style = MaterialTheme.typography.labelSmall, color = V.Muted)
                        SelectionContainer { Text(cr.conversationId ?: cr.executionId ?: "Not returned", style = MaterialTheme.typography.bodySmall) }
                    }
                }
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { clipboard.setText(AnnotatedString(text)); copied = true }, enabled = text.isNotBlank(), modifier = Modifier.weight(1f)) {
                        Icon(Icons.Filled.ContentCopy, null, Modifier.size(16.dp)); Spacer(Modifier.width(6.dp)); Text(if (copied) "Copied" else "Copy transcript")
                    }
                    cr.recordingUrl?.takeIf { it.startsWith("https://") || it.startsWith("http://") }?.let { url ->
                        FilledTonalIconButton(onClick = { runCatching { uriHandler.openUri(url) } }) { Icon(Icons.Filled.PlayArrow, "Open call recording") }
                    }
                }
            }
        }
    }
}
