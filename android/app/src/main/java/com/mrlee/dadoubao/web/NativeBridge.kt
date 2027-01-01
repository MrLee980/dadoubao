package com.mrlee.dadoubao.web

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.webkit.JavascriptInterface
import java.lang.ref.WeakReference

/** 网页可调用的原生能力，方法均在后台线程执行，回调切主线程 */
class NativeBridge(
    context: Context,
    listener: Listener,
) {
    private val appContext = context.applicationContext
    private val listenerRef = WeakReference(listener)
    private val mainHandler = Handler(Looper.getMainLooper())

    interface Listener {
        fun onWebVersionReported(version: String)
        fun onRequestAppUpdate()
    }

    @JavascriptInterface
    fun platform(): String = "android"

    @JavascriptInterface
    fun appVersionName(): String =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            appContext.packageManager.getPackageInfo(
                appContext.packageName, 0,
            ).versionName
        } else {
            @Suppress("DEPRECATION")
            appContext.packageManager.getPackageInfo(appContext.packageName, 0).versionName
        }

    @JavascriptInterface
    fun appVersionCode(): Int =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            appContext.packageManager.getPackageInfo(
                appContext.packageName, 0,
            ).longVersionCode.toInt()
        } else {
            @Suppress("DEPRECATION")
            appContext.packageManager.getPackageInfo(appContext.packageName, 0).versionCode
        }

    @JavascriptInterface
    fun onWebVersion(version: String) {
        if (version.isBlank()) return
        mainHandler.post { listenerRef.get()?.onWebVersionReported(version) }
    }

    @JavascriptInterface
    fun requestAppUpdate() {
        mainHandler.post { listenerRef.get()?.onRequestAppUpdate() }
    }

    @JavascriptInterface
    fun shareText(title: String, text: String) {
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, title)
            putExtra(Intent.EXTRA_TEXT, text)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        appContext.startActivity(Intent.createChooser(send, title).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        })
    }
}
