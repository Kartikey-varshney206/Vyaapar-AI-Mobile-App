package com.vyapaar.ai.data.remote

import com.vyapaar.ai.data.model.*
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

interface VyapaarApi {
    @GET("api/health") suspend fun health(): Health
    @POST("api/auth/login") suspend fun login(@Body body: LoginRequest): LoginResponse

    @GET("api/dashboard") suspend fun dashboard(@Query("period") period: String): Dashboard

    @GET("api/products") suspend fun products(@Query("q") q: String, @Query("limit") limit: Int = 40): List<Product>
    @POST("api/price-advisor/research") suspend fun research(@Body body: ResearchRequest): Research
    @GET("api/price-advisor/history") suspend fun researchHistory(): List<Research>

    @GET("api/market-watch") suspend fun marketWatch(): MarketWatch
    @POST("api/market-watch/refresh") suspend fun refreshMarket(@Body body: ResearchRequest): MarketJob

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

    @POST("api/calls/preview") suspend fun callPreview(@Body body: CallRequest): CallPreview
    @POST("api/calls") suspend fun call(@Body body: CallRequest): CallRecord
    @GET("api/calls") suspend fun calls(): List<CallRecord>
    @GET("api/calls/{id}") suspend fun callStatus(@Path("id") id: String): CallRecord

    @GET("api/excel/status") suspend fun excelStatus(): com.vyapaar.ai.excel.ExcelManifest
    @retrofit2.http.Streaming
    @GET("api/excel/files/{key}") suspend fun excelFile(@Path("key") key: String): retrofit2.Response<okhttp3.ResponseBody>

    @GET("api/advisor/session") suspend fun advisorSession(): AdvisorSession
    @GET("api/advisor/context") suspend fun advisorContext(): AdvisorContext
    @POST("api/advisor/chat") suspend fun chat(@Body body: ChatRequest): ChatResponse
}
