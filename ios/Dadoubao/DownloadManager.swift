import Foundation
import WebKit
import UIKit
import UniformTypeIdentifiers

/// 处理 WKWebView 触发的下载，保存到 App 文档目录，并提供系统分享。
final class DownloadManager: NSObject, WKDownloadDelegate {

    static let shared = DownloadManager()

    /// 正在进行的下载目标文件 URL，按 download 记录
    private var destinations: [WKDownload: URL] = [:]

    func download(
        _ download: WKDownload,
        decideDestinationUsing response: URLResponse,
        suggestedFilename: String,
        completionHandler: @escaping (URL?) -> Void
    ) {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let name = sanitizedFilename(suggestedFilename, fallback: response.suggestedFilename)
        let url = uniqueURL(in: docs, filename: name)
        destinations[download] = url
        completionHandler(url)
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let url = destinations.removeValue(forKey: download) else { return }
        DispatchQueue.main.async {
            self.presentShareSheet(for: url)
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        destinations.removeValue(forKey: download)
        DispatchQueue.main.async {
            DownloadManager.toast("下载失败：\(error.localizedDescription)")
        }
    }

    // MARK: - 工具

    private func sanitizedFilename(_ name: String?, fallback: String?) -> String {
        let candidate = (name?.isEmpty == false ? name : fallback) ?? "download"
        let cleaned = candidate.replacingOccurrences(of: "/", with: "_")
        return cleaned.isEmpty ? "download" : cleaned
    }

    private func uniqueURL(in directory: URL, filename: String) -> URL {
        let ext = (filename as NSString).pathExtension
        let stem = (filename as NSString).deletingPathExtension
        var url = directory.appendingPathComponent(filename)
        var index = 1
        while FileManager.default.fileExists(atPath: url.path) {
            let suffix = ext.isEmpty ? "\(index)" : "\(index).\(ext)"
            url = directory.appendingPathComponent("\(stem) \(suffix)")
            index += 1
        }
        return url
    }

    private func presentShareSheet(for url: URL) {
        guard let scene = UIApplication.shared.connectedScenes
            .first(where: { $0.activationState == .foregroundActive }) as? UIWindowScene,
              let root = scene.windows.first(where: { $0.isKeyWindow })?.rootViewController else {
            return
        }
        var top = root
        while let presented = top.presentedViewController { top = presented }
        let controller = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        if let popover = controller.popoverPresentationController {
            popover.sourceView = top.view
            popover.sourceRect = CGRect(x: top.view.bounds.midX, y: top.view.bounds.midY, width: 0, height: 0)
            popover.permittedArrowDirections = []
        }
        top.present(controller, animated: true)
    }

    static func toast(_ message: String) {
        guard let scene = UIApplication.shared.connectedScenes
            .first(where: { $0.activationState == .foregroundActive }) as? UIWindowScene,
              let window = scene.windows.first(where: { $0.isKeyWindow }) else { return }
        let label = UILabel()
        label.text = message
        label.textColor = .white
        label.backgroundColor = UIColor.black.withAlphaComponent(0.7)
        label.textAlignment = .center
        label.numberOfLines = 0
        label.layer.cornerRadius = 8
        label.clipsToBounds = true
        label.font = .systemFont(ofSize: 14)
        label.frame = CGRect(x: 24, y: window.bounds.midY - 30,
                             width: window.bounds.width - 48, height: 60)
        window.addSubview(label)
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) {
            label.removeFromSuperview()
        }
    }
}
