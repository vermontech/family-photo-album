#!/usr/bin/env bash
# Build "Family Photos.app" and put it in the Applications folder of the family Mac. The new one is checked over there before it
# takes the place of the old one, and the old one is kept once, beside the photos. Names and favorites live in a
# home folder and are never touched. usage: install.sh [host]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${1:-$(cd "$HERE/.." && python3 -c "import settings; print(settings.need_host())")}"
OUT="$(mktemp -d)"
bash "$HERE/../viewer/mac/build_app.sh" "$OUT"
NEW="/Users/Shared/Family Photos/.incoming"
ssh "$HOST" "mkdir -p '$NEW'"
rsync -rlt --delete --timeout=60 "$OUT/Family Photos.app" "$HOST:$NEW/"
ssh "$HOST" bash -s <<'REMOTE'
set -euo pipefail
SITE="/Users/Shared/Family Photos"; NEW="$SITE/.incoming/Family Photos.app"; APP="/Applications/Family Photos.app"; OLD="$SITE/.previous"
codesign --verify --strict "$NEW"
chmod -R a+rX "$NEW"
if [ -d "$APP" ]; then mkdir -p "$OLD"; rm -rf "$OLD/Family Photos.app"; mv "$APP" "$OLD/"; fi
mv "$NEW" "$APP"
codesign --verify --strict "$APP"
echo "installed $(defaults read "$APP/Contents/Info" CFBundleVersion) archs: $(lipo -archs "$APP/Contents/MacOS/Family Photos" 2>/dev/null || file -b "$APP/Contents/MacOS/Family Photos" | head -1)"
xattr "$APP" | grep -c quarantine || true
REMOTE
