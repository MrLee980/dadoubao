package com.mrlee.dadoubao

import com.mrlee.dadoubao.update.UpdateManager
import org.junit.Assert.assertEquals
import org.junit.Test

/** 代理下载地址拼接（代理前缀只作用于 GitHub 下载地址，多条代理线路互为备用） */
class UpdateUrlTest {

    @Test
    fun proxyPrefixAppliedToGitHubReleaseLinks() {
        val url = "https://github.com/MrLee980/dadoubao/releases/download/v0.5.9/dadoubao-0.5.9.apk"
        assertEquals("https://gh-proxy.com/$url", UpdateManager.proxiedUrl(url))
        val all = UpdateManager.proxyUrls(url)
        assertEquals(UpdateManager.PROXY_PREFIXES.size, all.size)
        assertEquals("https://gh-proxy.com/$url", all[0])
        assertEquals("https://gh-proxy.org/$url", all[1])
    }

    @Test
    fun otherUrlsKeptUnchanged() {
        val server = "https://dadoubao.442580.xyz/api/mobile/package/0.5.9.dapk"
        assertEquals(server, UpdateManager.proxiedUrl(server))
        assertEquals("/api/mobile/package/0.5.9.dapk", UpdateManager.proxiedUrl("/api/mobile/package/0.5.9.dapk"))
        assertEquals(emptyList<String>(), UpdateManager.proxyUrls(server))
    }
}
