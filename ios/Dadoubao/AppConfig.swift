import Foundation

/// 应用配置：内置档案库域名，可在 UserDefaults 中覆盖（仅允许 https，本机回环可用 http）。
final class AppConfig {

    static let shared = AppConfig()

    private let defaults = UserDefaults.standard
    private let keyBaseURL = "dadoubao_base_url"

    private init() {}

    /// 内置正式档案库域名
    static let defaultBaseURL = "https://dadoubao.442580.xyz"

    /// 当前服务器地址（首页即此地址）
    var baseURL: URL {
        get {
            if let raw = defaults.string(forKey: keyBaseURL),
               let url = URL(string: raw), let scheme = url.scheme,
               scheme == "https" || (scheme == "http" && url.host == "127.0.0.1") {
                return url
            }
            return URL(string: AppConfig.defaultBaseURL)!
        }
        set {
            guard newValue.scheme == "https"
                || (newValue.scheme == "http" && newValue.host == "127.0.0.1") else { return }
            defaults.set(newValue.absoluteString, forKey: keyBaseURL)
        }
    }
}
