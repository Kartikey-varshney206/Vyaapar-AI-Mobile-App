package com.vyapaar.ai.voice

import org.junit.Assert.*
import org.junit.Test
import kotlin.math.abs

class AudioEncodingTest {
    private fun pcm(vararg samples: Int): ByteArray = samples.flatMap { listOf(it.toByte(), (it shr 8).toByte()) }.toByteArray()
    private fun samples(bytes: ByteArray): List<Int> = (bytes.indices step 2).map {
        ((bytes[it].toInt() and 255) or (bytes[it + 1].toInt() shl 8)).toShort().toInt()
    }
    @Test fun zeroEncodesAsMuLawSilence() { assertArrayEquals(byteArrayOf(255.toByte()), AudioEncoding.encodeMuLaw(pcm(0))) }
    @Test fun knownMuLawDecodeVectors() {
        assertEquals(listOf(0, 0, 32124, -32124), samples(AudioEncoding.decodeMuLaw(byteArrayOf(255.toByte(), 127, 128.toByte(), 0))))
    }
    @Test fun knownSignedEncodeVectors() {
        assertArrayEquals(byteArrayOf(206.toByte(), 78), AudioEncoding.encodeMuLaw(pcm(1000, -1000)))
    }
    @Test fun roundTripRetainsSignAndG711Accuracy() {
        val input = intArrayOf(-32768, -20000, -1000, -100, 0, 100, 1000, 20000, 32767)
        val decoded = samples(AudioEncoding.decodeMuLaw(AudioEncoding.encodeMuLaw(pcm(*input))))
        input.zip(decoded).forEach { (original, restored) ->
            assertTrue("$original became $restored", abs(original - restored) <= maxOf(32.0, abs(original) * .04))
            if (original != 0) assertEquals(original > 0, restored > 0)
        }
    }
    @Test fun emptyAndIncompleteInputAreSafe() {
        assertTrue(AudioEncoding.encodeMuLaw(byteArrayOf()).isEmpty())
        assertTrue(AudioEncoding.decodeMuLaw(byteArrayOf()).isEmpty())
        assertTrue(AudioEncoding.encodeMuLaw(byteArrayOf(1)).isEmpty())
    }
}
