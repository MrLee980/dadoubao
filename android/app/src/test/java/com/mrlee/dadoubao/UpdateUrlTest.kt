package com.mrlee.dadoubao

import com.mrlee.dadoubao.update.UpdateManager
import org.junit.Assert.assertEquals
import org.junit.Test

/** 代理下载地址拼接（ghproxy 前缀只作用于 GitHub 下载地址） */
class UpdateUrlTest {

    @Test
    fun proxyPrefixAppliedToGitHubReleaseLinks() {
        val url = "https://github.com/MrLee980/dadoubao/releases/download/v0.5.8/dadoubao-0.5.8.apk"
        assertEquals("https://ghproxy.com/$url", UpdateManager.proxiedUrl(url))
    }

    @Test
    fun otherUrlsKeptUnchanged() {
        val server = "https://dadoubao.442580.xyz/api/mobile/package/0.5.8.dapk"
        assertEquals(server, UpdateManager.proxiedUrl(server))
        assertEquals("/api/mobile/package/0.5.8.dapk", UpdateManager.proxiedUrl("/api/mobile/package/0.5.8.dapk"))
    }
}
