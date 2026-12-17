package com.vyapaar.ai.voice

/** G.711 mu-law conversion; PCM samples are signed 16-bit, little endian. */
object AudioEncoding {
    fun decodeMuLaw(data: ByteArray): ByteArray = ByteArray(data.size * 2).also { out ->
        data.forEachIndexed { i, value ->
            val u = value.toInt().inv() and 255
            val magnitude = (((u and 15) shl 3) + 132) shl ((u shr 4) and 7)
            val sample = if ((u and 128) != 0) 132 - magnitude else magnitude - 132
            out[i * 2] = sample.toByte(); out[i * 2 + 1] = (sample shr 8).toByte()
        }
    }
    fun encodeMuLaw(pcm: ByteArray): ByteArray = ByteArray(pcm.size / 2).also { out ->
        out.indices.forEach { i ->
            val sample = ((pcm[i * 2].toInt() and 255) or (pcm[i * 2 + 1].toInt() shl 8)).toShort().toInt()
            val sign = if (sample < 0) 128 else 0
            val magnitude = kotlin.math.abs(sample).coerceAtMost(32635) + 132
            var exponent = 7; var mask = 0x4000
            while (exponent > 0 && magnitude and mask == 0) { exponent--; mask = mask shr 1 }
            val mantissa = (magnitude shr (exponent + 3)) and 15
            out[i] = (sign or (exponent shl 4) or mantissa).inv().toByte()
        }
    }
}
