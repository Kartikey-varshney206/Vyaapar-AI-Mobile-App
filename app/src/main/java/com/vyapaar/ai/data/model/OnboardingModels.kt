package com.vyapaar.ai.data.model

import com.google.gson.annotations.SerializedName

data class ProductPriceRequest(val query: String)
data class ProductPriceResults(
    val products: List<Research>,
    @SerializedName("refresh_seconds") val refreshSeconds: Int,
)
data class KhataShopRequest(val name: String)
data class KhataShop(val name: String, val token: String)
data class KhataSuggestionRequest(val text: String)
data class KhataEntry(
    val party: String = "",
    @SerializedName("entry_date") val entryDate: String = "",
    val details: String = "",
    val amount: String = "",
    val direction: String = "",
)
data class KhataPage(
    @SerializedName("page_id") val pageId: String,
    val text: String,
    val entries: List<KhataEntry>,
)
data class KhataSaved(val saved: Boolean)
data class KhataPageMatch(val text: String, @SerializedName("created_at") val createdAt: String)
data class KhataMatches(val entries: List<KhataEntry>, val pages: List<KhataPageMatch>)
