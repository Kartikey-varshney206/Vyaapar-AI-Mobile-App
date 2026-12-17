package com.vyapaar.ai.ui.components

import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.NotificationsNone
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.vyapaar.ai.R
import com.vyapaar.ai.ui.theme.V
import java.text.NumberFormat
import java.util.Locale
import kotlin.math.abs

// ---------- formatting
private val inLocale = Locale("en", "IN")
fun inr(v: Double, decimals: Int = 0): String {
    val f = NumberFormat.getCurrencyInstance(inLocale).apply { maximumFractionDigits = decimals; minimumFractionDigits = decimals }
    return f.format(v)
}
/** ₹ short form: 4.33 Cr, 6.45 L */
fun inrShort(v: Double): String = when {
    abs(v) >= 1e7 -> "₹%.2f Cr".format(v / 1e7)
    abs(v) >= 1e5 -> "₹%.2f L".format(v / 1e5)
    else -> inr(v)
}

// ---------- UI state
sealed interface UiState<out T> {
    data object Loading : UiState<Nothing>
    data class Success<T>(val data: T) : UiState<T>
    data class Error(val message: String) : UiState<Nothing>
}

@Composable
fun <T> StateHost(state: UiState<T>, onRetry: () -> Unit, empty: (T) -> Boolean = { false }, emptyText: String = "Nothing here yet", content: @Composable (T) -> Unit) {
    when (state) {
        UiState.Loading -> LoadingBox()
        is UiState.Error -> ErrorBox(state.message, onRetry)
        is UiState.Success -> if (empty(state.data)) EmptyBox(emptyText) else content(state.data)
    }
}

