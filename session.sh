#!/usr/bin/bash
# The second player's session: KWin as a window in the first player's desktop, with Plasma and the seat2.py input bridge inside.
# Started by ./seat2 as the second user; not meant to be run by hand.
HERE=$(dirname "$(readlink -f "$0")")

# If SUDO_UID is set, KDE tries to give its app cache to the user who called sudo. The second user
# may not do that, so no cache is created and the menu only offers "Run firefox".
unset SUDO_UID SUDO_GID SUDO_USER SUDO_COMMAND

if [[ -z $SEAT2_INNER ]]; then
    : "${XDG_RUNTIME_DIR:?}" "${SEAT2_HOST_DISPLAY:?}" "${DBUS_SESSION_BUS_ADDRESS:?}"
    unset DISPLAY XAUTHORITY WAYLAND_DISPLAY
    export XDG_CURRENT_DESKTOP=KDE XDG_SESSION_TYPE=wayland XDG_SESSION_DESKTOP=KDE
    export KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_MENU_PREFIX=plasma-
    # Otherwise the host desktop draws the cursor, and it only shows under the first player's mouse.
    export KWIN_FORCE_SW_CURSOR=1
    export SEAT2_INNER=1
    # KWin rule: Big Picture is always fullscreen. Other rules in the file are kept.
    rule=seat2-bigpicture
    kw() { kwriteconfig6 --file kwinrulesrc --group "$1" --key "$2" "$3"; }
    kr() { kreadconfig6 --file kwinrulesrc --group General --key "$1"; }
    # KWin 6.8 keeps the list in Order, older versions in rules and count.
    order=$(kr Order); rules=$(kr rules)
    if [[ ",$order,$rules," != *",$rule,"* ]]; then
        kw $rule Description "Steam Big Picture"
        kw $rule wmclass steam; kw $rule wmclassmatch 2
        kw $rule title "Big Picture"; kw $rule titlematch 2
        kw $rule fullscreen true; kw $rule fullscreenrule 2
        if [[ -n $order ]]; then
            kw General Order "$order,$rule"
        else
            rules=${rules:+$rules,}$rule
            kw General rules "$rules"
            kw General count "$(tr ',' '\n' <<<"$rules" | grep -c .)"
        fi
    fi
    # Some hosts lack a protocol KWin needs to start; see spb-shim.c.
    [[ -n $SEAT2_SHIM ]] && export LD_PRELOAD="$HERE/spb-shim.so"
    exec kwin_wayland --wayland-display "$SEAT2_HOST_DISPLAY" --socket wayland-seat2 \
        --width "${SEAT2_WIDTH:-1920}" --height "${SEAT2_HEIGHT:-1080}" \
        --xwayland --no-lockscreen --exit-with-session="$HERE/session.sh"
fi

# From here on we run inside KWin; WAYLAND_DISPLAY and DISPLAY point to it.
unset SEAT2_INNER KWIN_FORCE_SW_CURSOR
KWIN=$PPID
BIGPICTURE=$SEAT2_BIGPICTURE; unset SEAT2_BIGPICTURE
VARS=(WAYLAND_DISPLAY DISPLAY XAUTHORITY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE
      KDE_FULL_SESSION KDE_SESSION_VERSION XDG_MENU_PREFIX PULSE_SERVER PULSE_SINK)
SET=(); for v in "${VARS[@]}"; do [[ -v $v ]] && SET+=("$v"); done
if [[ -n $SEAT2_TEST ]]; then
    dbus-update-activation-environment "${SET[@]}"  # separate bus, leave systemd alone
else
    systemctl --user unset-environment XDG_CACHE_HOME  # may be left over from the fallback cache
    dbus-update-activation-environment --systemd "${SET[@]}"
    # Portals may be left over from the last session, with a stale display.
    systemctl --user try-restart xdg-desktop-portal.service plasma-xdg-desktop-portal-kde.service
fi

(
    trap 'kill $child 2>/dev/null; exit' TERM
    while kill -0 "$KWIN" 2>/dev/null; do
        python3 -u "$HERE/seat2.py" & child=$!
        wait $child
        sleep 1
    done
) &
bridge=$!

