package com.vyapaar.ai.data.model

import com.google.gson.annotations.SerializedName

data class MarketCounts(val total: Int, val quoted: Int, val error: Int)
data class MarketQuote(val price: Double, val currency: String?, val url: String, val source: String?,
    @SerializedName("observed_at") val observedAt: String?)
data class MarketChange(val status: String?, @SerializedName("change_pct") val changePct: Double?)
data class MarketProduct(@SerializedName("product_id") val productId: String, val name: String, val category: String,
    @SerializedName("category_id") val categoryId: String, @SerializedName("catalog_price") val catalogPrice: Double?,
    @SerializedName("catalog_unit") val catalogUnit: String?, val status: String,
    @SerializedName("last_checked_at") val lastCheckedAt: String?, @SerializedName("last_error") val lastError: String?,
    @SerializedName("latest_quote") val latestQuote: MarketQuote?, val change: MarketChange?)
data class MarketJob(val id: String, val status: String, val total: Int, val done: Int, val errors: Int,
    @SerializedName("last_product") val lastProduct: String?, val error: String?)
data class MarketWatch(val products: List<MarketProduct>, val counts: MarketCounts,
    @SerializedName("catalog_total") val catalogTotal: Int, @SerializedName("anakin_configured") val anakinConfigured: Boolean,
    @SerializedName("refresh_job") val refreshJob: MarketJob?, val note: String?)
