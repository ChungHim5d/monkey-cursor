#!/bin/sh
# Builds one universal (Apple silicon + Intel) macOS app and DMG without an Apple
# developer account: ad-hoc local signing only, no notarisation, no upload.
#   sh desktop/mac-release.sh
# Output: desktop/dist/Monkey Cursor.app and desktop/dist/Monkey-Cursor-<version>-universal.dmg
set -eu
cd "$(dirname "$0")"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' app/Cargo.toml | head -1)"
APP="dist/Monkey Cursor.app"

cargo build --release --locked --target aarch64-apple-darwin
cargo build --release --locked --target x86_64-apple-darwin

rm -rf dist
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
lipo -create -output "$APP/Contents/MacOS/monkey-cursor" \
  target/aarch64-apple-darwin/release/monkey-cursor target/x86_64-apple-darwin/release/monkey-cursor
lipo -create -output "$APP/Contents/MacOS/mc-watch" \
  target/aarch64-apple-darwin/release/mc-watch target/x86_64-apple-darwin/release/mc-watch
chmod +x "$APP/Contents/MacOS/monkey-cursor" "$APP/Contents/MacOS/mc-watch"
cp ../LICENSE ../docs/LICENCES.md ../docs/THIRD-PARTY-LICENCES.txt ../docs/RUST-STD-COPYRIGHT.html "$APP/Contents/Resources/"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Monkey Cursor</string>
  <key>CFBundleDisplayName</key><string>Monkey Cursor</string>
  <key>CFBundleIdentifier</key><string>com.monkeycursor.app</string>
  <key>CFBundleExecutable</key><string>monkey-cursor</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>${VERSION}</string>
  <key>CFBundleVersion</key><string>${VERSION}</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
# Free local signing only (ad-hoc). Gatekeeper still warns until opened with right-click > Open.
codesign --force --deep --sign - "$APP"
lipo -archs "$APP/Contents/MacOS/monkey-cursor"
mkdir -p dist/dmg
cp -R "$APP" dist/dmg/
ln -s /Applications dist/dmg/Applications
hdiutil create -volname "Monkey Cursor" -srcfolder dist/dmg -ov -format UDZO \
  "dist/Monkey-Cursor-${VERSION}-universal.dmg"
rm -rf dist/dmg
echo "built dist/Monkey-Cursor-${VERSION}-universal.dmg"