@Composable
fun LoadingBox(text: String = "Loading…") {
    Column(Modifier.fillMaxWidth().padding(48.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        CircularProgressIndicator(color = V.Primary, trackColor = V.LimeSoft)
        Spacer(Modifier.height(12.dp)); Text(text, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun ErrorBox(msg: String, onRetry: () -> Unit) {
    VCard(Modifier.padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconBadge(Icons.Filled.ErrorOutline, V.NegText, V.NegBg)
            Spacer(Modifier.width(12.dp))
            Text(msg, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        }
        Spacer(Modifier.height(12.dp))
        PillButton("Retry", Icons.Filled.Refresh, onClick = onRetry)
    }
}

@Composable
fun EmptyBox(text: String) {
    Column(Modifier.fillMaxWidth().padding(40.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        IconBadge(Icons.Filled.Inbox, V.Muted, V.Line, size = 52.dp)
        Spacer(Modifier.height(10.dp)); Text(text, style = MaterialTheme.typography.bodySmall)
    }
}

// ---------- primitives
@Composable
fun VCard(modifier: Modifier = Modifier, padding: Dp = 16.dp, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    val m = modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(V.Card)
        .let { if (onClick != null) it.clickable(onClick = onClick) else it }.padding(padding)
    Column(m.animateContentSize(), content = content)
}

@Composable
fun IconBadge(icon: ImageVector, tint: Color, bg: Color, size: Dp = 40.dp) {
    Box(
        Modifier.size(size + 6.dp).clip(CircleShape).background(V.Surface).padding(3.dp)
            .clip(CircleShape).background(bg),
        contentAlignment = Alignment.Center,
    ) { Icon(icon, null, tint = tint, modifier = Modifier.size(size * 0.5f)) }
}

@Composable
fun DeltaChip(pct: Double?) {
    if (pct == null) return
    val pos = pct >= 0
    Row(
        Modifier.clip(RoundedCornerShape(8.dp)).background(if (pos) V.PosBg else V.NegBg).padding(horizontal = 8.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text((if (pos) "+" else "") + "%.1f%%".format(pct), color = if (pos) V.PosText else V.NegText, style = MaterialTheme.typography.labelMedium)
        Spacer(Modifier.width(4.dp))
        Icon(if (pos) Icons.Filled.NorthEast else Icons.Filled.SouthEast, null, tint = if (pos) V.PosText else V.NegText, modifier = Modifier.size(12.dp))
    }
}

@Composable
fun Tag(text: String, fg: Color = V.Forest, bg: Color = V.LimeSoft) {
    Text(text, color = fg, style = MaterialTheme.typography.labelSmall,
        modifier = Modifier.clip(RoundedCornerShape(50)).background(bg).padding(horizontal = 9.dp, vertical = 3.dp))
}

@Composable
fun riskColors(tier: String?): Pair<Color, Color> = when (tier) {
    "High" -> V.NegText to V.NegBg
    "Medium" -> V.Yellow.copy(red = 0.75f) to V.YellowBg
    else -> V.PosText to V.PosBg
}

@Composable
fun PillButton(text: String, icon: ImageVector? = null, modifier: Modifier = Modifier, enabled: Boolean = true, color: Color = V.Primary, onClick: () -> Unit) {
    Button(onClick = onClick, enabled = enabled, modifier = modifier.height(46.dp), shape = RoundedCornerShape(50),
        colors = ButtonDefaults.buttonColors(containerColor = color, contentColor = Color.White, disabledContainerColor = V.Line),
        contentPadding = PaddingValues(horizontal = 20.dp)) {
        if (icon != null) { Icon(icon, null, Modifier.size(18.dp)); Spacer(Modifier.width(8.dp)) }
        Text(text, style = MaterialTheme.typography.labelLarge)
    }
}

@Composable
fun OutlinePill(text: String, selected: Boolean = false, trailing: ImageVector? = null, onClick: () -> Unit) {
    Row(
        Modifier.clip(RoundedCornerShape(50)).background(if (selected) V.Forest else V.Card)
            .border(1.dp, if (selected) V.Forest else V.Line, RoundedCornerShape(50))
            .clickable(onClick = onClick).padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(text, style = MaterialTheme.typography.labelMedium, color = if (selected) Color.White else V.Ink)
        if (trailing != null) { Spacer(Modifier.width(4.dp)); Icon(trailing, null, Modifier.size(14.dp), tint = if (selected) Color.White else V.Ink) }
    }
}

// ---------- header (reference: dark green bar with lime logo, pill search, bell, avatar)
@Composable
fun BusinessMark(size: Dp = 46.dp) {
    Image(painterResource(R.drawable.vyapaar_brand), "Vyapaar AI business logo", Modifier.size(size))
}

@Composable
fun AppHeader(initials: String, onSearch: () -> Unit, onBell: () -> Unit, onAvatar: () -> Unit, bellDot: Boolean) {
    Row(
        Modifier.fillMaxWidth().background(V.Forest).statusBarsPadding().padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(46.dp).clip(CircleShape).background(V.Lime), contentAlignment = Alignment.Center) {
            BusinessMark()
        }
        Spacer(Modifier.weight(1f))
        Row(
            Modifier.clip(RoundedCornerShape(50)).background(V.ForestSoft).padding(4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(Modifier.clip(RoundedCornerShape(50)).clickable(onClick = onSearch).padding(horizontal = 12.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(14.dp).clip(CircleShape).background(Color.White))
                Spacer(Modifier.width(8.dp))
                Text("ASK AI", color = Color.White.copy(alpha = .85f), style = MaterialTheme.typography.labelMedium, letterSpacing = 1.sp)
                Spacer(Modifier.width(26.dp))
            }
            Box(Modifier.size(38.dp).clip(CircleShape).clickable(onClick = onBell), contentAlignment = Alignment.Center) {
                Icon(Icons.Outlined.NotificationsNone, "Approvals", tint = Color.White)
                if (bellDot) Box(Modifier.align(Alignment.TopEnd).padding(9.dp).size(7.dp).clip(CircleShape).background(V.Lime))
            }
            Spacer(Modifier.width(4.dp))
            Box(Modifier.size(38.dp).clip(CircleShape).background(V.Lime).clickable(onClick = onAvatar), contentAlignment = Alignment.Center) {
                Text(initials, color = V.Forest, fontWeight = FontWeight.Bold, fontSize = 14.sp)
            }
        }
    }
}

@Composable
fun SubHeader(title: String, subtitle: String? = null, onBack: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(V.Forest).statusBarsPadding().padding(horizontal = 8.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back", tint = Color.White) }
        Column(Modifier.weight(1f)) {
            Text(title, color = Color.White, style = MaterialTheme.typography.titleLarge.copy(color = Color.White), maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (subtitle != null) Text(subtitle, color = V.Lime, style = MaterialTheme.typography.labelMedium.copy(color = V.Lime))
        }
    }
}

/** White sheet with rounded top corners sitting on the green header, as in the reference. */
@Composable
fun Sheet(content: @Composable ColumnScope.() -> Unit) {
    Box(Modifier.fillMaxWidth().background(V.Forest)) {
        Column(Modifier.fillMaxSize().clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)).background(V.Surface), content = content)
    }
}

// ---------- KPI card (2x2 grid in the reference)
@Composable
fun KpiCard(label: String, value: String, sub: String?, delta: Double?, icon: ImageVector, tint: Color, bg: Color, modifier: Modifier = Modifier, onClick: (() -> Unit)? = null) {
    Box(modifier) {
        VCard(padding = 14.dp, onClick = onClick) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(label, style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.Medium), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, false))
                Spacer(Modifier.width(4.dp))
                Icon(Icons.Outlined.Info, null, tint = V.Primary, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(44.dp))
            }
            Spacer(Modifier.height(8.dp))
            Text(value, style = MaterialTheme.typography.headlineSmall, maxLines = 1)
            Spacer(Modifier.height(6.dp))
            if (sub != null) Text(sub, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(8.dp))
            if (delta != null) DeltaChip(delta) else Spacer(Modifier.height(20.dp))
        }
        Box(Modifier.align(Alignment.TopEnd).offset(x = 4.dp, y = (-4).dp)) { IconBadge(icon, tint, bg, 36.dp) }
    }
}

// ---------- hatched band chart (reference: striped lime band, highlight point + bubble)
@Composable
fun HatchedBandChart(upper: List<Double>, lower: List<Double>, labels: List<String>, highlight: Int, bubble: String, modifier: Modifier = Modifier) {
    if (upper.size < 2) { EmptyBox("Not enough data for a chart"); return }
    val maxV = (upper.maxOrNull() ?: 1.0).coerceAtLeast(1.0)
    Column(modifier) {
        Row {
            Column(Modifier.height(190.dp).width(46.dp), verticalArrangement = Arrangement.SpaceBetween) {
                listOf(maxV, maxV / 2, 0.0).forEach { Text(inrShort(it).replace("₹", ""), style = MaterialTheme.typography.labelSmall.copy(color = V.Muted)) }
            }
            Box(Modifier.weight(1f).height(190.dp)) {
                Canvas(Modifier.fillMaxSize()) {
                    val w = size.width; val h = size.height
                    val n = upper.size
                    fun x(i: Int) = w * i / (n - 1)
                    fun y(v: Double) = (h - (v / maxV * (h - 12)) - 6).toFloat()
                    // grid
                    for (g in 0..2) drawLine(V.Line, Offset(0f, h * g / 2), Offset(w, h * g / 2), 1f)
                    val band = Path().apply {
                        moveTo(x(0), y(upper[0])); for (i in 1 until n) lineTo(x(i), y(upper[i]))
                        for (i in n - 1 downTo 0) lineTo(x(i), y(lower[i])); close()
                    }
                    drawPath(band, V.LimeSoft)
                    clipPath(band) {
                        var s = -h
                        while (s < w + h) { drawLine(V.Lime, Offset(s, h), Offset(s + h, 0f), 5f); s += 14f }
                    }
                    val up = Path().apply { moveTo(x(0), y(upper[0])); for (i in 1 until n) lineTo(x(i), y(upper[i])) }
                    val lo = Path().apply { moveTo(x(0), y(lower[0])); for (i in 1 until n) lineTo(x(i), y(lower[i])) }
                    drawPath(up, V.Lime, style = Stroke(3f)); drawPath(lo, V.Lime.copy(alpha = .7f), style = Stroke(2f))
                    for (i in 0 until n) { drawCircle(V.Lime, 5f, Offset(x(i), y(upper[i]))); drawCircle(V.Lime, 4f, Offset(x(i), y(lower[i]))) }
                    val hi = highlight.coerceIn(0, n - 1)
                    drawLine(V.Forest, Offset(x(hi), y(upper[hi])), Offset(x(hi), y(lower[hi])), 5f)
                    drawCircle(V.Forest, 7f, Offset(x(hi), y(upper[hi]))); drawCircle(V.Forest, 7f, Offset(x(hi), y(lower[hi])))
                }
                // bubble
                val frac = highlight.toFloat() / (upper.size - 1)
                BoxWithConstraints(Modifier.fillMaxSize()) {
                    val xOff = (maxWidth * frac - 28.dp).coerceIn(0.dp, maxWidth - 64.dp)
                    Text(bubble, color = Color.White, style = MaterialTheme.typography.labelSmall.copy(color = Color.White, fontWeight = FontWeight.Bold),
                        modifier = Modifier.offset(x = xOff, y = 70.dp).clip(RoundedCornerShape(50)).background(V.Forest).padding(horizontal = 8.dp, vertical = 4.dp))
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        Row(Modifier.fillMaxWidth().padding(start = 46.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            labels.forEach { Text(it, style = MaterialTheme.typography.labelMedium.copy(color = V.Muted)) }
        }
    }
}

/** Simple horizontal comparison bars (baseline vs simulated). */
@Composable
fun CompareBar(label: String, a: Double, b: Double, aLabel: String = "Actual", bLabel: String = "Simulated") {
    val m = maxOf(a, b, 1.0)
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Text(label, style = MaterialTheme.typography.titleSmall)
        Spacer(Modifier.height(6.dp))
        listOf(Triple(aLabel, a, V.Forest), Triple(bLabel, b, V.Lime)).forEach { (l, v, c) ->
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 3.dp)) {
                Text(l, style = MaterialTheme.typography.labelSmall.copy(color = V.Muted), modifier = Modifier.width(70.dp))
                Box(Modifier.weight(1f).height(14.dp).clip(RoundedCornerShape(50)).background(V.Line)) {
                    Box(Modifier.fillMaxHeight().fillMaxWidth((v / m).toFloat().coerceIn(0.02f, 1f)).clip(RoundedCornerShape(50)).background(c))
                }
                Spacer(Modifier.width(8.dp))
                Text(inrShort(v), style = MaterialTheme.typography.labelMedium, modifier = Modifier.width(78.dp))
            }
        }
    }
}

// ---------- floating pill bottom nav (reference)
data class NavItem(val route: String, val label: String, val icon: ImageVector)

@Composable
fun PillBottomNav(items: List<NavItem>, current: String?, onSelect: (String) -> Unit, modifier: Modifier = Modifier) {
    Row(
        modifier.navigationBarsPadding().padding(bottom = 10.dp).clip(RoundedCornerShape(50)).background(V.Card)
            .border(1.dp, V.Line, RoundedCornerShape(50)).padding(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        items.forEach { item ->
            val sel = item.route == current
            Row(
                Modifier.clip(RoundedCornerShape(50)).background(if (sel) V.NavSelected else Color.Transparent)
                    .clickable { onSelect(item.route) }.padding(horizontal = if (sel) 14.dp else 13.dp, vertical = 11.dp)
                    .animateContentSize(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(item.icon, item.label, tint = if (sel) V.NavAccent else V.Muted, modifier = Modifier.size(21.dp))
                if (sel) { Spacer(Modifier.width(6.dp)); Text(item.label.uppercase(), color = V.NavAccent, style = MaterialTheme.typography.labelMedium.copy(color = V.NavAccent, fontWeight = FontWeight.SemiBold)) }
            }
        }
    }
}

@Composable
fun SectionTitle(text: String, action: String? = null, onAction: (() -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
        if (action != null && onAction != null) Text(action, style = MaterialTheme.typography.labelLarge.copy(color = V.Primary), modifier = Modifier.clickable(onClick = onAction))
    }
}

@Composable
fun SourceNote(text: String) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Filled.Storage, null, tint = V.Muted, modifier = Modifier.size(13.dp))
        Spacer(Modifier.width(6.dp))
        Text(text, style = MaterialTheme.typography.labelSmall.copy(color = V.Muted))
    }
}

@Composable
fun KeyValue(k: String, v: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Text(k, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
        Text(v, style = MaterialTheme.typography.labelLarge)
    }
}

@Composable
fun SearchField(value: String, onChange: (String) -> Unit, placeholder: String, modifier: Modifier = Modifier, onSubmit: (() -> Unit)? = null) {
    OutlinedTextField(
        value = value, onValueChange = onChange, placeholder = { Text(placeholder, style = MaterialTheme.typography.bodyMedium.copy(color = V.Muted)) },
        leadingIcon = { Icon(Icons.Filled.Search, null, tint = V.Muted) },
        trailingIcon = if (onSubmit != null) ({ IconButton(onClick = onSubmit) { Icon(Icons.Filled.ArrowForward, "Go", tint = V.Primary) } }) else null,
        singleLine = true, shape = RoundedCornerShape(50),
        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = V.Card, unfocusedContainerColor = V.Card, focusedBorderColor = V.Primary, unfocusedBorderColor = V.Line),
        modifier = modifier.fillMaxWidth(),
    )
}

@Composable
fun statusColors(status: String): Pair<Color, Color> = when (status) {
    "COMPLETED", "Approved", "Auto-Applied", "DONE" -> V.PosText to V.PosBg
    "FAILED", "NO_ANSWER", "BUSY", "Rejected", "NO_RESULTS" -> V.NegText to V.NegBg
    else -> V.Forest to V.YellowBg
}
