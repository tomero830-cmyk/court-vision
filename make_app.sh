#!/bin/bash
# Builds ~/Applications/Court Vision.app (icon from assets/icon-1024.png) and adds it to the Dock.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/Court Vision.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# icon
IS=$(mktemp -d)/AppIcon.iconset; mkdir -p "$IS"
for s in 16 32 128 256 512; do
  sips -z $s $s "$HERE/assets/icon-1024.png" --out "$IS/icon_${s}x${s}.png" >/dev/null
  d=$((s*2)); sips -z $d $d "$HERE/assets/icon-1024.png" --out "$IS/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$IS" -o "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Court Vision</string>
<key>CFBundleDisplayName</key><string>Court Vision</string>
<key>CFBundleIdentifier</key><string>local.tomer.courtvision</string>
<key>CFBundleExecutable</key><string>CourtVision</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
PL
cat > "$APP/Contents/MacOS/CourtVision" <<SH
#!/bin/bash
cd "$HERE"
if ! /usr/bin/curl -s -o /dev/null http://127.0.0.1:8502/api/state; then
  nohup "$HERE/.venv/bin/python" "$HERE/server.py" > /tmp/cv_server.log 2>&1 &
  for i in \$(seq 1 30); do /usr/bin/curl -s -o /dev/null http://127.0.0.1:8502/api/state && break; sleep 0.3; done
fi
if [ -d "/Applications/Google Chrome.app" ]; then
  open -na "Google Chrome" --args --app=http://localhost:8502 --window-size=1400,900
else
  open "http://localhost:8502"
fi
SH
chmod +x "$APP/Contents/MacOS/CourtVision"
touch "$APP"
# add to Dock once
if ! defaults read com.apple.dock persistent-apps | grep -q "Court%20Vision.app"; then
  defaults write com.apple.dock persistent-apps -array-add "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>file://$HOME/Applications/Court%20Vision.app/</string><key>_CFURLStringType</key><integer>15</integer></dict></dict></dict>"
  killall Dock
fi
echo "built $APP"
