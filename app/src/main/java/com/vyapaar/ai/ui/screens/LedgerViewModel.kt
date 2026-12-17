package com.vyapaar.ai.ui.screens

import androidx.compose.runtime.*
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.ui.components.UiState
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import java.util.UUID

class LedgerViewModel(private val c: AppContainer) : ViewModel() {
    var state by mutableStateOf<UiState<Ledger>>(UiState.Loading)
        private set
    var refreshError by mutableStateOf<String?>(null)
        private set
    var statement by mutableStateOf("")
    var saving by mutableStateOf(false)
        private set
    var entryError by mutableStateOf<String?>(null)
        private set
    var busyEntry by mutableStateOf<String?>(null)
        private set
    private var loadJob: Job? = null
    private var statementId = UUID.randomUUID().toString()
    private var lastSubmittedText = ""
    init { load() }
    fun load(silent: Boolean = false) {
        if (loadJob?.isActive == true) return
        if (!silent) state = UiState.Loading
        loadJob = viewModelScope.launch {
            c.repo.call { ledger() }.fold({ state = UiState.Success(it); refreshError = null }, {
                if (silent && state is UiState.Success) refreshError = it.message ?: "Refresh failed"
                else state = UiState.Error(it.message ?: "Could not load Ledger")
            })
        }
    }
    fun recordStatement(onSaved: () -> Unit) {
        val text = statement.trim()
        if (saving || text.isBlank()) return
        if (text != lastSubmittedText) { statementId = UUID.randomUUID().toString(); lastSubmittedText = text }
        saving = true; entryError = null
        viewModelScope.launch {
            c.repo.call { ledgerStatement(LedgerStatementRequest(text, "MANUAL_STATEMENT", "manual-$statementId")) }
                .onSuccess { result ->
                    val entry = result.entry
                    if (entry == null) entryError = "No entry saved. Use a clear person's name and exact rupee amount: 'Name owes me amount rupees'. Questions and unclear statements are not recorded."
                    else {
                        val current = (state as? UiState.Success)?.data
                        if (current != null && current.newEntries.orEmpty().none { it.id == entry.id }) {
                            state = UiState.Success(current.copy(newEntries = listOf(entry) + current.newEntries.orEmpty(), newEntryCount = (current.newEntryCount ?: current.newEntries.orEmpty().size) + 1))
                        }
                        statement = ""; lastSubmittedText = ""; statementId = UUID.randomUUID().toString()
                        onSaved(); load(silent = true)
                    }
                }.onFailure { entryError = it.message ?: "Could not save the statement. Try again." }
            saving = false
        }
    }
    fun dismiss(id: String) {
        if (busyEntry != null) return
        busyEntry = id
        viewModelScope.launch {
            c.repo.call { dismissLedgerEntry(id) }.onSuccess {
                val current = (state as? UiState.Success)?.data
                if (current != null) state = UiState.Success(current.copy(newEntries = current.newEntries.orEmpty().filterNot { it.id == id }, newEntryCount = ((current.newEntryCount ?: current.newEntries.orEmpty().size) - 1).coerceAtLeast(0)))
                refreshError = null
            }.onFailure { refreshError = it.message ?: "Could not dismiss this entry" }
            busyEntry = null
        }
    }
}
