package com.vyapaar.ai.data.model

import com.google.gson.annotations.SerializedName

data class AndroidLogin(val account: String, val password: String, val role: String)
data class AndroidActivation(val code: String, val password: String)
data class AndroidActivationResult(val account: String)
data class AndroidAccount(
    val token: String? = null,
    val role: String,
    val name: String,
    val id: String? = null,
    val onboarded: Boolean = false,
    val profile: SupplierOnboarding? = null,
)
data class SupplierOnboarding(
    val contact: String = "",
    val email: String = "",
    val phone: String = "",
    val address: String = "",
    val categories: String = "",
    @SerializedName("delivery_area") val deliveryArea: String = "",
    val gstin: String = "",
)
data class PortalSupplier(
    val id: String,
    val name: String,
    val existing: Boolean,
    val onboarded: Boolean,
    val profile: SupplierOnboarding?,
    val category: String?,
)
data class SupplierNameRequest(val name: String)
data class SupplierInvitation(val code: String)
data class SupplierOrder(
    val id: String,
    @SerializedName("supplier_id") val supplierId: String,
    val state: String,
    val items: String,
    @SerializedName("delivery_at") val deliveryAt: String?,
    val instructions: String,
    @SerializedName("response_at") val responseAt: String?,
)
data class CreateSupplierOrder(
    @SerializedName("supplier_id") val supplierId: String,
    @SerializedName("source_call") val sourceCall: String?,
    val items: String,
    @SerializedName("delivery_at") val deliveryAt: String,
    val instructions: String,
)
data class SupplierOrderDecision(
    val state: String,
    @SerializedName("delivery_at") val deliveryAt: String? = null,
)
data class PortalId(val id: String)
data class VerifiedSupplierCall(
    val id: String,
    @SerializedName("supplier_id") val supplierId: String,
    val transcript: String,
    @SerializedName("suggested_items") val suggestedItems: String,
    @SerializedName("suggested_delivery") val suggestedDelivery: String,
)
data class SupplierOrderCall(
    @SerializedName("supplier_id") val supplierId: String,
    @SerializedName("order_details") val orderDetails: String,
    @SerializedName("recipient_phone") val recipientPhone: String,
    val confirm: Boolean = false,
)
