package com.mrlee.dadoubao.web

import android.net.Uri
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView

/**
 * 处理网页 <input type=file>：接收 WebView 的回调，交给 Activity 用系统文档选择器挑文件后回传。
 */
class FileChooser : WebChromeClient() {

    var callback: ValueCallback<Array<Uri>>? = null
        private set

    var progressListener: ((Int) -> Unit)? = null

    /** 由 Activity 注入：拉起系统文件选择器，参数为网页 accept 类型与是否允许多选 */
    var onShowFileChooser: ((Array<String>?, Boolean) -> Unit)? = null

    /** 是否有待处理的文件选择，决定 Activity 是否处理 launcher 结果 */
    fun hasPending(): Boolean = callback != null

    /** 把选择结果回传给 WebView；取消时传 null，网页输入框才会恢复可点 */
    fun deliver(uris: Array<Uri>?) {
        callback?.onReceiveValue(uris)
        callback = null
    }

    fun cancel() {
        callback?.onReceiveValue(null)
        callback = null
    }

    override fun onShowFileChooser(
        webView: WebView?,
        filePathCallback: ValueCallback<Array<Uri>>?,
        fileChooserParams: FileChooserParams?,
    ): Boolean {
        // 新选择开始前先取消上一次未完成的回调，避免网页输入框卡死
        callback?.onReceiveValue(null)
        if (filePathCallback == null || fileChooserParams == null) {
            callback = null
            return false
        }
        callback = filePathCallback
        val handler = onShowFileChooser
        if (handler == null) {
            callback = null
            filePathCallback.onReceiveValue(null)
            return false
        }
        handler(
            fileChooserParams.acceptTypes,
            fileChooserParams.mode == FileChooserParams.MODE_OPEN_MULTIPLE,
        )
        return true
    }

    override fun onProgressChanged(view: WebView?, newProgress: Int) {
        progressListener?.invoke(newProgress)
    }
}
