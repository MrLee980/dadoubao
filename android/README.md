# 大豆包 Android 客户端

大豆包安卓端采用 **WebView 混合架构**：界面与业务逻辑复用网页端，原生壳负责版本管理、文件选择、下载与系统能力。这样网页端发布升级后，App 内页面自动同步，无需重新发版；原生壳自身则通过签名包（.dapk）独立升级。

## 一、双层升级模型

| 层级 | 内容 | 升级方式 | 用户感知 |
|---|---|---|---|
| 网页层 | 档案、协作、预览等全部业务 | 服务端发布 .zdup，App 下次打开/刷新即新版 | 页面自动更新，无需安装 |
| 原生壳 | WebView 容器、更新器、桥接 | 服务端发布 .dapk，App 检查后下载安装 | 弹更新对话框，确认后安装 |

**网页层为何能即时生效：** WebView 使用 `LOAD_DEFAULT` 缓存模式，而服务端对 `index.html` 下发 `Cache-Control: no-store`，每次启动都重新校验入口；带内容哈希的静态资源（`/assets/*`）继续走缓存。网页升级后入口引用新哈希资源，App 加载的就是新版。

## 二、目录结构

```
android/
├── app/
│   ├── build.gradle.kts          # 模块构建配置、签名、依赖
│   ├── proguard-rules.pro
│   └── src/
│       ├── main/
│       │   ├── AndroidManifest.xml
│       │   ├── java/com/mrlee/dadoubao/
│       │   │   ├── DadoubaoApp.kt            # Application、通知渠道
│       │   │   ├── MainActivity.kt          # 主界面、更新流程编排
│       │   │   ├── config/AppConfig.kt      # 服务器地址（加密存储）
│       │   │   ├── web/                     # WebView 总装、桥接、文件选择、下载
│       │   │   └── update/                  # 更新器、Ed25519 验证、签名包解析、安装
│       │   └── res/
│       │       └── raw/release_pub          # 内置信任公钥（与 maintenance/release.pub 同源）
│       └── test/                            # JVM 单元测试与端到端测试
├── build.gradle.kts
├── settings.gradle.kts
├── gradle/wrapper/
└── gradlew
```

## 三、构建环境

| 工具 | 版本 |
|---|---|
| JDK | 17 |
| Android SDK Platform | 34（compileSdk/targetSdk） |
| Build Tools | 34.0.0 |
| Gradle | 8.9（wrapper 自动下载） |
| minSdk | 26（Android 8.0） |

### 命令行构建步骤

1. 安装 JDK 17 与 Android cmdline-tools，通过 `sdkmanager` 安装平台与构建工具。
2. 在 `android/` 下创建 `local.properties`，写入 SDK 路径：
   ```
   sdk.dir=/绝对路径/Android/Sdk
   ```
3. 构建：
   ```bash
   # Debug（使用调试签名，包名带 .debug 后缀）
   ./gradlew :app:assembleDebug
   # Release（开启 R8 混淆）
   ./gradlew :app:assembleRelease
   ```
4. 产物路径：`app/build/outputs/apk/<debug|release>/`。

### 配置 Release 签名（可选）

`app/build.gradle.kts` 会读取根目录 `keystore.properties`；文件不存在时 release 自动回退到调试签名。需要正式签名时创建该文件（已被 .gitignore 忽略，不会提交）：

```properties
storeFile=/绝对路径/keystore.jks
storePassword=你的密码
keyAlias=dadoubao
keyPassword=你的密码
```

## 四、服务器地址

- 档案库域名 `https://dadoubao.442580.xyz` 已内置为默认地址，App 打开即加载，无需手动填写。
- 地址通过 `EncryptedSharedPreferences` 加密存储；仅允许 `https://`（回环 `http://127.0.0.1` 用于本机调试）。
- 如需切换服务器，可调用 `showServerSetup()` 弹出修改框。

## 五、发布安卓升级包（.dapk）

### 1. 包格式

```
MAGIC("DADOUBAO-ANDROID-1\n") + Ed25519 签名(64B) + ZIP(manifest.json + app.apk)
```

- 与网页升级共用同一把 Ed25519 私钥（默认 `~/.config/zhida/release.key`），App 内置公钥可同时验证两类包。
- 私钥不离开开发机；App 验证签名后还会核对 APK 的 SHA-256 与大小。

### 2. 签发与部署

```bash
# 仅签发，输出到 output/
python ops/release_android.py app-release.apk \
    --version 0.5.3 --code 2 --notes "修复下载问题" --min-web 0.5.0

# 直接部署到服务端 STATE 目录（写入 mobile/packages 与 mobile/manifest.json）
python ops/release_android.py app-release.apk \
    --version 0.5.3 --code 2 --notes "修复下载问题" --min-web 0.5.0 \
    --deploy /data
```

参数说明：

| 参数 | 含义 |
|---|---|
| `--version` | 三段版本号，必须高于现网 |
| `--code` | 整数 versionCode，必须递增；更新判断以此为准 |
| `--force` | 强制更新，对话框不可取消 |
| `--min-web` | 兼容的最低网页版本 |
| `--deploy` | 服务端 STATE 目录，传入即上线 |

### 3. 服务端接口

| 接口 | 方法 | 说明 |
|---|---|---|
| `/api/mobile/latest` | GET | 返回最新清单；未配置时返回空清单（version 0.0.0） |
| `/api/mobile/package/<版本>.dapk` | GET | 下载签名包，文件名白名单校验，防路径穿越 |

App 启动约 2 秒后自动检查更新；网页端也可通过 JS 桥 `DadoubaoNative.requestAppUpdate()` 主动触发。

### 4. JS 桥能力（注入对象 `DadoubaoNative`）

| 方法 | 作用 |
|---|---|
| `platform()` / `appVersionName()` / `appVersionCode()` | 环境与版本信息 |
| `onWebVersion(version)` | 网页上报当前版本，原生壳据此判断网页是否升级并刷新 |
| `requestAppUpdate()` | 触发壳更新检查 |
| `shareText(title, text)` | 系统分享（补充 Web Share API） |

## 六、测试

```bash
./gradlew :app:testDebugUnitTest
```

- `Ed25519Test`：RFC 8032 官方测试向量，验证手写 Ed25519 验证器。
- `ReleasePackageTest`：用 Python 签发的真实 .dapk 做端到端信任链验证，并验证篡改/错误公钥被拒绝。

## 七、已知限制与后续规划

1. 网页 `<input type=file webkitdirectory>` 的文件夹上传在 WebView 中不支持，当前走系统文件选择器（单/多文件）；后续可通过 Storage Access Framework 实现目录选择。
2. 在线状态等内存状态仍依赖单进程，与网页端一致。
3. 应用内安装需要用户在系统设置中允许"安装未知来源应用"，首次会自动跳转引导。
4. 后续可扩展：原生生物识别登录、推送通知、下载断点续传、平板自适应布局。
