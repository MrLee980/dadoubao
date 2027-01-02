# 大豆包 iOS 客户端

大豆包 iOS 客户端采用 **WKWebView 混合架构**，与安卓客户端功能对齐：复用网页全部业务（档案管理、16 MiB 分片上传、水印预览、Yjs 实时协作等），原生层负责容器、文件选择、下载与系统分享。内置档案库域名 `https://dadoubao.442580.xyz`，打开即用。

- 部署目标：iOS 15.0 及以上，支持 iPhone 与 iPad（`TARGETED_DEVICE_FAMILY = 1,2`）
- 当前版本：0.5.9（build 8）
- 语言：Swift 5，SwiftUI 生命周期 + UIKit 根控制器
- 包名：`com.mrlee.dadoubao`
- 交付物：**未签名 IPA**，由全能签等工具在设备端自行签名安装
- 软件源条目：全能签源包含「大豆包」（GitHub 直连）与「大豆包（代理下载）」（`https://gh-proxy.com/` 前缀加速，同一 IPA）两项，按网络情况任选其一

## 目录结构

```
ios/
├── Dadoubao.xcodeproj/          # 手写 Xcode 工程（含共享 scheme）
├── Dadoubao/
│   ├── DadoubaoApp.swift        # @main 入口
│   ├── RootViewController.swift # 根控制器 + 加载/错误覆盖层
│   ├── WebViewManager.swift    # WKWebView 配置、导航、JS 弹窗、下载拦截
│   ├── DownloadManager.swift   # 下载处理与系统分享
│   ├── UpdateChecker.swift     # 启动后检查新版并弹窗提示（GitHub / 软件源清单）
│   ├── AppConfig.swift         # 内置域名与配置
│   ├── Info.plist              # 权限描述、方向、ATS
│   └── Assets.xcassets         # 应用图标、强调色
├── scripts/
│   └── build-ipa.sh            # 未签名构建 + 打包脚本
└── source/
    ├── dadoubao-sign.json       # 全能签软件源（直连 + gh-proxy 代理下载两个条目）
    └── altstore.json           # AltStore/Feather/SideStore 软件源
```

## 云端构建（推荐，本地无需 Xcode）

本仓库已配置 GitHub Actions（`.github/workflows/mobile-build.yml`，与 Android 共用同一工作流），在公开仓库使用云端 macOS 虚拟机，**免费且无分钟限制**，虚拟机预装 Xcode 与 iOS SDK。

触发方式：

1. **推送 main 分支**：自动构建，产物在 Actions 页面的 Artifacts 中下载（保留 30 天）。
2. **手动触发**：Actions 页面选择「iOS 云端构建 → Run workflow」，可指定版本号。
3. **推送标签 `v*`**：构建并自动把 APK 与 IPA 一起发布到 GitHub Releases。

构建脚本内部执行 `xcodebuild CODE_SIGNING_ALLOWED=NO` 未签名构建，再将 `Dadoubao.app` 装入 `Payload/` 压缩为 IPA。

## 本地构建（可选，需自行安装 Xcode）

若已安装 Xcode，可在仓库根目录直接运行：

```bash
bash ios/scripts/build-ipa.sh 0.5.2
```

或在 Xcode 中打开 `ios/Dadoubao.xcodeproj`，选择目标设备后构建。未签名 IPA 输出在 `ios/build/output/`。

## 软件源（全能签自签）

软件源本质是一个托管在 HTTPS 上的 JSON。本仓库提供两种格式，均已随仓库公开，可直接订阅。

### 全能签（原生格式）

源地址：

```
https://raw.githubusercontent.com/MrLee980/dadoubao/main/ios/source/dadoubao-sign.json
```

添加步骤：

1. 打开全能签，进入右上角「软件源」
2. 点击「添加第三方软件源」
3. 粘贴上面的地址并确认
4. 在源中找到「大豆包」，选择证书后签名安装

### AltStore / Feather / SideStore（通用格式）

源地址：

```
https://raw.githubusercontent.com/MrLee980/dadoubao/main/ios/source/altstore.json
```

在对应工具的「源 / Sources」中添加即可。

> 若 `raw.githubusercontent.com` 无法访问，可自行启用 GitHub Pages，或把源文件托管到任意 HTTPS 位置，并同步修改 JSON 中的 `sourceURL`。

## 发布新版本流程

1. 修改代码，并在 `ios/Dadoubao/Info.plist` 与工程配置中递增版本：
   - `MARKETING_VERSION`（如 `0.5.3`）与 `CFBundleShortVersionString`
   - `CURRENT_PROJECT_VERSION`（build 号，每次发布递增）
2. 推送代码触发云端构建，确认成功
3. 推送标签（如 `git tag v0.5.3 && git push origin v0.5.3`），云端自动发布 IPA 到 Releases
4. 用实际构建的 IPA 刷新软件源（大小与日期自动更新）：

```bash
.venv/bin/python ops/update_ios_source.py \
  --version 0.5.3 --build 2 --ipa ios/build/output/dadoubao-0.5.3.ipa
```

5. 提交源文件改动。全能签刷新源后即可看到新版本并下载自签。

## 功能范围与限制

- 网页全部业务能力在 WKWebView 中直接可用，与网页端、安卓端一致。
- 文件上传使用 WKWebView 系统默认机制：网页文件输入会自动弹出系统选择器，无需自定义实现；多选由网页控件决定。相册、相机、麦克风用途已在 Info.plist 声明。
- 下载文件保存到 App 文档目录，完成后弹出系统分享面板；已开启「文件」App 共享（`UIFileSharingEnabled`）。
- iOS 不支持应用内直接安装升级，版本更新通过软件源重新下载签名安装完成。
- 未签名 IPA 本身不含任何证书，安装后的有效期与权限由签名所用证书决定。
- ProMotion 屏幕支持 120Hz：`Info.plist` 已开启 `CADisableMinimumFrameDurationOnPhone`，自绘动画与滚动可跑满 120Hz。
- 启动优化：启动屏使用品牌底色（`LaunchBackground`），首帧渲染后再创建 `WKWebView`；网页缓存改为协议缓存策略（`index.html` 仍由服务端 `no-store` 控制每次校验）。
