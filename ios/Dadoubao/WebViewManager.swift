import Foundation
import WebKit
import UIKit
import UniformTypeIdentifiers

/// 管理 WKWebView 的创建、配置、导航与原生交互，对应安卓 WebViewManager。
final class WebViewManager: NSObject {

    let webView: WKWebView
    private weak var hostController: UIViewController?

    /// 加载状态回调，供界面显示进度/错误
    var onLoadingChanged: ((Bool) -> Void)?
    var onError: ((Error) -> Void)?

    /// 延迟绑定宿主控制器（用于先创建 manager、再建立相互引用的场景）
    func attach(controller: UIViewController) {
        if hostController == nil { hostController = controller }
    }

    init(controller: UIViewController?) {
        self.hostController = controller

        let config = WKWebViewConfiguration()
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        config.dataDetectorTypes = []

        let prefs = WKPreferences()
        prefs.javaScriptCanOpenWindowsAutomatically = true
        config.preferences = prefs

        webView = WKWebView(frame: .zero, configuration: config)
        webView.allowsBackForwardNavigationGestures = true
        webView.scrollView.bounces = true
        if #available(iOS 16.4, *) {
            webView.isInspectable = true
        }

        super.init()

        webView.navigationDelegate = self
        webView.uiDelegate = self
    }

    /// 加载档案库首页
    func loadHome() {
        webView.load(URLRequest(url: AppConfig.shared.homeURL, cachePolicy: .reloadIgnoringLocalCacheData))
    }

    func reload() { webView.reload() }

    var canGoBack: Bool { webView.canGoBack }
    func goBack() { if webView.canGoBack { webView.goBack() } }
}

// MARK: - WKNavigationDelegate

extension WebViewManager: WKNavigationDelegate {

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        onLoadingChanged?(true)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        onLoadingChanged?(false)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        onLoadingChanged?(false)
        onError?(error)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        onLoadingChanged?(false)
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

// MARK: - WKUIDelegate（JS 弹窗与文件选择）

extension WebViewManager: WKUIDelegate {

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

    /// 文件选择：对应安卓 FileChooser
    func webView(
        _ webView: WKWebView,
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping ([URL]?) -> Void
    ) {
        let picker = UIDocumentPickerViewController(
            forOpeningContentTypes: [UTType.item], asCopy: true
        )
        picker.allowsMultipleSelection = parameters.allowsMultipleSelection
        picker.delegate = OpenPanelCoordinator.shared
        OpenPanelCoordinator.shared.handler = completionHandler
        hostController?.present(picker, animated: true)
    }
}

/// 文档选择器结果中转
final class OpenPanelCoordinator: NSObject, UIDocumentPickerDelegate {
    static let shared = OpenPanelCoordinator()
    var handler: (([URL]?) -> Void)?

    func documentPicker(_ controller: UIDocumentPickerViewController,
                        didPickDocumentsAt urls: [URL]) {
        handler?(urls)
        handler = nil
    }

    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        handler?(nil)
        handler = nil
    }
}
