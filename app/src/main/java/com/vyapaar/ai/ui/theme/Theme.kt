package com.vyapaar.ai.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.vyapaar.ai.R

object V {
    val Forest = Color(0xFF1E4D1F)
    val ForestDark = Color(0xFF173D18)
    val ForestSoft = Color(0xFF2B5E2C)
    val Primary = Color(0xFF2E7D32)
    val Lime = Color(0xFFA8E063)
    val LimeSoft = Color(0xFFDDF3C4)
    val NavSelected = Color(0xFFC1E4CE)
    val NavAccent = Color(0xFF286B50)
    val Surface = Color(0xFFF7F9FB)
    val Card = Color.White
    val Ink = Color(0xFF243D35)
    val Muted = Color(0xFF687D74)
    val Line = Color(0xFFE5ECE9)
    val PosText = Color(0xFF2E7D32)
    val PosBg = Color(0xFFE8F5E3)
    val NegText = Color(0xFFD32F2F)
    val NegBg = Color(0xFFFDECEC)
    val Orange = Color(0xFFFF8A3D)
    val OrangeBg = Color(0xFFFFEDE1)
    val Yellow = Color(0xFFF6B700)
    val YellowBg = Color(0xFFFFF5D6)
    val Indigo = Color(0xFF5B5BD6)
    val IndigoBg = Color(0xFFE9E9FB)
    val Teal = Color(0xFF1E8E7E)
    val TealBg = Color(0xFFDDF3EF)
}

val Jakarta = FontFamily(
    Font(R.font.jakarta_regular, FontWeight.Normal),
    Font(R.font.jakarta_medium, FontWeight.Medium),
    Font(R.font.jakarta_semibold, FontWeight.SemiBold),
    Font(R.font.jakarta_bold, FontWeight.Bold),
)

private val base = TextStyle(fontFamily = Jakarta, color = V.Ink)
val VTypography = Typography(
    displaySmall = base.copy(fontWeight = FontWeight.Bold, fontSize = 30.sp),
    headlineMedium = base.copy(fontWeight = FontWeight.Bold, fontSize = 26.sp),
    headlineSmall = base.copy(fontWeight = FontWeight.Bold, fontSize = 22.sp),
    titleLarge = base.copy(fontWeight = FontWeight.Bold, fontSize = 20.sp),
    titleMedium = base.copy(fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
    titleSmall = base.copy(fontWeight = FontWeight.SemiBold, fontSize = 14.sp),
    bodyLarge = base.copy(fontSize = 15.sp),
    bodyMedium = base.copy(fontSize = 14.sp),
    bodySmall = base.copy(fontSize = 12.sp, color = V.Muted),
    labelLarge = base.copy(fontWeight = FontWeight.SemiBold, fontSize = 14.sp),
    labelMedium = base.copy(fontWeight = FontWeight.Medium, fontSize = 12.sp),
    labelSmall = base.copy(fontWeight = FontWeight.Medium, fontSize = 11.sp),
)

@Composable
fun VyapaarTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = V.Primary, onPrimary = Color.White, secondary = V.Lime, onSecondary = V.Forest,
            background = V.Surface, surface = V.Card, onSurface = V.Ink, onBackground = V.Ink,
            surfaceVariant = V.Surface, outline = V.Line, error = V.NegText,
        ),
        typography = VTypography,
        content = content,
    )
}
