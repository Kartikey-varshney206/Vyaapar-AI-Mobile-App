package com.vyapaar.ai.data.remote

import com.vyapaar.ai.data.model.*
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface VyapaarApi {
    @GET("api/health") suspend fun health(): Health
    @POST("api/auth/login") suspend fun login(@Body body: LoginRequest): LoginResponse
    @POST("api/mobile/login") suspend fun androidLogin(@Body body: AndroidLogin): AndroidAccount
    @POST("api/mobile/activate") suspend fun androidActivate(@Body body: AndroidActivation): AndroidActivationResult
    @POST("api/mobile/logout") suspend fun androidLogout()
    @GET("api/mobile/me") suspend fun androidAccount(): AndroidAccount
    @PUT("api/mobile/profile") suspend fun saveSupplierProfile(@Body body: SupplierOnboarding)
    @GET("api/mobile/suppliers") suspend fun portalSuppliers(): List<PortalSupplier>
    @POST("api/mobile/suppliers") suspend fun createSupplier(@Body body: SupplierNameRequest): PortalId
    @POST("api/mobile/suppliers/{id}/invite") suspend fun inviteSupplier(@Path("id") id: String): SupplierInvitation
    @GET("api/mobile/orders") suspend fun supplierOrders(): List<SupplierOrder>
    @POST("api/mobile/orders") suspend fun createSupplierOrder(@Body body: CreateSupplierOrder): PortalId
    @POST("api/mobile/orders/{id}/decision") suspend fun decideSupplierOrder(@Path("id") id: String, @Body body: SupplierOrderDecision)
    @GET("api/mobile/supplier-calls") suspend fun verifiedSupplierCalls(): List<VerifiedSupplierCall>
    @POST("api/mobile/supplier-order-call") suspend fun previewSupplierOrderCall(@Body body: SupplierOrderCall): CallPreview
    @POST("api/mobile/supplier-order-call") suspend fun submitSupplierOrderCall(@Body body: SupplierOrderCall): CallRecord
    @POST("api/mobile/advisor/dry-run") suspend fun advisorDryRun(@Body body: ChatRequest): ChatResponse

    @GET("api/dashboard") suspend fun dashboard(@Query("period") period: String): Dashboard

    @GET("api/products") suspend fun products(@Query("q") q: String, @Query("limit") limit: Int = 40): List<Product>
    @POST("api/price-advisor/research") suspend fun research(@Body body: ResearchRequest): Research
    @GET("api/price-advisor/history") suspend fun researchHistory(): List<Research>

    @GET("api/market-watch") suspend fun marketWatch(): MarketWatch
    @POST("api/market-watch/refresh") suspend fun refreshMarket(@Body body: ResearchRequest): MarketJob
    @POST("api/product-prices/check") suspend fun checkProductPrices(@Body body: ProductPriceRequest): ProductPriceResults

    @POST("api/khata/shops") suspend fun createKhataShop(@Body body: KhataShopRequest): KhataShop
    @POST("api/khata/suggest") suspend fun suggestKhataRows(@Body body: KhataSuggestionRequest): List<KhataEntry>
    @POST("api/khata/pages") suspend fun saveKhataPage(@Header("X-Khata-Token") token: String, @Body body: KhataPage): KhataSaved
    @GET("api/khata/search") suspend fun searchKhata(@Header("X-Khata-Token") token: String, @Query("q") query: String): KhataMatches

    @GET("api/growth/baseline") suspend fun baseline(@Query("category_id") categoryId: String?): Baseline
    @POST("api/growth/simulate") suspend fun simulate(@Body body: SimRequest): Simulation

    @GET("api/suppliers") suspend fun suppliers(@Query("q") q: String): List<Supplier>
    @GET("api/suppliers/{id}") suspend fun supplier(@Path("id") id: String): SupplierDetail

    @GET("api/collections") suspend fun collections(@Query("filter") filter: String, @Query("q") q: String): Collections
    @GET("api/collections/{id}") suspend fun collection(@Path("id") id: String): CollectionDetail

    @GET("api/ledger") suspend fun ledger(): Ledger
    @POST("api/ledger/voice-entry") suspend fun ledgerStatement(@Body body: LedgerStatementRequest): LedgerStatementResponse
    @POST("api/ledger/entries/{id}/dismiss") suspend fun dismissLedgerEntry(@Path("id") id: String): LedgerVoiceEntry

    @GET("api/approvals") suspend fun approvals(): List<Approval>
    @POST("api/approvals/{id}") suspend fun decide(@Path("id") id: String, @Body body: DecisionRequest): Approval

    @POST("api/mobile/calls/preview") suspend fun callPreview(@Body body: CallRequest): CallPreview
    @POST("api/calls") suspend fun call(@Body body: CallRequest): CallRecord
    @GET("api/calls") suspend fun calls(): List<CallRecord>
    @GET("api/calls/{id}") suspend fun callStatus(@Path("id") id: String): CallRecord

    @GET("api/excel/status") suspend fun excelStatus(): com.vyapaar.ai.excel.ExcelManifest
    @retrofit2.http.Streaming
    @GET("api/excel/files/{key}") suspend fun excelFile(@Path("key") key: String): retrofit2.Response<okhttp3.ResponseBody>

    @GET("api/advisor/session") suspend fun advisorSession(): AdvisorSession
    @GET("api/advisor/context") suspend fun advisorContext(): AdvisorContext
    @POST("api/advisor/chat") suspend fun chat(@Body body: ChatRequest, @Header("X-Khata-Token") khataToken: String? = null): ChatResponse
}
