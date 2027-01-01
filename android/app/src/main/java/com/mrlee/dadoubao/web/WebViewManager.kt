package com.mrlee.dadoubao.web

import android.content.Context
import android.net.Uri
import android.view.View
import android.webkit.CookieManager
import android.webkit.WebSettings
import android.webkit.WebView
import androidx.core.content.ContextCompat
import com.mrlee.dadoubao.BuildConfig
import com.mrlee.dadoubao.R
import com.mrlee.dadoubao.config.AppConfig

/**
 * WebView 的总装与生命周期管理。
 *
 * 缓存策略：LOAD_DEFAULT 配合服务端 no-store，保证 index.html 每次校验、网页升级即时生效；
 * 带内容哈希的静态资源继续走缓存。
 *
 * 性能取舍：
 * - 统一硬件层渲染，滚动与动画交给 GPU 合成，高刷屏下更跟手；
 * - 去掉系统 overscroll 拉伸/发光反馈，减少边缘越界时的重绘开销；
 * - 关闭不再使用的 databaseEnabled，减少 WebView 启动时的存储初始化。
 */
class WebViewManager(
    context: Context,
    private val webView: WebView,
    bridgeListener: NativeBridge.Listener,
    private val onProgress: (Int) -> Unit,
    private val onPageStarted: () -> Unit,
    private val onPageFinished: () -> Unit,
    private val onMainFrameError: (Int) -> Unit,
) {
    private val appContext = context.applicationContext
    private val config = AppConfig.get(appContext)
    val fileChooser = FileChooser()
    private val nativeBridge = NativeBridge(appContext, bridgeListener)
    private val downloadBridge = DownloadBridge(appContext)
    private var configured = false

    /** 只装配一次；切换服务器地址时只需重新 loadHome() */
    fun setup() {
        if (configured) return
        configured = true

        fileChooser.progressListener = onProgress

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            loadWithOverviewMode = true
            useWideViewPort = true
            allowFileAccess = false
            allowContentAccess = true
            mediaPlaybackRequiresUserGesture = false
            cacheMode = WebSettings.LOAD_DEFAULT
            setSupportZoom(true)
            builtInZoomControls = true
            displayZoomControls = false
        }

        // 自定义 UA，便于网页识别 App 环境
        val versionName = nativeBridge.appVersionName()
        val defaultUa = webView.settings.userAgentString
        webView.settings.userAgentString = "$defaultUa DadoubaoApp/$versionName"

        // 与启动底色一致，避免页面首帧前闪白
        webView.setBackgroundColor(ContextCompat.getColor(appContext, R.color.splash_bg))
        webView.overScrollMode = View.OVER_SCROLL_NEVER
        webView.isScrollbarFadingEnabled = true
        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null)

        if (BuildConfig.DEBUG) {
            WebView.setWebContentsDebuggingEnabled(true)
        }

        webView.webViewClient = AppWebClient(
            context = appContext,
            hostProvider = { Uri.parse(config.baseUrl).host ?: "" },
            onPageStarted = onPageStarted,
            onPageFinished = onPageFinished,
            onMainFrameError = onMainFrameError,
        )
        webView.webChromeClient = fileChooser
        webView.addJavascriptInterface(nativeBridge, BRIDGE_NAME)
        webView.setDownloadListener { url, userAgent, disposition, mimeType, _ ->
            downloadBridge.handle(url, userAgent, disposition, mimeType)
        }

        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookies(webView, false)
        }
    }

    fun loadHome() {
        webView.loadUrl(config.baseUrl + "/")
    }

    /** 强制重载：网页升级后需要立即生效时使用 */
    fun hardReload() {
        webView.reload()
    }

    fun onResume() {
        webView.onResume()
    }

    fun onPause() {
        webView.onPause()
    }

    fun destroy() {
        fileChooser.cancel()
        webView.stopLoading()
        webView.removeJavascriptInterface(BRIDGE_NAME)
        webView.removeAllViews()
        webView.destroy()
    }

    companion object {
        private const val BRIDGE_NAME = "DadoubaoNative"
    }
}
