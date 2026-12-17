package com.vyapaar.ai.excel

import org.junit.Assert.*
import org.junit.Test

class ExcelContractTest {
    @Test fun fixedReportNamesOnly() {
        assertEquals("VyapaarAI-Collections.xlsx", ExcelContract.fileName("collections"))
        assertEquals("VyapaarAI-Supplier-Quotes.xlsx", ExcelContract.fileName("suppliers"))
        assertEquals("VyapaarAI-Market-Prices.xlsx", ExcelContract.fileName("pricing"))
    }
    @Test(expected = IllegalArgumentException::class) fun rejectsPathTraversal() { ExcelContract.fileName("../state/calls.json") }
    @Test fun validatesExactSha256() {
        assertTrue(ExcelContract.validHash("a".repeat(64)))
        assertFalse(ExcelContract.validHash("a".repeat(63)))
        assertFalse(ExcelContract.validHash("z".repeat(64)))
        assertFalse(ExcelContract.validHash(null))
    }
    @Test fun activeCallDoesNotStopSync() {
        assertFalse("QUEUED" in ExcelContract.terminal)
        assertFalse("IN_PROGRESS" in ExcelContract.terminal)
        assertFalse("PROCESSING" in ExcelContract.terminal)
        assertTrue("COMPLETED" in ExcelContract.terminal)
        assertTrue("NO_ANSWER" in ExcelContract.terminal)
    }
}
