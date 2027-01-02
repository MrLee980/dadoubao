package com.mrlee.dadoubao.update

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** 安装完成（应用被新版本替换）后清理缓存里的安装包 */
class UpdateCleanupReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            ApkInstaller.cleanup(context)
        }
    }
}
