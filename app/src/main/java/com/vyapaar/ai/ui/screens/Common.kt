package com.vyapaar.ai.ui.screens

import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.VyapaarRepository
import com.vyapaar.ai.ui.components.UiState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

/** Generic MVVM loader: one ViewModel per screen/params, exposes UiState via StateFlow. */
class LoaderViewModel<T>(private val loader: suspend () -> Result<T>) : ViewModel() {
    private val _state = MutableStateFlow<UiState<T>>(UiState.Loading)
    val state: StateFlow<UiState<T>> = _state

    init { load() }

    fun load(silent: Boolean = false) {
        if (!silent) _state.value = UiState.Loading
        viewModelScope.launch {
            loader().fold({ _state.value = UiState.Success(it) }, { _state.value = UiState.Error(it.message ?: "Error") })
        }
    }
}

@Composable
fun <T> rememberLoader(key: String, loader: suspend VyapaarRepository.() -> Result<T>): LoaderViewModel<T> {
    val repo = LocalContainer.current.repo
    return viewModel(key = key) { LoaderViewModel { repo.loader() } }
}

fun initials(name: String?): String =
    (name ?: "").trim().split(" ").filter { it.isNotBlank() }.take(2).joinToString("") { it.first().uppercase() }.ifBlank { "V" }

@Composable
fun appContext() = LocalContext.current
