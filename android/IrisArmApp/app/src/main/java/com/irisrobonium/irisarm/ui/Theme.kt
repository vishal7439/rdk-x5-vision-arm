package com.irisrobonium.irisarm.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/** Dark, high-contrast colours for a workbench (same family as NIMO and the RDK Arm app). */
private val IrisColors = darkColorScheme(
    primary = Color(0xFF4FC3B5),
    onPrimary = Color(0xFF00201C),
    primaryContainer = Color(0xFF16423C),
    onPrimaryContainer = Color(0xFFB8F2E9),
    secondary = Color(0xFFF2B35B),
    onSecondary = Color(0xFF2A1800),
    secondaryContainer = Color(0xFF4A3410),
    onSecondaryContainer = Color(0xFFFFDDB0),
    background = Color(0xFF0D1117),
    onBackground = Color(0xFFE3E8EA),
    surface = Color(0xFF161D23),
    onSurface = Color(0xFFE3E8EA),
    surfaceVariant = Color(0xFF223038),
    onSurfaceVariant = Color(0xFFB8C4C8),
    error = Color(0xFFE5484D),
    onError = Color.White,
)

/** Stop red, used only for STOP. */
val StopRed = Color(0xFFD32F2F)
val GoodGreen = Color(0xFF3FB950)

@Composable
fun IrisTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = IrisColors, content = content)
}
