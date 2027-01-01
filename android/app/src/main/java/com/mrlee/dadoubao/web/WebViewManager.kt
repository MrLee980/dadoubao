package com.mrlee.dadoubao.web

import android.content.Context
import android.net.Uri
import android.webkit.CookieManager
import android.webkit.WebSettings
import android.webkit.WebView
import com.mrlee.dadoubao.config.AppConfig

/**
 * WebView 的总装与生命周期管理。
 * 缓存策略：LOAD_DEFAULT 配合服务端 no-store，保证 index.html 每次校验、网页升级即时生效；
 * 带内容哈希的静态资源继续走缓存。
 */
class WebViewManager(
    private val context: Context,
    private val webView: WebView,
    private val bridgeListener: NativeBridge.Listener,
    private val onProgress: (Int) -> Unit,
    private val onMainFrameError: (Int) -> Unit,
) {
    private val config = AppConfig.get(context)
    val fileChooser = FileChooser()
    private val nativeBridge = NativeBridge(context, bridgeListener)

    fun setup() {
        fileChooser.progressListener = onProgress

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            loadWithOverviewMode = true
            useWideViewPort = true
            allowFileAccess = false
            allowContentAccess = true
            mediaPlaybackRequiresUserGesture = false
            cacheMode = WebSettings.LOAD_DEFAULT
            // 不允许混合内容，保持全链路 HTTPS
            @Suppress("DEPRECATION")
            setSupportZoom(true)
            builtInZoomControls = true
            displayZoomControls = false
        }

        // 自定义 UA，便于网页识别 App 环境
        val versionName = nativeBridge.appVersionName()
        val defaultUa = webView.settings.userAgentString
        webView.settings.userAgentString = "$defaultUa DadoubaoApp/$versionName"

        val host = Uri.parse(config.baseUrl).host ?: ""
        webView.webViewClient = AppWebClient(context, host, onMainFrameError)
        webView.webChromeClient = fileChooser
        webView.addJavascriptInterface(nativeBridge, "DadoubaoNative")
        webView.setDownloadListener { url, userAgent, disposition, mimeType, _ ->
            DownloadBridge(context).handle(url, userAgent, disposition, mimeType)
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
        webView.resumeTimers()
    }

    fun onPause() {
        webView.onPause()
        webView.pauseTimers()
    }

    fun destroy() {
        fileChooser.cancel()
        webView.stopLoading()
        webView.removeAllViews()
        webView.destroy()
    }
}
