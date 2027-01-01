import UIKit
import WebKit

/// 承载 WKWebView 的根控制器，同时作为 WebViewManager 的宿主，
/// 负责呈现 JS 弹窗、文件选择器、分享面板以及加载/错误覆盖层。
final class RootViewController: UIViewController {

    let manager: WebViewManager

    private let loadingView = UIView()
    private let spinner = UIActivityIndicatorView(style: .medium)
    private let loadingLabel = UILabel()

    private let errorView = UIView()
    private let errorIcon = UIImageView()
    private let errorTitle = UILabel()
    private let errorHint = UILabel()
    private let retryButton = UIButton(type: .system)

    init() {
        self.manager = WebViewManager(controller: nil)
        super.init(nibName: nil, bundle: nil)
        manager.attach(controller: self)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        setupWebView()
        setupLoading()
        setupError()
        bindCallbacks()
        manager.loadHome()
    }

    // MARK: - 布局

    private func setupWebView() {
        view.addSubview(manager.webView)
        manager.webView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            manager.webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            manager.webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            manager.webView.topAnchor.constraint(equalTo: view.topAnchor),
            manager.webView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
    }

    private func setupLoading() {
        loadingView.backgroundColor = .systemBackground
        view.addSubview(loadingView)
        loadingView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate(pinEdges(loadingView))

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
        spinner.startAnimating()
        loadingLabel.text = "正在连接档案库…"
        loadingLabel.font = UIFont.preferredFont(forTextStyle: .footnote)
        loadingLabel.textColor = .secondaryLabel
    }

    private func setupError() {
        errorView.backgroundColor = .systemBackground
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
        retryButton.setTitle("重新加载", for: .normal)
        retryButton.titleLabel?.font = .systemFont(ofSize: 16, weight: .semibold)
        retryButton.backgroundColor = .systemBlue
        retryButton.setTitleColor(.white, for: .normal)
        retryButton.layer.cornerRadius = 8
        retryButton.contentEdgeInsets = UIEdgeInsets(top: 10, left: 24, bottom: 10, right: 24)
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

    private func bindCallbacks() {
        manager.onLoadingChanged = { [weak self] loading in
            self?.loadingView.isHidden = !loading
            if !loading { self?.errorView.isHidden = true }
        }
        manager.onError = { [weak self] _ in
            self?.loadingView.isHidden = true
            self?.errorView.isHidden = false
        }
    }

    @objc private func retry() {
        errorView.isHidden = true
        loadingView.isHidden = false
        manager.reload()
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
