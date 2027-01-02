package com.mrlee.dadoubao.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import java.io.File

/** 把已验证的 APK 写入缓存并调起系统安装器 */
class ApkInstaller(private val context: Context) {

    /** 是否具备安装未知来源应用的权限 */
    fun canInstall(): Boolean =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.packageManager.canRequestPackageInstalls()
        } else {
            true
        }

    /** 跳转到“允许安装未知应用”的系统设置页 */
    fun buildInstallPermissionIntent(): Intent =
        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES)
            .setData(Uri.parse("package:${context.packageName}"))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

    fun install(apk: ByteArray) {
        val dir = File(context.cacheDir, "updates").apply { mkdirs() }
        // 清理旧文件
        dir.listFiles()?.forEach { it.delete() }
        val file = File(dir, "dadoubao-update.apk")
        file.outputStream().use { it.write(apk) }
        file.setReadable(true, false)

        val uri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            file,
        )
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(intent)
    }

    companion object {
        /** 清理缓存中已下载的安装包：安装完成（应用被替换）或下次启动时调用 */
        fun cleanup(context: Context) {
            try {
                File(context.applicationContext.cacheDir, "updates")
                    .listFiles()?.forEach { it.delete() }
            } catch (_: Exception) {
                // 清理失败不影响使用
            }
        }
    }
}
