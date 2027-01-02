package com.mrlee.dadoubao

import com.mrlee.dadoubao.update.GitHubReleases
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** GitHub Releases 解析与版本比较（自动检查更新用） */
class GitHubReleasesTest {

    @Test
    fun picksNewestStableReleaseWithApk() {
        val digest = "a".repeat(64)
        val body = """
            [
              {"tag_name":"v0.6.0","draft":true,"assets":[
                {"name":"dadoubao-0.6.0.apk","browser_download_url":"https://github.com/x/0.6.0.apk","size":10}]},
              {"tag_name":"v0.5.8","prerelease":true,"assets":[
                {"name":"dadoubao-0.5.8.apk","browser_download_url":"https://github.com/x/0.5.8.apk","size":10}]},
              {"tag_name":"v0.5.7","body":"  更新说明  ","assets":[
                {"name":"dadoubao-0.5.7.ipa","browser_download_url":"https://github.com/x/0.5.7.ipa","size":9},
                {"name":"dadoubao-0.5.7.apk","browser_download_url":"https://github.com/x/dadoubao-0.5.7.apk",
                 "size":123,"digest":"sha256:$digest"}]},
              {"tag_name":"v0.5.6","body":"旧版","assets":[
                {"name":"dadoubao-0.5.6.apk","browser_download_url":"https://github.com/x/dadoubao-0.5.6.apk","size":100}]}
            ]
        """.trimIndent()
        val info = GitHubReleases.latest(body)!!
        assertEquals("0.5.7", info.version)
        assertEquals("更新说明", info.notes)
        assertEquals("https://github.com/x/dadoubao-0.5.7.apk", info.packageUrl)
        assertEquals(123L, info.size)
        assertEquals(digest, info.sha256)
        assertEquals("dadoubao-android", info.product)
    }

    @Test
    fun comparesVersions() {
        assertTrue(GitHubReleases.compareVersions("0.5.7", "0.5.6") > 0)
        assertTrue(GitHubReleases.compareVersions("0.5.6", "0.5.7") < 0)
        assertEquals(0, GitHubReleases.compareVersions("0.5.6", "0.5.6"))
        assertTrue(GitHubReleases.compareVersions("0.10.0", "0.9.9") > 0)
        assertEquals(0, GitHubReleases.compareVersions("v0.5.6", "0.5.6"))
    }

    @Test
    fun ignoresReleasesWithoutApkOrHttps() {
        assertNull(
            GitHubReleases.latest(
                """[{"tag_name":"v0.5.7","assets":[{"name":"dadoubao-0.5.7.ipa","browser_download_url":"https://github.com/x.ipa"}]}]"""
            )
        )
        assertNull(
            GitHubReleases.latest(
                """[{"tag_name":"v0.5.7","assets":[{"name":"dadoubao-0.5.7.apk","browser_download_url":"http://example.com/x.apk"}]}]"""
            )
        )
        assertNull(GitHubReleases.latest("[]"))
    }
}
