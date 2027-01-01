package com.mrlee.dadoubao.web

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient

/**
 * 控制导航：同源在 WebView 内，外部协议/域名交给系统；主框架网络错误上报。
 */
class AppWebClient(
    private val context: Context,
    private val baseHost: String,
    private val onMainFrameError: (Int) -> Unit,
) : WebViewClient() {

    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        val url = request.url
        val scheme = url.scheme ?: return false

        // 同源（含维护页路径）留在 WebView
        if ((scheme == "https" || scheme == "http") && url.host == baseHost) {
            return false
        }
        return when (scheme) {
            "http", "https", "mailto", "tel", "geo" -> {
                try {
                    context.startActivity(
                        Intent(Intent.ACTION_VIEW, url).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                    )
                } catch (e: ActivityNotFoundException) {
                    // 无应用可处理时忽略
                }
                true
            }
            "intent" -> {
                try {
                    context.startActivity(
                        Intent.parseUri(url.toString(), Intent.URI_INTENT_SCHEME)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                    )
                } catch (e: Exception) {
                    // 回退到备选地址或忽略
                }
                true
            }
            else -> true
        }
    }

    override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
        if (request.isForMainFrame) {
            onMainFrameError(error.errorCode)
        }
    }
}
