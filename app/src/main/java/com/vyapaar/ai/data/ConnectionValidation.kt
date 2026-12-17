package com.vyapaar.ai.data

import java.net.URI

object ConnectionValidation {
    fun normalise(input: String): String {
        var url = input.trim()
        require(url.isNotBlank()) { "Enter the laptop's backend URL" }
        if (!url.contains("://")) url = "http://$url"
        val uri = runCatching { URI(url) }.getOrElse { throw IllegalArgumentException("Enter a valid backend URL") }
        require(uri.scheme in setOf("http", "https") && !uri.host.isNullOrBlank()) { "Use an http:// or https:// backend URL" }
        require(uri.userInfo == null && uri.fragment == null && uri.query == null) { "Use the backend base URL, without credentials, query or fragment" }
        require(uri.port == -1 || uri.port in 1..65535) { "Backend port must be between 1 and 65535" }
        return if (url.endsWith('/')) url else "$url/"
    }
}