# "Stop Player 2 Desktop" creates this file: the first user may not signal our processes.
(
    while kill -0 "$KWIN" 2>/dev/null; do
        [[ -e $HERE/stop ]] && { kill "$KWIN"; break; }
        sleep 1
    done
) &
stopper=$!
trap 'kill $bridge $stopper 2>/dev/null' EXIT
trap 'exit' TERM INT HUP

# Rebuild the app list: with a stale cache, search only offers "Run firefox".
# Check and log the result: a silent failure here looks like broken app icons.
apps_ok() {
    kbuildsycoca6 --noincremental 2>&1 | sed 's/^/[apps] /'
    [[ ${PIPESTATUS[0]} == 0 ]] || return 1
    # The file must be non-empty and freshly written.
    [[ -n $(find "${XDG_CACHE_HOME:-$HOME/.cache}" -maxdepth 1 -name 'ksycoca6_*' -size +50k -mmin -1 2>/dev/null) ]]
}
echo "[apps] $(id -un) HOME=$HOME LANG=$LANG XDG_DATA_DIRS=$XDG_DATA_DIRS XDG_CONFIG_DIRS=$XDG_CONFIG_DIRS XDG_MENU_PREFIX=$XDG_MENU_PREFIX"
ls -ld "$HOME/.cache" "$HOME"/.cache/ksycoca6_* "$HOME"/.config/menus/* "$HOME"/.local/share/applications 2>&1 | sed 's/^/[apps] before: /'
grep -sE '^\[Plugins\]|Enabled=' "$HOME/.config/krunnerrc" | sed 's/^/[apps] krunnerrc: /'
if apps_ok; then
    echo "[apps] app list built"
else
    # ~/.cache is unusable: use a separate cache for this session.
    export XDG_CACHE_HOME="$XDG_RUNTIME_DIR/seat2-cache"
    mkdir -p "$XDG_CACHE_HOME"
    if apps_ok; then
        echo "[apps] ERROR in ~/.cache, using fallback cache $XDG_CACHE_HOME"
        # kded6 and apps are started by systemd and need the same cache.
        [[ -n $SEAT2_TEST ]] || dbus-update-activation-environment --systemd XDG_CACHE_HOME
    else
        unset XDG_CACHE_HOME
        echo "[apps] ERROR: the app list could not be built with the fallback cache either"
    fi
fi

# Pin the apps from SEAT2_PIN to the panel once. To repeat, delete the marker file.
PINNED=${XDG_CONFIG_HOME:-$HOME/.config}/seat2-pinned
read -r -d '' PIN_JS <<'JS'
var add = "@PIN@".split(" ").filter(Boolean).map(function (a) { return "applications:" + a; });
panels().forEach(function (p) {
    p.widgets().forEach(function (w) {
        if (w.type != "org.kde.plasma.icontasks" && w.type != "org.kde.plasma.taskmanager") return;
        w.currentConfigGroup = ["General"];
        var cur = String(w.readConfig("launchers", ""));
        var list = cur ? cur.split(",") : ["applications:systemsettings.desktop",
                                           "preferred://filemanager", "preferred://browser"];
        add.forEach(function (l) { if (list.indexOf(l) < 0) list.push(l); });
        w.writeConfig("launchers", list);
        w.reloadConfig();
        print("pinned");
    });
});
JS
PIN_JS=${PIN_JS//@PIN@/${SEAT2_PIN//[^A-Za-z0-9._ -]/}}
if [[ -n $SEAT2_PIN && ! -e $PINNED ]]; then
    (
        for _ in {1..20}; do
            sleep 1
            out=$(qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "$PIN_JS" 2>/dev/null)
            [[ $out == *pinned* ]] && { mkdir -p "${PINNED%/*}"; touch "$PINNED"; break; }
        done
    ) &
fi

# Big Picture mode: wait for the panel (20 s at most), then open Steam fullscreen.
if [[ -n $BIGPICTURE ]]; then
    (
        for _ in {1..20}; do
            sleep 1
            qdbus6 org.kde.plasmashell /PlasmaShell >/dev/null 2>&1 && break
        done
        exec python3 "$HERE/bigpicture.py" >/dev/null 2>&1
    ) &
fi

# Restart plasmashell after a crash; a normal exit ends the session.
while kill -0 "$KWIN" 2>/dev/null; do
    plasmashell --no-respawn && break
    sleep 1
done
