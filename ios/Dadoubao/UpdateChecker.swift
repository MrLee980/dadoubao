import UIKit

/// 启动后检查是否有新版 iOS 客户端：优先读 GitHub Releases，其次读全能签软件源清单。
/// iOS 不能应用内安装，检测到新版只弹窗提示，由用户打开全能签在软件源中自签更新。
final class UpdateChecker {

    /// 全能签 / AltStore 软件源地址（也用于「复制软件源地址」）
    static let sourceURL = "https://raw.githubusercontent.com/MrLee980/dadoubao/main/ios/source/dadoubao-sign.json"

    private static let releasesAPI = "https://api.github.com/repos/MrLee980/dadoubao/releases?per_page=30"
    private static let mirrorURL = "https://cdn.jsdelivr.net/gh/MrLee980/dadoubao@main/ios/source/dadoubao-sign.json"
    private static let notifiedKey = "dadoubao_notified_version"

    private struct Latest {
        let version: String
        let notes: String
    }

    /// 延后到首屏之后检查，不阻塞启动
    static func schedule(presenter: UIViewController, delay: TimeInterval = 1.5) {
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
            check(presenter: presenter)
        }
    }

    private static func check(presenter: UIViewController) {
        let current = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.0.0"
        fetchLatest { latest in
            guard let latest = latest, compare(latest.version, current) > 0 else { return }
            // 同一新版本只提示一次，避免每次打开都弹窗
            if UserDefaults.standard.string(forKey: notifiedKey) == latest.version { return }
            UserDefaults.standard.set(latest.version, forKey: notifiedKey)
            DispatchQueue.main.async { present(latest, presenter: presenter) }
        }
    }

    private static func fetchLatest(_ completion: @escaping (Latest?) -> Void) {
        request(releasesAPI, parse: { parseReleases($0) }) { latest in
            if let latest = latest {
                completion(latest)
                return
            }
            // GitHub API 不可达时退回软件源清单（jsDelivr 优先，其次 GitHub Raw）
            request(mirrorURL, parse: { parseSource($0) }) { mirrored in
                if let mirrored = mirrored {
                    completion(mirrored)
                    return
                }
                request(sourceURL, parse: { parseSource($0) }) { completion($0) }
            }
        }
    }

    private static func request(
        _ urlString: String,
        parse: @escaping (Any) -> Latest?,
        completion: @escaping (Latest?) -> Void
    ) {
        guard let url = URL(string: urlString) else {
            completion(nil)
            return
        }
        var req = URLRequest(url: url, timeoutInterval: 8)
        req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        req.setValue("dadoubao-ios", forHTTPHeaderField: "User-Agent")
        URLSession.shared.dataTask(with: req) { data, response, _ in
            guard let data = data,
                  let code = (response as? HTTPURLResponse)?.statusCode, code == 200,
                  let json = try? JSONSerialization.jsonObject(with: data) else {
                completion(nil)
                return
            }
            completion(parse(json))
        }.resume()
    }

    /// GitHub Releases 列表：取带 .ipa 附件的最新正式版本
    private static func parseReleases(_ json: Any) -> Latest? {
        guard let list = json as? [[String: Any]] else { return nil }
        var best: Latest?
        for rel in list {
            if rel["draft"] as? Bool == true || rel["prerelease"] as? Bool == true { continue }
            guard let tag = rel["tag_name"] as? String else { continue }
            let version = normalize(tag)
            guard valid(version) else { continue }
            guard let assets = rel["assets"] as? [[String: Any]],
                  assets.contains(where: { ($0["name"] as? String)?.hasSuffix(".ipa") == true }) else { continue }
            if let current = best, compare(version, current.version) <= 0 { continue }
            let notes = (rel["body"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            best = Latest(version: version, notes: notes)
        }
        return best
    }

    /// 软件源清单：apps[0].version 即最新发布版本
    private static func parseSource(_ json: Any) -> Latest? {
        guard let root = json as? [String: Any],
              let apps = root["apps"] as? [[String: Any]],
              let first = apps.first,
              let raw = first["version"] as? String else { return nil }
        let version = normalize(raw)
        guard valid(version) else { return nil }
        return Latest(version: version, notes: "")
    }

    private static func normalize(_ raw: String) -> String {
        let value = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if value.hasPrefix("v") || value.hasPrefix("V") { return String(value.dropFirst()) }
        return value
    }

    private static func valid(_ version: String) -> Bool {
        let parts = version.split(separator: ".", omittingEmptySubsequences: false)
        return parts.count == 3 && parts.allSatisfy { Int($0) != nil }
    }

    private static func compare(_ a: String, _ b: String) -> Int {
        let x = a.split(separator: ".").map { Int($0) ?? 0 }
        let y = b.split(separator: ".").map { Int($0) ?? 0 }
        for i in 0..<3 {
            let left = i < x.count ? x[i] : 0
            let right = i < y.count ? y[i] : 0
            if left != right { return left - right }
        }
        return 0
    }

    private static func present(_ latest: Latest, presenter: UIViewController) {
        guard presenter.view.window != nil, presenter.presentedViewController == nil else { return }
        var text = ""
        if !latest.notes.isEmpty { text += String(latest.notes.prefix(500)) + "\n\n" }
        text += "请打开全能签，在「大豆包软件源」中获取新版并自签安装（国内网络可选「大豆包（代理下载）」）。"
        let alert = UIAlertController(title: "发现新版本 v\(latest.version)", message: text, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "复制软件源地址", style: .default) { _ in
            UIPasteboard.general.string = UpdateChecker.sourceURL
        })
        alert.addAction(UIAlertAction(title: "知道了", style: .cancel))
        presenter.present(alert, animated: true)
    }
}
