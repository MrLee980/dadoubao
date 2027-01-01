import SwiftUI

/// App 入口。以纯 UIKit 的 RootViewController 作为根控制器，
/// SwiftUI 仅负责生命周期与窗口装配。
@main
struct DadoubaoApp: App {
    var body: some Scene {
        WindowGroup {
            RootViewControllerWrapper()
                .ignoresSafeArea(.container, edges: [.bottom])
        }
    }
}

/// RootViewController 的 SwiftUI 包装
struct RootViewControllerWrapper: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> RootViewController {
        RootViewController()
    }

    func updateUIViewController(_ controller: RootViewController, context: Context) {}
}
