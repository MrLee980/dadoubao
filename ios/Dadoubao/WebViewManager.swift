import Foundation
import WebKit
import UIKit

/// 管理 WKWebView 的创建、配置、导航与原生交互，对应安卓 WebViewManager。
final class WebViewManager: NSObject {

    let webView: WKWebView
    private weak var hostController: UIViewController?

    /// 加载状态回调，供界面显示加载/错误覆盖层
    var onLoadingStarted: (() -> Void)?
    var onLoadingFinished: (() -> Void)?
    var onError: ((Error) -> Void)?

    /// 延迟绑定宿主控制器（用于先创建 manager、再建立相互引用的场景）
    func attach(controller: UIViewController) {
        if hostController == nil { hostController = controller }
    }

    override init() {
        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.preferences.javaScriptCanOpenWindowsAutomatically = true

        webView = WKWebView(frame: .zero, configuration: config)
        webView.allowsBackForwardNavigationGestures = true
        webView.isOpaque = false
        webView.backgroundColor = .clear
        #if DEBUG
        if #available(iOS 16.4, *) {
            webView.isInspectable = true
        }
        #endif

        super.init()

        webView.navigationDelegate = self
        webView.uiDelegate = self
    }

    /// 加载档案库首页。
    /// 使用默认的协议缓存策略：index.html 由服务端 no-store 控制每次校验，带哈希的静态资源命中本地缓存，
    /// 比强制忽略缓存更快、离线也能复用已有资源。
    func loadHome() {
        webView.load(URLRequest(url: AppConfig.shared.baseURL))
    }

    func reload() {
        if webView.url == nil { loadHome() } else { webView.reload() }
    }

    var canGoBack: Bool { webView.canGoBack }
    func goBack() { if webView.canGoBack { webView.goBack() } }
}

// MARK: - WKNavigationDelegate

extension WebViewManager: WKNavigationDelegate {

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        onLoadingStarted?()
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        onLoadingFinished?()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        onLoadingFinished?()
        onError?(error)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        onLoadingFinished?()
        onError?(error)
    }

    /// 拦截下载：响应为附件或无法内联显示时，转为 WKDownload
    func webView(
        _ webView: WKWebView,
        navigationAction: WKNavigationAction,
        didBecome download: WKDownload
    ) {
        download.delegate = DownloadManager.shared
    }

    func webView(
        _ webView: WKWebView,
        navigationResponse: WKNavigationResponse,
        didBecome download: WKDownload
    ) {
        download.delegate = DownloadManager.shared
    }

    /// 仅允许 http/https 跳转，外部 scheme 交给系统处理
    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        guard let url = navigationAction.request.url else {
            decisionHandler(.cancel)
            return
        }
        if url.scheme == "http" || url.scheme == "https" {
            decisionHandler(.allow)
        } else if UIApplication.shared.canOpenURL(url) {
            UIApplication.shared.open(url)
            decisionHandler(.cancel)
        } else {
            decisionHandler(.cancel)
        }
    }
}

// MARK: - WKUIDelegate（JS 弹窗与新窗口）

extension WebViewManager: WKUIDelegate {

    /// target="_blank" / window.open 等新窗口请求：在当前 WebView 内打开，避免点击无反应
    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url,
           let scheme = url.scheme, scheme == "http" || scheme == "https" {
            webView.load(navigationAction.request)
        }
        return nil
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping () -> Void
    ) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "确定", style: .default) { _ in completionHandler() })
        hostController?.present(alert, animated: true)
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping (Bool) -> Void
    ) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "确定", style: .default) { _ in completionHandler(true) })
        alert.addAction(UIAlertAction(title: "取消", style: .cancel) { _ in completionHandler(false) })
        hostController?.present(alert, animated: true)
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptTextInputPanelWithPrompt prompt: String,
        defaultText: String?,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping (String?) -> Void
    ) {
        let alert = UIAlertController(title: nil, message: prompt, preferredStyle: .alert)
        alert.addTextField { $0.text = defaultText }
        alert.addAction(UIAlertAction(title: "确定", style: .default) {
            _ in completionHandler(alert.textFields?.first?.text)
        })
        alert.addAction(UIAlertAction(title: "取消", style: .cancel) { _ in completionHandler(nil) })
        hostController?.present(alert, animated: true)
    }
}
