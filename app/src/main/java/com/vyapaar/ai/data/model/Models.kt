package com.vyapaar.ai.data.model

import com.google.gson.JsonElement
import com.google.gson.annotations.SerializedName

data class Meta(
    val source: String = "",
    @SerializedName("source_detail") val sourceDetail: String = "",
    @SerializedName("as_of") val asOf: String = "",
    @SerializedName("date_offset_days") val dateOffsetDays: Int? = null,
    @SerializedName("sales_period") val salesPeriod: List<String>? = null,
    val note: String = "",
)

data class Health(
    val ok: Boolean = false,
    val source: String = "",
    @SerializedName("source_detail") val sourceDetail: String = "",
    val integrations: Map<String, Any>? = null,
    @SerializedName("default_test_phone") val defaultTestPhone: String? = null,
)

data class LoginRequest(val name: String, val email: String, @SerializedName("business_name") val businessName: String?)
data class User(val name: String, val email: String, @SerializedName("business_name") val businessName: String, val role: String = "owner")
data class LoginResponse(val token: String, val user: User)

data class Kpi(
    val key: String, val label: String, val value: Double, val display: String,
    @SerializedName("delta_abs") val deltaAbs: Double? = null,
    @SerializedName("delta_pct") val deltaPct: Double? = null,
    val vs: String? = null, val sub: String? = null, val count: Int? = null, val info: String? = null,
)

data class SeriesPoint(val date: String, val revenue: Double, @SerializedName("gross_profit") val grossProfit: Double, val orders: Int)
data class TopProduct(@SerializedName("product_id") val productId: String, val name: String, val revenue: Double)
data class AgentStatus(val key: String, val name: String, val tech: String, val status: String)
data class Period(val key: String? = null, val label: String, val from: String, val to: String)

data class Dashboard(
    val meta: Meta, val period: Period, val kpis: List<Kpi>, val series: List<SeriesPoint>,
    @SerializedName("top_products") val topProducts: List<TopProduct>,
    @SerializedName("pending_approvals") val pendingApprovals: Int,
    val agents: List<AgentStatus>,
    @SerializedName("collection_meta") val collectionMeta: Meta? = null,
)

data class PricePoint(val date: String, val old: Double, val new: Double, @SerializedName("change_pct") val changePct: Double, val notes: String)
data class Product(
    @SerializedName("product_id") val productId: String, val name: String, val category: String,
    @SerializedName("gst_rate") val gstRate: Double,
    @SerializedName("selling_price") val sellingPrice: Double,
    @SerializedName("unit_cost") val unitCost: Double,
    @SerializedName("cost_basis") val costBasis: String,
    val stock: Int, @SerializedName("reorder_point") val reorderPoint: Int,
    @SerializedName("supplier_id") val supplierId: String, val unit: String,
    @SerializedName("price_history") val priceHistory: List<PricePoint> = emptyList(),
)

data class ResearchRequest(@SerializedName("product_id") val productId: String?, val query: String?)
data class Offer(val source: String, val url: String?, val price: Double, @SerializedName("matched_text") val matchedText: String, @SerializedName("captured_at") val capturedAt: String?)
data class Source(val title: String?, val url: String?, val snippet: String?, val date: String?, @SerializedName("last_updated") val lastUpdated: String?)
data class ResearchSummary(val min: Double, val max: Double, val avg: Double, @SerializedName("your_price") val yourPrice: Double, @SerializedName("diff_vs_avg_pct") val diffVsAvgPct: Double, val insight: String)
data class Research(
    val id: String?, val status: String, val product: String, @SerializedName("product_id") val productId: String?,
    val query: String?, val offers: List<Offer> = emptyList(), val sources: List<Source> = emptyList(),
    val summary: ResearchSummary?, @SerializedName("started_at") val startedAt: String?,
    @SerializedName("completed_at") val completedAt: String?, val engine: String?, val note: String?, val error: String?,
)

