package com.irisrobonium.irisarm

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.LaunchedEffect
import androidx.core.content.ContextCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import com.irisrobonium.irisarm.ui.IrisApp
import com.irisrobonium.irisarm.ui.IrisTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val hasMic = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        setContent {
            IrisTheme {
                val vm: IrisViewModel = viewModel()
                LaunchedEffect(Unit) { if (hasMic) vm.micPermission = true }
                val askMic = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
                    vm.micPermission = granted
                    if (granted) vm.micTap()
                }
                IrisApp(vm, onAskMic = { askMic.launch(Manifest.permission.RECORD_AUDIO) })
            }
        }
    }
}
