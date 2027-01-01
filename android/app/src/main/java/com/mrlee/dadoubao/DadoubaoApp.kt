package com.mrlee.dadoubao

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Build
import com.mrlee.dadoubao.config.AppConfig

class DadoubaoApp : Application() {

    override fun onCreate() {
        super.onCreate()
        instance = this
        // 提前初始化加密配置
        AppConfig.get(this)
        createNotificationChannel()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                getString(R.string.notification_channel),
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = getString(R.string.notification_channel)
            }
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    companion object {
        const val CHANNEL_ID = "dadoubao_update"

        lateinit var instance: DadoubaoApp
            private set
    }
}
