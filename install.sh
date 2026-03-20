#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAIN="$SCRIPT_DIR/main.py"
AUTOSTART_DIR="$HOME/.config/autostart"
DESKTOP="$AUTOSTART_DIR/claude-usage-kde.desktop"

# Ensure shebang
if ! head -1 "$MAIN" | grep -q '^#!'; then
    sed -i '1s|^|#!/usr/bin/env python3\n|' "$MAIN"
fi

chmod +x "$MAIN"

mkdir -p "$AUTOSTART_DIR"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Claude Usage
Exec=$MAIN
Icon=utilities-system-monitor
StartupNotify=false
X-KDE-autostart-condition=
EOF

echo "Installed autostart entry: $DESKTOP"
echo "main.py is now executable."
echo ""
echo "To start now: python3 $MAIN"
echo "Or log out and back in for autostart."
