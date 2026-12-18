package com.vyapaar.ai.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.OpenInNew
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import androidx.navigation.NavHostController
import com.vyapaar.ai.LocalContainer
import com.vyapaar.ai.data.model.ProductPriceRequest
import com.vyapaar.ai.data.model.Research
import com.vyapaar.ai.ui.components.*
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import java.text.NumberFormat
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private data class PriceView(val products: List<Research> = emptyList(), val error: String? = null)

@Composable
private fun productPriceChecks(query: String): State<PriceView> = key(query) {
    val repo = LocalContainer.current.repo
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val state = remember { mutableStateOf(PriceView()) }
    LaunchedEffect(repo, lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) {
            while (isActive) {
                val started = android.os.SystemClock.elapsedRealtime()
                val result = repo.call { checkProductPrices(ProductPriceRequest(query)) }
                val seconds = result.fold(
                    onSuccess = { state.value = PriceView(it.products); it.refreshSeconds },
                    onFailure = { state.value = state.value.copy(error = it.message ?: "Price check failed"); 120 },
                )
                val elapsed = android.os.SystemClock.elapsedRealtime() - started
                delay((seconds * 1000L - elapsed).coerceAtLeast(1000))
            }
        }
    }
    state
}

private fun priceLabel(price: Double): String =
    NumberFormat.getCurrencyInstance(Locale.forLanguageTag("en-IN")).format(price)

private fun checkedLabel(value: String?): String? = value?.let {
    runCatching {
        OffsetDateTime.parse(it).atZoneSameInstant(ZoneId.systemDefault())
            .format(DateTimeFormatter.ofPattern("d MMM, h:mm a"))
    }.getOrNull()
}

@Composable
internal fun HomeProductPrices(onSearch: () -> Unit) {
    val state by productPriceChecks("")
    SectionTitle("Product prices", "Search", onSearch)
    VCard(Modifier.padding(horizontal = 16.dp), padding = 12.dp) {
        Text("Popular products · refreshes every 2 min", style = MaterialTheme.typography.bodySmall)
        state.error?.let { Text(it, color = V.NegText, style = MaterialTheme.typography.bodySmall) }
        if (state.products.isEmpty() && state.error == null) {
            LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 8.dp))
        }
        state.products.forEach { product ->
            val offer = product.offers.minByOrNull { it.price }
            KeyValue(product.product, when {
                offer != null -> "From ${priceLabel(offer.price)}"
                product.status == "FAILED" -> "Check failed"
                else -> "No sourced price"
            })
        }
    }
}

@Composable
internal fun ProductPricesScreen(nav: NavHostController) {
    var input by rememberSaveable { mutableStateOf("") }
    var query by rememberSaveable { mutableStateOf("") }
    val state by productPriceChecks(query)
    val uriHandler = LocalUriHandler.current
    val search = { query = input.trim() }

    Column(Modifier.fillMaxSize()) {
        SubHeader("Product prices", "Compare Indian online listings") { nav.popBackStack() }
        Sheet {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedTextField(input, { input = it.take(160) }, label = { Text("Search by product, brand or pack size") },
                    leadingIcon = { Icon(Icons.Filled.Search, null) }, singleLine = true, modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions(onSearch = { search() }))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = search, enabled = input.isNotBlank()) { Text("Search") }
                    if (query.isNotBlank()) TextButton(onClick = { input = ""; query = "" }) { Text("Popular products") }
                }
                Text("Checked every 2 min while this screen is open. Results show prices Anakin can verify from available sources.",
                    style = MaterialTheme.typography.bodySmall)
                state.error?.let { Text(it, color = V.NegText) }
                if (state.products.isEmpty() && state.error == null) LoadingBox("Checking prices…")
                state.products.forEach { product ->
                    VCard(Modifier.fillMaxWidth()) {
                        Text(product.product, style = MaterialTheme.typography.titleMedium)
                        checkedLabel(product.completedAt)?.let { Text("Checked $it", style = MaterialTheme.typography.bodySmall) }
                        if (product.status == "FAILED") {
                            Text(product.error ?: "Price check failed.", color = V.NegText)
                        } else if (product.offers.isEmpty()) {
                            Text("No matching price found. Try the brand and pack size.")
                        } else {
                            product.offers.sortedBy { it.price }.distinctBy { it.url }.forEach { offer ->
                                val url = offer.url
                                TextButton(onClick = { if (url != null) uriHandler.openUri(url) },
                                    enabled = url != null, modifier = Modifier.fillMaxWidth()) {
                                    Text(offer.source.removePrefix("www."), Modifier.weight(1f))
                                    Text(priceLabel(offer.price))
                                    Spacer(Modifier.width(6.dp))
                                    Icon(Icons.Filled.OpenInNew, "Open listing", Modifier.size(16.dp))
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
