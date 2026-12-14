package com.irisrobonium.rdkarm

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.viewmodel.compose.viewModel
import com.irisrobonium.rdkarm.ui.ArmScreen
import com.irisrobonium.rdkarm.ui.RdkArmTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent {
            RdkArmTheme {
                val vm: ArmViewModel = viewModel()
                ArmScreen(vm)
            }
        }
    }
}
