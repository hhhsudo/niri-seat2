#!/usr/bin/bash
# Builds the shim and adds the launcher entries. Works in your home directory only, never calls sudo.
#   ./install.sh            install or update
#   ./install.sh uninstall  remove launcher entries and icons (settings are kept)
set -e
HERE=$(dirname "$(readlink -f "$0")")
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
APPS=$DATA/applications
ICONS=$DATA/icons/hicolor/scalable/apps
CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}/seat2/config
NAMES=(seat2 seat2-stop seat2-bigpicture)
refresh() { command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" || true; }

if [[ $1 == uninstall ]]; then
    for n in "${NAMES[@]}"; do rm -f "$APPS/$n.desktop" "$ICONS/$n.svg"; done
    refresh
    echo "Removed. Settings are still in $CONFIG"
    exit 0
fi

missing=()
for c in kwin_wayland plasmashell Xwayland gcc setfacl getcap qdbus6 kwriteconfig6 kbuildsycoca6 notify-send python3; do
    command -v "$c" >/dev/null || missing+=("$c")
done
command -v kitty >/dev/null || command -v konsole >/dev/null || missing+=("kitty or konsole")
for m in dbus evdev; do python3 -c "import $m" 2>/dev/null || missing+=("python module $m"); done
python3 -c 'import ctypes; ctypes.CDLL("libei.so.1")' 2>/dev/null || missing+=("libei")
if (( ${#missing[@]} )); then
    echo "Missing:" >&2; printf '  %s\n' "${missing[@]}" >&2
    exit 1
fi

# Build to a new file and rename it, so a running session is not disturbed.
gcc -shared -fPIC -O2 -Wall -o "$HERE/spb-shim.so.new" "$HERE/spb-shim.c"
mv "$HERE/spb-shim.so.new" "$HERE/spb-shim.so"

mkdir -p "$APPS" "$ICONS"
for n in "${NAMES[@]}"; do
    entry=$(<"$HERE/desktop/$n.desktop")
    printf '%s\n' "${entry//@DIR@/"$HERE"}" >"$APPS/$n.desktop"
    install -m 644 "$HERE/icons/$n.svg" "$ICONS/"
done
refresh

if [[ ! -e $CONFIG ]]; then
    install -D -m 644 "$HERE/config.example" "$CONFIG"
    echo "Created $CONFIG: set SEAT2_USB_ID there before the first start."
fi
echo "Installed. Keep this folder where it is: $HERE"
