# KDE Plasma as the first player's desktop.
HOST_SHIM=
host_prepare() {
    # Place the window with a KWin script. It lives until logout and leaves the user's window rules alone.
    local js=$RUN/kde-place.js id
    sed "s/@OUTPUT@/${SEAT2_OUTPUT//[^A-Za-z0-9._-]/}/" "$HERE/hosts/kde-place.js" >"$js"
    qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript seat2-place >/dev/null
    id=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$js" seat2-place)
    # KWin reuses ids after an unload, so /Scripting/Script$id may be someone else's script.
    # "start" runs every loaded script that is not running yet.
    if ! [[ $id =~ ^[0-9]+$ ]] || ! qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.start >/dev/null; then
        echo "Could not load the KWin script: move the second desktop to its monitor by hand." >&2
    fi
    # The second player's input is invisible to this session, which would lock or blank both screens
    # as soon as the first player is idle. $$ becomes sudo, so this ends together with the desktop.
    if command -v kde-inhibit >/dev/null; then
        setsid -f kde-inhibit --power --screenSaver tail --pid=$$ -f /dev/null >/dev/null 2>&1
    fi
}
