package com.mrlee.dadoubao.web

import android.net.Uri
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView

/**
 * 处理网页 <input type=file>：保存 WebView 的回调，由 Activity 用 SAF launcher 选择文件后回传。
 */
class FileChooser : WebChromeClient() {

    var callback: ValueCallback<Array<Uri>>? = null
        private set

    var progressListener: ((Int) -> Unit)? = null

    /** 是否有待处理的文件选择，决定 Activity 是否拦截 launcher 结果 */
    fun hasPending(): Boolean = callback != null

    fun open(filePathCallback: ValueCallback<Array<Uri>>) {
        // 新选择开始前先取消旧回调
        callback?.onReceiveValue(null)
        callback = filePathCallback
    }

    /** 把选择结果回传给 WebView；取消时传空数组 */
    fun deliver(uris: Array<Uri>?) {
        callback?.onReceiveValue(uris ?: arrayOf())
        callback = null
    }

    fun cancel() {
        callback?.onReceiveValue(null)
        callback = null
    }

    override fun onProgressChanged(view: WebView?, newProgress: Int) {
        progressListener?.invoke(newProgress)
    }
}
