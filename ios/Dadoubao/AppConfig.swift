import Foundation

/// 应用配置：内置档案库域名，持久化在 UserDefaults。
/// 与安卓 AppConfig 对应，但 iOS 端更新通过全能签软件源完成，故不含原生升级逻辑。
final class AppConfig {

    static let shared = AppConfig()

    private let defaults = UserDefaults.standard
    private let keyBaseURL = "dadoubao_base_url"

    private init() {}

    /// 内置正式档案库域名
    static let defaultBaseURL = "https://dadoubao.442580.xyz"

    /// 当前服务器地址
    var baseURL: URL {
        get {
            let raw = defaults.string(forKey: keyBaseURL) ?? AppConfig.defaultBaseURL
            guard let url = URL(string: raw), let scheme = url.scheme,
                  scheme == "https" || (scheme == "http" && url.host == "127.0.0.1") else {
                // 配置异常时回退到内置域名
                return URL(string: AppConfig.defaultBaseURL)!
            }
            return url
        }
        set {
            guard newValue.scheme == "https"
                || (newValue.scheme == "http" && newValue.host == "127.0.0.1") else {
                fatalError("仅允许 https 地址（本机回环可用 http://127.0.0.1）")
            }
            defaults.set(newValue.absoluteString, forKey: keyBaseURL)
        }
    }

    /// 首页地址
    var homeURL: URL { baseURL }
}
