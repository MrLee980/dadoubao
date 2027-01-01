#!/bin/bash
#
# 在 macOS（Xcode 命令行）上构建未签名 iOS IPA。
# 未签名 IPA 适用于全能签等工具在设备端自行签名。
#
# 用法：bash ios/scripts/build-ipa.sh [版本号] [build号]
# 环境变量 VERSION / BUILD_NUMBER 也可指定（CI 用）。
# 仓库根目录下运行，或脚本会自动定位。
set -euo pipefail

VERSION="${1:-${VERSION:-0.5.4}}"
BUILD_NUMBER="${2:-${BUILD_NUMBER:-3}}"

# 定位仓库根目录（脚本位于 ios/scripts/）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO_ROOT"

PROJECT="ios/Dadoubao.xcodeproj"
SCHEME="Dadoubao"
DERIVED="ios/build/DerivedData"
OUT_DIR="ios/build/output"
IPA_NAME="dadoubao-${VERSION}.ipa"

echo "==> 可用 Xcode 版本"
xcodebuild -version
ls /Applications | grep -i Xcode || true

echo "==> 清理旧产物"
rm -rf "$DERIVED" "$OUT_DIR"
mkdir -p "$OUT_DIR"
# 转为绝对路径，避免后续子 shell cd 后相对路径失效
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

echo "==> 未签名 Release 构建（版本 ${VERSION}，build ${BUILD_NUMBER}）"
xcodebuild \
  -project "$PROJECT" \
  -scheme "$SCHEME" \
  -configuration Release \
  -destination 'generic/platform=iOS' \
  -derivedDataPath "$DERIVED" \
  CODE_SIGNING_ALLOWED=NO \
  CODE_SIGNING_REQUIRED=NO \
  CODE_SIGN_IDENTITY="" \
  ONLY_ACTIVE_ARCH=NO \
  MARKETING_VERSION="$VERSION" \
  CURRENT_PROJECT_VERSION="$BUILD_NUMBER" \
  build

APP_PATH="$(find "$DERIVED/Build/Products" -maxdepth 2 -name 'Dadoubao.app' -type d | head -n 1)"
if [ -z "$APP_PATH" ]; then
  echo "未找到构建产物 Dadoubao.app" >&2
  exit 1
fi
echo "==> 构建产物：$APP_PATH"

echo "==> 打包 Payload -> IPA"
STAGE="$(mktemp -d)"
mkdir -p "$STAGE/Payload"
cp -R "$APP_PATH" "$STAGE/Payload/"
( cd "$STAGE" && zip -qr "$OUT_DIR/$IPA_NAME" Payload )
rm -rf "$STAGE"

echo "==> 完成"
ls -lh "$OUT_DIR/$IPA_NAME"
# 输出绝对路径，便于 CI 读取
echo "IPA_PATH=$OUT_DIR/$IPA_NAME"
