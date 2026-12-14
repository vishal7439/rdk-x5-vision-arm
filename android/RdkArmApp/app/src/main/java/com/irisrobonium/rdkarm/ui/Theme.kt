package com.irisrobonium.rdkarm.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val ArmColors = darkColorScheme(
    primary = Color(0xFF4FC3B5),
    onPrimary = Color(0xFF00201C),
    secondary = Color(0xFFF2B35B),
    onSecondary = Color(0xFF2A1800),
    background = Color(0xFF101417),
    onBackground = Color(0xFFE3E8EA),
    surface = Color(0xFF182025),
    onSurface = Color(0xFFE3E8EA),
    surfaceVariant = Color(0xFF223038),
    onSurfaceVariant = Color(0xFFB8C4C8),
    error = Color(0xFFE5484D),
    onError = Color.White,
)

@Composable
fun RdkArmTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = ArmColors, content = content)
}
