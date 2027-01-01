package com.mrlee.dadoubao

import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.mrlee.dadoubao.config.AppConfig
import com.mrlee.dadoubao.databinding.ActivityMainBinding
import com.mrlee.dadoubao.update.ApkInstaller
import com.mrlee.dadoubao.update.ReleasePackage
import com.mrlee.dadoubao.update.UpdateInfo
import com.mrlee.dadoubao.update.UpdateManager
import com.mrlee.dadoubao.web.NativeBridge
import com.mrlee.dadoubao.web.WebViewManager
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity(), NativeBridge.Listener {

    private lateinit var binding: ActivityMainBinding
    private lateinit var webManager: WebViewManager
    private lateinit var updateManager: UpdateManager
    private lateinit var installer: ApkInstaller

    private var backPressedAt = 0L
    private var updateDialog: AlertDialog? = null
    private var progressDialog: AlertDialog? = null

    /** 网页文件选择：用 SAF 打开文档，支持多选 */
    private val filePicker =
        registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
            if (webManager.fileChooser.hasPending()) {
                webManager.fileChooser.deliver(uris.takeIf { it.isNotEmpty() }?.toTypedArray())
            }
        }

    private val notificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        updateManager = UpdateManager(this)
        installer = ApkInstaller(this)

        webManager = WebViewManager(
            context = this,
            webView = binding.webView,
            bridgeListener = this,
            onProgress = { showLoadingProgress(it) },
            onMainFrameError = { showErrorOverlay() },
        )
        webManager.setup()

        binding.retryButton.setOnClickListener {
            hideOverlay()
            webManager.loadHome()
        }

        // 域名已内置，直接加载档案库首页
        webManager.loadHome()

        maybeRequestNotificationPermission()
        scheduleAutoUpdateCheck()
    }

    // ---------- 界面状态 ----------

    private fun showLoadingProgress(progress: Int) {
        if (progress in 1..99) {
            binding.progressBar.visibility = View.VISIBLE
            binding.progressBar.progress = progress
        } else {
            binding.progressBar.visibility = View.GONE
        }
    }

    private fun showErrorOverlay() {
        binding.overlay.visibility = View.VISIBLE
        binding.overlaySpinner.visibility = View.GONE
        binding.overlayText.text = getString(R.string.update_failed)
        binding.retryButton.visibility = View.VISIBLE
    }

    private fun hideOverlay() {
        with(binding) {
            overlay.visibility = View.GONE
            overlaySpinner.visibility = View.VISIBLE
            overlayText.text = getString(R.string.loading)
            retryButton.visibility = View.GONE
        }
    }

    // ---------- 服务器地址 ----------

    fun showServerSetup(initial: Boolean = false) {
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(60, 40, 60, 0)
        }
        val input = EditText(this).apply {
            hint = "https://你的档案库域名"
            setText(AppConfig.get(this@MainActivity).baseUrl)
        }
        container.addView(input)
        val dialog = AlertDialog.Builder(this)
            .setTitle("档案库服务器地址")
            .setView(container)
            .setCancelable(!initial)
            .setPositiveButton("保存") { _, _ ->
                val value = input.text.toString()
                try {
                    AppConfig.get(this).baseUrl = value
                    webManager.setup()
                    webManager.loadHome()
                    scheduleAutoUpdateCheck()
                } catch (e: IllegalArgumentException) {
                    Toast.makeText(this, e.message, Toast.LENGTH_LONG).show()
                    if (initial) showServerSetup(true)
                }
            }
            .setNegativeButton(if (initial) "退出" else "取消") { _, _ ->
                if (initial) finish()
            }
            .create()
        dialog.show()
    }

    // ---------- 更新流程 ----------

    private fun scheduleAutoUpdateCheck() {
        lifecycleScope.launch {
            delay(2000)
            checkAndPromptUpdate()
        }
    }

    private suspend fun checkAndPromptUpdate() {
        val currentCode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            packageManager.getPackageInfo(packageName, 0).longVersionCode.toInt()
        } else {
            @Suppress("DEPRECATION")
            packageManager.getPackageInfo(packageName, 0).versionCode
        }
        when (val result = updateManager.checkForUpdate(currentCode)) {
            is UpdateManager.Result.Available -> showUpdateDialog(result.info)
            else -> Unit
        }
    }

    private fun showUpdateDialog(info: UpdateInfo) {
        if (isFinishing) return
        val message = buildString {
            append("版本：").append(info.version)
            if (info.notes.isNotBlank()) append("\n\n").append(info.notes)
            if (info.force) append("\n\n").append(getString(R.string.update_force))
        }
        updateDialog = AlertDialog.Builder(this)
            .setTitle(R.string.update_title)
            .setMessage(message)
            .setCancelable(!info.force)
            .setPositiveButton(R.string.update_install) { _, _ -> startDownload(info) }
            .setNegativeButton(R.string.update_later) { d, _ -> d.dismiss() }
            .create()
            .also { it.show() }
    }

    private fun startDownload(info: UpdateInfo) {
        if (!installer.canInstall()) {
            Toast.makeText(this, "请先允许安装未知来源应用", Toast.LENGTH_LONG).show()
            startActivity(installer.buildInstallPermissionIntent())
            return
        }
        val progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            isIndeterminate = false
            setPadding(60, 60, 60, 20)
        }
        progressDialog = AlertDialog.Builder(this)
            .setTitle(R.string.update_downloading)
            .setView(progressBar)
            .setCancelable(false)
            .create()
            .also { it.show() }

        lifecycleScope.launch {
            try {
                val verified = updateManager.downloadVerify(info) { percent ->
                    progressBar.progress = percent
                }
                progressDialog?.dismiss()
                AppConfig.get(this@MainActivity).lastUpdateCheck = System.currentTimeMillis()
                installer.install(verified.apk)
            } catch (e: Exception) {
                progressDialog?.dismiss()
                Toast.makeText(
                    this@MainActivity,
                    "${getString(R.string.update_failed)}：${e.message}",
                    Toast.LENGTH_LONG,
                ).show()
            }
        }
    }

    // ---------- NativeBridge 回调 ----------

    override fun onWebVersionReported(version: String) {
        val config = AppConfig.get(this)
        if (config.lastWebVersion.isNotBlank() && config.lastWebVersion != version) {
            Toast.makeText(this, "网页端已升级到 $version", Toast.LENGTH_SHORT).show()
            webManager.hardReload()
        }
        config.lastWebVersion = version
    }

    override fun onRequestAppUpdate() {
        lifecycleScope.launch { checkAndPromptUpdate() }
    }

    // ---------- 权限与返回键 ----------

    private fun maybeRequestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            notificationPermission.launch(android.Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (binding.webView.canGoBack()) {
            binding.webView.goBack()
            return
        }
        val now = System.currentTimeMillis()
        if (now - backPressedAt < 2000) {
            super.onBackPressed()
        } else {
            backPressedAt = now
            Toast.makeText(this, R.string.exit_confirm, Toast.LENGTH_SHORT).show()
        }
    }

    override fun onResume() {
        super.onResume()
        webManager.onResume()
    }

    override fun onPause() {
        super.onPause()
        webManager.onPause()
    }

    override fun onDestroy() {
        updateDialog?.dismiss()
        progressDialog?.dismiss()
        webManager.destroy()
        super.onDestroy()
    }
}
