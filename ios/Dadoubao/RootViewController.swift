import UIKit
import WebKit

/// 承载 WKWebView 的根控制器，同时作为 WebViewManager 的宿主，
/// 负责加载/错误覆盖层及其过渡动画。
final class RootViewController: UIViewController {

    private var manager: WebViewManager?

    private let splashColor = UIColor(red: 0.949, green: 0.961, blue: 0.988, alpha: 1)

    private let loadingView = UIView()
    private let spinner = UIActivityIndicatorView(style: .medium)
    private let loadingLabel = UILabel()

    private let errorView = UIView()
    private let errorIcon = UIImageView()
    private let errorTitle = UILabel()
    private let errorHint = UILabel()
    private let retryButton = UIButton(type: .system)

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = splashColor
        setupLoading()
        setupError()
        // 先渲染启动底色与加载指示，再创建 WKWebView，缩短冷启动到首帧的可感知耗时
        DispatchQueue.main.async { [weak self] in
            self?.startWebView()
        }
    }

    // MARK: - WebView 装配

    private func startWebView() {
        guard manager == nil else { return }
        let webManager = WebViewManager()
        webManager.attach(controller: self)
        manager = webManager

        let webView = webManager.webView
        view.insertSubview(webView, at: 0)
        webView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            webView.topAnchor.constraint(equalTo: view.topAnchor),
            webView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])

        webManager.onLoadingStarted = { [weak self] in self?.showLoading(animated: true) }
        webManager.onLoadingFinished = { [weak self] in self?.hideLoading(animated: true) }
        webManager.onError = { [weak self] _ in self?.showError() }

        webManager.loadHome()
        // 首屏之后自动检查新版 iOS 客户端，有更新时只弹窗提示前往全能签更新
        UpdateChecker.schedule(presenter: self)
    }

    // MARK: - 布局

    private func setupLoading() {
        loadingView.backgroundColor = splashColor
        view.addSubview(loadingView)
        loadingView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate(pinEdges(loadingView))

        spinner.hidesWhenStopped = false
        spinner.startAnimating()

        let stack = UIStackView(arrangedSubviews: [spinner, loadingLabel])
        stack.axis = .vertical
        stack.alignment = .center
        stack.spacing = 12
        loadingView.addSubview(stack)
        stack.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: loadingView.centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: loadingView.centerYAnchor)
        ])
        loadingLabel.text = "正在连接档案库…"
        loadingLabel.font = UIFont.preferredFont(forTextStyle: .footnote)
        loadingLabel.textColor = .secondaryLabel
    }

    private func setupError() {
        errorView.backgroundColor = splashColor
        errorView.isHidden = true
        view.addSubview(errorView)
        errorView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate(pinEdges(errorView))

        errorIcon.image = UIImage(systemName: "wifi.exclamationmark")
        errorIcon.tintColor = .secondaryLabel
        errorIcon.contentMode = .scaleAspectFit
        errorTitle.text = "无法连接到档案库"
        errorTitle.font = UIFont.preferredFont(forTextStyle: .headline)
        errorHint.text = "请检查网络后重试"
        errorHint.font = UIFont.preferredFont(forTextStyle: .footnote)
        errorHint.textColor = .secondaryLabel

        var buttonConfig = UIButton.Configuration.filled()
        buttonConfig.title = "重新加载"
        buttonConfig.baseBackgroundColor = .systemBlue
        buttonConfig.baseForegroundColor = .white
        buttonConfig.cornerStyle = .medium
        buttonConfig.contentInsets = NSDirectionalEdgeInsets(top: 10, leading: 24, bottom: 10, trailing: 24)
        retryButton.configuration = buttonConfig
        retryButton.addTarget(self, action: #selector(retry), for: .touchUpInside)

        let stack = UIStackView(arrangedSubviews: [errorIcon, errorTitle, errorHint, retryButton])
        stack.axis = .vertical
        stack.alignment = .center
        stack.spacing = 14
        errorView.addSubview(stack)
        stack.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: errorView.centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: errorView.centerYAnchor),
            errorIcon.heightAnchor.constraint(equalToConstant: 48),
            errorIcon.widthAnchor.constraint(equalToConstant: 48)
        ])
    }

    // MARK: - 加载与错误状态的过渡动画

    private func showLoading(animated: Bool) {
        errorView.isHidden = true
        guard loadingView.isHidden else { return }
        loadingView.isHidden = false
        loadingView.alpha = animated ? 0 : 1
        guard animated else { return }
        UIView.animate(
            withDuration: 0.18,
            delay: 0,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            self.loadingView.alpha = 1
        }
    }

    private func hideLoading(animated: Bool) {
        guard !loadingView.isHidden else { return }
        guard animated else {
            loadingView.isHidden = true
            loadingView.alpha = 1
            return
        }
        UIView.animate(
            withDuration: 0.22,
            delay: 0,
            options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState]
        ) {
            self.loadingView.alpha = 0
        } completion: { finished in
            guard finished else { return }
            self.loadingView.isHidden = true
            self.loadingView.alpha = 1
        }
    }

    private func showError() {
        loadingView.isHidden = true
        loadingView.alpha = 1
        errorView.isHidden = false
        errorView.alpha = 0
        UIView.animate(
            withDuration: 0.2,
            delay: 0,
            options: [.curveEaseOut, .allowUserInteraction]
        ) {
            self.errorView.alpha = 1
        }
    }

    @objc private func retry() {
        errorView.isHidden = true
        showLoading(animated: false)
        manager?.loadHome()
    }

    private func pinEdges(_ subview: UIView) -> [NSLayoutConstraint] {
        [
            subview.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            subview.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            subview.topAnchor.constraint(equalTo: view.topAnchor),
            subview.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ]
    }
}
