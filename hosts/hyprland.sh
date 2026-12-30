# Hyprland (with a Lua config, 0.55 or newer) as the first player's desktop. The user's config is not
# changed: everything here is set at runtime, and the reload at the end drops it.
HOST_SHIM=
host_prepare() {
    local lua
    lua=$(hyprctl monitors -j | python3 "$HERE/hosts/hyprland.py" "$SEAT2_OUTPUT" "$SEAT2_REFRESH") || {
        echo "Could not set up the second monitor: move the second desktop there by hand." >&2
        return 0
    }
    if [[ $(hyprctl eval "$lua") != ok ]]; then
        echo "Hyprland refused the setup: move the second desktop to its monitor by hand." >&2
        return 0
    fi
    # Repeat it while the desktop runs: a config reload drops the settings, and a workspace shortcut
    # can carry the cursor to the second monitor. $$ becomes sudo, so this ends with the desktop.
    setsid -f bash -c 'while sleep 1 && [[ -d /proc/$1 ]]; do hyprctl eval "$2"; done; hyprctl reload' \
        seat2-hyprland $$ "$lua" >/dev/null 2>&1
}