data class Category(val id: String, val name: String)
data class Baseline(
    val revenue: Double, @SerializedName("gross_profit") val grossProfit: Double,
    @SerializedName("gross_margin_pct") val grossMarginPct: Double, val units: Int,
    val period: List<String>?, val categories: List<Category>, val initiatives: List<Map<String, String>>,
)
data class SimRequest(@SerializedName("price_change_pct") val priceChangePct: Double, @SerializedName("category_id") val categoryId: String?)
data class Fin(val revenue: Double, @SerializedName("gross_profit") val grossProfit: Double, val units: Long, @SerializedName("gross_margin_pct") val grossMarginPct: Double)
data class SimChange(@SerializedName("revenue_pct") val revenuePct: Double, @SerializedName("gross_profit_pct") val grossProfitPct: Double)
data class Simulation(@SerializedName("is_estimate") val isEstimate: Boolean, val baseline: Fin, val simulated: Fin, val change: SimChange, val assumptions: List<String>)

data class Supplier(
    @SerializedName("supplier_id") val supplierId: String, val name: String,
    @SerializedName("contact_person") val contactPerson: String, val email: String, val phone: String,
    val category: String, val reliability: Int, @SerializedName("po_count") val poCount: Int,
    @SerializedName("total_spend") val totalSpend: Double, @SerializedName("last_po") val lastPo: String?,
    @SerializedName("last_event") val lastEvent: Map<String, String>?,
)
data class SupplierDetail(
    @SerializedName("supplier_id") val supplierId: String, val name: String,
    @SerializedName("contact_person") val contactPerson: String, val email: String, val phone: String,
    val category: String, val reliability: Int, @SerializedName("po_count") val poCount: Int,
    @SerializedName("total_spend") val totalSpend: Double,
    @SerializedName("purchase_orders") val purchaseOrders: List<Map<String, String>>,
    val interactions: List<Map<String, String>>, val products: List<Product>,
    @SerializedName("low_stock") val lowStock: List<Product>, val calls: List<CallRecord>,
)

data class Receivable(
    @SerializedName("invoice_id") val invoiceId: String, @SerializedName("invoice_date") val invoiceDate: String,
    @SerializedName("due_date") val dueDate: String, @SerializedName("customer_id") val customerId: String,
    @SerializedName("customer_name") val customerName: String, @SerializedName("shop_name") val shopName: String,
    val phone: String, val amount: Double, @SerializedName("days_overdue") val daysOverdue: Int,
    @SerializedName("risk_tier") val riskTier: String?, val reliability: String?,
    @SerializedName("preferred_channel") val preferredChannel: String?,
)
data class Collections(val meta: Meta, val total: Double, @SerializedName("total_display") val totalDisplay: String, val count: Int, val items: List<Receivable>)
data class CollectionDetail(
    @SerializedName("invoice_id") val invoiceId: String, @SerializedName("invoice_date") val invoiceDate: String,
    @SerializedName("due_date") val dueDate: String, @SerializedName("customer_name") val customerName: String,
    @SerializedName("shop_name") val shopName: String, val amount: Double,
    @SerializedName("days_overdue") val daysOverdue: Int, @SerializedName("risk_tier") val riskTier: String?,
    @SerializedName("preferred_channel") val preferredChannel: String?,
    @SerializedName("risk_profile") val riskProfile: Map<String, String>?,
    val interactions: List<Map<String, String>>, val calls: List<CallRecord>,
    val meta: Meta? = null,
    val promises: List<Map<String, String>>? = null,
    val payments: List<Map<String, String>>? = null,
    @SerializedName("historical_call_logs") val historicalCallLogs: List<Map<String, String>>? = null,
    val outcomes: JsonElement? = null,
    @SerializedName("opted_out") val optedOut: Boolean = false,
    val status: String? = null,
)

