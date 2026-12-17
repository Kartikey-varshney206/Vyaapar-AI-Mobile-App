package com.vyapaar.ai.excel

import com.google.gson.annotations.SerializedName

object ExcelContract {
    const val MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    val names = linkedMapOf(
        "collections" to "VyapaarAI-Collections.xlsx",
        "suppliers" to "VyapaarAI-Supplier-Quotes.xlsx",
        "pricing" to "VyapaarAI-Market-Prices.xlsx"
    )
    val titles = mapOf("collections" to "Collection promises", "suppliers" to "Supplier quotes", "pricing" to "Market prices")
    val terminal = setOf("COMPLETED", "FAILED", "NO_ANSWER", "BUSY", "CANCELLED")
    fun fileName(key: String) = requireNotNull(names[key]) { "Unknown Excel report" }
    fun validHash(value: String?) = value != null && Regex("[a-fA-F0-9]{64}").matches(value)
}

data class ExcelFileInfo(
    val key: String, val name: String,
    @SerializedName("row_count") val rowCount: Int = 0,
    @SerializedName("updated_at") val updatedAt: String? = null,
    val sha256: String = "", val size: Long = 0,
    val sheets: List<String> = emptyList()
)
data class ExcelManifest(val revision: String = "", @SerializedName("updated_at") val updatedAt: String? = null, val files: List<ExcelFileInfo> = emptyList())
data class ExcelPhoneFile(val info: ExcelFileInfo, val savedAt: String, val downloadsUri: String? = null)
data class ExcelSyncState(val files: List<ExcelPhoneFile> = emptyList(), val syncing: Boolean = false, val error: String? = null, val checkedAt: String? = null)
