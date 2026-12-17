package com.vyapaar.ai.ui.screens

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import com.vyapaar.ai.R
import com.vyapaar.ai.ui.theme.V
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Short native launch animation; never starts voice or contacts an AI provider. */
@Composable
fun AnimatedSplash(onFinished: () -> Unit) {
    val opacity = remember { Animatable(0f) }
    val scale = remember { Animatable(.72f) }
    val tilt = remember { Animatable(-6f) }
    val halo = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        coroutineScope {
            launch { opacity.animateTo(1f, tween(230)) }
            launch { scale.animateTo(1f, spring(dampingRatio = .68f, stiffness = 210f)) }
            launch { tilt.animateTo(0f, spring(dampingRatio = .72f, stiffness = 190f)) }
            launch { halo.animateTo(1f, tween(850)) }
        }
        delay(150)
        opacity.animateTo(0f, tween(160))
        onFinished()
    }
    Box(Modifier.fillMaxSize().background(V.ForestDark), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.graphicsLayer { alpha = opacity.value }) {
            Box(Modifier.size(240.dp), contentAlignment = Alignment.Center) {
                Box(Modifier.size(190.dp).graphicsLayer {
                    scaleX = 1f + halo.value * .32f; scaleY = scaleX; alpha = (1f - halo.value) * .6f
                }.border(2.dp, V.Lime, CircleShape))
                Box(Modifier.size(164.dp).graphicsLayer {
                    scaleX = scale.value; scaleY = scale.value; rotationZ = tilt.value
                }.background(V.NavSelected, CircleShape), contentAlignment = Alignment.Center) {
                    Image(painterResource(R.drawable.vyapaar_brand), "Animated Vyapaar AI business logo", Modifier.size(230.dp))
                }
            }
            Text("Vyapaar AI", style = MaterialTheme.typography.displaySmall, color = Color.White)
            Spacer(Modifier.height(10.dp))
            Text("Your business. One intelligent companion.", style = MaterialTheme.typography.bodyMedium, color = Color.White.copy(alpha = .8f))
        }
    }
}
