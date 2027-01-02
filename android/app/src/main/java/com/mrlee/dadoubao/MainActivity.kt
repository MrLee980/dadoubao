package com.mrlee.dadoubao

import android.app.AlertDialog
import android.os.Bundle
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.mrlee.dadoubao.config.AppConfig
import com.mrlee.dadoubao.databinding.ActivityMainBinding
import com.mrlee.dadoubao.update.ApkInstaller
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
    private var pageError = false
    private var updateDialog: AlertDialog? = null
    private var progressDialog: AlertDialog? = null

    /** 单文件选择（对应网页 <input type=file>） */
    private val filePickerSingle =
        registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            deliverFiles(uri?.let { listOf(it) } ?: emptyList())
        }

    /** 多文件选择（对应网页 <input type=file multiple>） */
    private val filePickerMultiple =
        registerForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
            deliverFiles(uris)
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 请求屏幕支持的最高刷新率（90/120Hz），滑动更跟手
        applyHighestRefreshRate()

        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        updateManager = UpdateManager(this)
        installer = ApkInstaller(this)
        // 清理上次更新下载的安装包（安装完成后残留的文件也在这里清掉）
        ApkInstaller.cleanup(this)

        webManager = WebViewManager(
            context = this,
            webView = binding.webView,
            bridgeListener = this,
            onProgress = { showLoadingProgress(it) },
            onPageStarted = { beginLoading() },
            onPageFinished = { finishLoading() },
            onMainFrameError = { showError() },
        )
        webManager.setup()
        webManager.fileChooser.onShowFileChooser = { acceptTypes, multi ->
            launchFilePicker(acceptTypes, multi)
        }

        binding.retryButton.setOnClickListener {
            beginLoading()
            webManager.loadHome()
        }

        // 返回键：优先网页后退，其次双击退出
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (binding.webView.canGoBack()) {
                    binding.webView.goBack()
                    return
                }
                val now = System.currentTimeMillis()
                if (now - backPressedAt < 2000) {
                    finish()
                } else {
                    backPressedAt = now
                    Toast.makeText(this@MainActivity, R.string.exit_confirm, Toast.LENGTH_SHORT).show()
                }
            }
        })

        // 域名已内置，直接加载档案库首页
        webManager.loadHome()

        // 更新检查延后到首屏之后，避免与首屏渲染抢资源
        scheduleAutoUpdateCheck()
    }

    // ---------- 高刷新率 ----------

    /**
     * 把窗口的首选刷新率设为屏幕支持的最高值（如 120Hz）。
     * 部分厂商系统默认把普通应用限制在 60Hz，这里显式声明后可获得满帧滚动。
     */
    @Suppress("DEPRECATION")
    private fun applyHighestRefreshRate() {
        try {
            val display = windowManager.defaultDisplay
            val maxRate = display.supportedModes.maxOfOrNull { it.refreshRate } ?: return
            if (maxRate <= 0f) return
            val attrs = window.attributes
            attrs.preferredRefreshRate = maxRate
            window.attributes = attrs
        } catch (_: Throwable) {
            // 个别机型不支持刷新率声明，忽略即可
        }
    }

    // ---------- 文件选择 ----------

    private fun launchFilePicker(acceptTypes: Array<String>?, multi: Boolean) {
        if (!webManager.fileChooser.hasPending()) return
        val types = acceptTypes.orEmpty()
            .map { it.substringBefore(';').trim().lowercase() }
            .filter { it.contains('/') }
            .toTypedArray()
        val launchTypes = if (types.isEmpty()) arrayOf("*/*") else types
        try {
            if (multi) filePickerMultiple.launch(launchTypes) else filePickerSingle.launch(launchTypes)
        } catch (e: Exception) {
            webManager.fileChooser.cancel()
            Toast.makeText(this, R.string.file_picker_failed, Toast.LENGTH_SHORT).show()
        }
    }

    private fun deliverFiles(uris: List<android.net.Uri>) {
        if (!webManager.fileChooser.hasPending()) return
        // 用户取消时回传 null，网页输入框才会恢复可点
        webManager.fileChooser.deliver(uris.takeIf { it.isNotEmpty() }?.toTypedArray())
    }

    // ---------- 界面状态与过渡动画 ----------

    private fun beginLoading() {
        pageError = false
        with(binding) {
            overlay.animate().cancel()
            overlay.alpha = 1f
            overlay.visibility = View.VISIBLE
            overlaySpinner.visibility = View.VISIBLE
            overlayText.setText(R.string.loading)
            retryButton.visibility = View.GONE
        }
    }

    private fun finishLoading() {
        binding.progressBar.visibility = View.GONE
        if (pageError) return
        val overlay = binding.overlay
        if (overlay.visibility != View.VISIBLE) return
        overlay.animate().cancel()
        overlay.animate()
            .alpha(0f)
            .setDuration(220L)
            .setInterpolator(DecelerateInterpolator())
            .withEndAction {
                overlay.visibility = View.GONE
                overlay.alpha = 1f
            }
            .start()
    }

    private fun showLoadingProgress(progress: Int) {
        if (progress in 1..99) {
            if (binding.progressBar.visibility != View.VISIBLE) {
                binding.progressBar.visibility = View.VISIBLE
                binding.progressBar.progress = 0
            }
            binding.progressBar.progress = progress
        } else {
            binding.progressBar.visibility = View.GONE
        }
    }

    private fun showError() {
        pageError = true
        with(binding) {
            progressBar.visibility = View.GONE
            overlay.animate().cancel()
            overlay.alpha = 1f
            overlay.visibility = View.VISIBLE
            overlaySpinner.visibility = View.GONE
            overlayText.setText(R.string.loading_failed)
            retryButton.visibility = View.VISIBLE
            retryButton.alpha = 0f
            retryButton.animate().alpha(1f).setDuration(180L).start()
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

    @Suppress("DEPRECATION")
    private val currentVersionCode: Int
        get() = packageManager.getPackageInfo(packageName, 0).versionCode

    @Suppress("DEPRECATION")
    private val currentVersionName: String
        get() = packageManager.getPackageInfo(packageName, 0).versionName ?: "0.0.0"

    private fun scheduleAutoUpdateCheck() {
        lifecycleScope.launch {
            delay(2000)
            checkAndPromptUpdate()
        }
    }

    private suspend fun checkAndPromptUpdate() {
        val result = updateManager.checkForUpdate(currentVersionCode, currentVersionName)
        if (result is UpdateManager.Result.Available) {
            showUpdateDialog(result.info)
        }
    }

    private fun showUpdateDialog(info: UpdateInfo) {
        if (isFinishing) return
        val message = buildString {
            append("版本：").append(info.version)
            if (info.notes.isNotBlank()) append("\n\n").append(info.notes)
            if (info.packageUrl.startsWith("https://github.com/")) {
                val host = UpdateManager.PROXY_PREFIX.removePrefix("https://").trimEnd('/')
                append("\n\n国内网络直连较慢时，可选择「代理下载」（").append(host).append(" 加速）")
            }
            if (info.force) append("\n\n").append(getString(R.string.update_force))
        }
        updateDialog = AlertDialog.Builder(this)
            .setTitle(R.string.update_title)
            .setMessage(message)
            .setCancelable(!info.force)
            .setPositiveButton(R.string.update_install) { _, _ -> startDownload(info, false) }
            .setNeutralButton(R.string.update_proxy) { _, _ -> startDownload(info, true) }
            .setNegativeButton(R.string.update_later) { d, _ -> d.dismiss() }
            .create()
            .also { it.show() }
    }

    private fun startDownload(info: UpdateInfo, useProxy: Boolean) {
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
                val verified = updateManager.downloadVerify(
                    info,
                    useProxy,
                    onProgress = { percent -> progressBar.progress = percent },
                    onNotice = { text ->
                        Toast.makeText(this@MainActivity, text, Toast.LENGTH_SHORT).show()
                    },
                )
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

    // ---------- 生命周期 ----------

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