data class LedgerEntry(val date: String, val type: String, val ref: String, val party: String, val debit: Double, val credit: Double, val status: String)
data class LedgerSummary(
    @SerializedName("sales_invoiced") val salesInvoiced: Double, val purchases: Double, val expenses: Double,
    val net: Double, @SerializedName("pending_entries") val pendingEntries: Int,
    @SerializedName("last_update_date") val lastUpdateDate: String?,
)
data class Ledger(val meta: Meta, val summary: LedgerSummary, val pending: List<LedgerEntry>, val entries: List<LedgerEntry>, val calls: List<CallRecord>,
    @SerializedName("new_entries") val newEntries: List<LedgerVoiceEntry>? = null,
    @SerializedName("new_entry_count") val newEntryCount: Int? = null)

data class LedgerVoiceEntry(val id: String, val party: String, val amount: Double, val currency: String,
    val statement: String, val status: String, val source: String,
    @SerializedName("source_id") val sourceId: String?, @SerializedName("created_at") val createdAt: String)
data class LedgerStatementRequest(val text: String, val source: String = "BOSS_VOICE",
    @SerializedName("source_id") val sourceId: String)
data class LedgerStatementResponse(val created: Boolean, val entry: LedgerVoiceEntry?, val reason: String?)

data class Approval(
    @SerializedName("ActionID") val actionId: String, @SerializedName("AgentType") val agentType: String,
    @SerializedName("EntityID") val entityId: String, @SerializedName("EntityName") val entityName: String,
    @SerializedName("ActionType") val actionType: String, @SerializedName("RiskTier") val riskTier: String,
    @SerializedName("Status") val status: String, @SerializedName("ReasoningSummary") val reasoning: String,
    @SerializedName("ProposedDate") val proposedDate: String,
    @SerializedName("decided_at") val decidedAt: String?,
)
data class DecisionRequest(val decision: String, val by: String?)

data class CallRequest(
    val purpose: String, @SerializedName("target_id") val targetId: String, val phone: String,
    val confirm: Boolean, @SerializedName("owner_name") val ownerName: String? = null,
    @SerializedName("business_name") val businessName: String? = null, val language: String? = null,
)
data class CallPreview(val agent: String, @SerializedName("user_data") val userData: Map<String, String>, val target: Map<String, String>, val warning: String,
    val provider: String? = null, @SerializedName("can_call") val canCall: Boolean = true,
    @SerializedName("config_blockers") val configBlockers: List<String>? = null,
    @SerializedName("blocked_reason") val blockedReason: String? = null)
data class CallRecord(
    val id: String, val purpose: String, val agent: String, @SerializedName("agent_role") val agentRole: String,
    val phone: String, val target: Map<String, String>?, val status: String,
    @SerializedName("created_at") val createdAt: String, @SerializedName("execution_id") val executionId: String?,
    val transcript: JsonElement?, @SerializedName("extracted_data") val extractedData: JsonElement?,
    @SerializedName("recording_url") val recordingUrl: String?, val error: String?,
    @SerializedName("raw_status") val rawStatus: String?,
    val provider: String? = null,
    @SerializedName("conversation_id") val conversationId: String? = null,
    @SerializedName("twilio_call_sid") val twilioCallSid: String? = null,
    @SerializedName("poll_error") val pollError: String? = null,
    @SerializedName("transcript_turns") val transcriptTurns: List<TranscriptTurn>? = null,
    @SerializedName("transcript_text") val transcriptText: String? = null,
    @SerializedName("excel_ready") val excelReady: Boolean? = null,
)

data class TranscriptTurn(val role: String?, val text: String, val speaker: String? = null,
    @SerializedName("timestamp_seconds") val timestampSeconds: Double? = null)

data class AdvisorSession(@SerializedName("agent_id") val agentId: String, @SerializedName("ws_url") val wsUrl: String, val mode: String)
data class AdvisorContext(val text: String)
data class ChatRequest(val message: String, @SerializedName("owner_name") val ownerName: String?,
    @SerializedName("message_id") val messageId: String = java.util.UUID.randomUUID().toString())
data class TraceItem(val agent: String, val detail: String)
data class ChatResponse(val agent: String, val text: String, val trace: List<TraceItem> = emptyList())
