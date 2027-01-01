# OkHttp 平台相关警告保留
-dontwarn okhttp3.internal.platform.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**
# 保留 WebView JS 桥接注解方法
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
