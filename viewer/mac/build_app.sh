#!/usr/bin/env bash
# Build "Family Photos.app" (Intel + Apple silicon, ad-hoc signed). usage: build_app.sh <folder to put it in>
set -euo pipefail
OUT="${1:?folder to put the app in}"
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
APP="$TMP/Family Photos.app"
mkdir -p "$OUT" "$APP/Contents/MacOS" "$APP/Contents/Resources" "$TMP/icon.iconset"
for arch in x86_64 arm64; do
  swiftc -O -swift-version 5 -target "$arch-apple-macos13.0" "$HERE/main.swift" "$HERE/bridge.swift" "$HERE/desktop.swift" -o "$TMP/fp-$arch"
done
lipo -create "$TMP/fp-x86_64" "$TMP/fp-arm64" -output "$APP/Contents/MacOS/Family Photos"
swiftc "$HERE/icon.swift" -o "$TMP/icon" && "$TMP/icon" "$TMP/icon.png"
for s in 16 32 128 256 512; do
  sips -z $s $s "$TMP/icon.png" --out "$TMP/icon.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$TMP/icon.png" --out "$TMP/icon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$TMP/icon.iconset" -o "$APP/Contents/Resources/icon.icns"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Family Photos</string>
<key>CFBundleIdentifier</key><string>home.family.photos</string>
<key>CFBundleExecutable</key><string>Family Photos</string>
<key>CFBundleIconFile</key><string>icon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>$(date +%Y%m%d%H%M)</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSDesktopFolderUsageDescription</key><string>To put copies of your photos and videos on your Desktop.</string>
<key>NSRemovableVolumesUsageDescription</key><string>To show the full-size photos on the photo drive.</string>
</dict></plist>
PLIST
codesign --force --sign - "$APP"
codesign --verify --strict "$APP"
ditto "$APP" "$OUT/Family Photos.app"
cp "$TMP/icon.png" "$OUT/icon.png"
echo "built $OUT/Family Photos.app ($(lipo -archs "$APP/Contents/MacOS/Family Photos"))"
