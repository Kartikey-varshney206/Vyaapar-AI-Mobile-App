package com.vyapaar.ai.data

import org.junit.Assert.*
import org.junit.Test

class ConnectionValidationTest {
    @Test fun hotspotAndEthernetAddressesAreNormalised() {
        assertEquals("http://192.168.137.1:8000/", ConnectionValidation.normalise(" 192.168.137.1:8000 "))
        assertEquals("http://192.0.2.10:8000/", ConnectionValidation.normalise("http://192.0.2.10:8000/"))
    }
    @Test fun httpsAndMountedBasePathsArePreserved() {
        assertEquals("https://example.com/backend/", ConnectionValidation.normalise("https://example.com/backend"))
    }
    @Test fun ipv6BaseUrlIsAccepted() {
        assertEquals("http://[::1]:8000/", ConnectionValidation.normalise("http://[::1]:8000"))
    }
    @Test fun credentialsQueriesAndFragmentsAreRejected() {
        listOf("https://user:password@example.com", "http://example.com?token=private", "http://example.com/#key").forEach { reject(it) }
    }
    @Test fun invalidSchemesHostsAndPortsAreRejected() {
        listOf("", "ftp://example.com", "http://", "http://192.168.137.1:0", "http://example.com:65536", "not a host").forEach { reject(it) }
    }
    @Test fun explicitValidPortBoundariesAreAccepted() {
        assertEquals("http://localhost:1/", ConnectionValidation.normalise("http://localhost:1"))
        assertEquals("http://localhost:65535/", ConnectionValidation.normalise("http://localhost:65535"))
    }
    private fun reject(value: String) {
        try { ConnectionValidation.normalise(value); fail("Accepted invalid URL: $value") } catch (_: IllegalArgumentException) { }
    }
}
