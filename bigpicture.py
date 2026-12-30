#!/usr/bin/env python3
"""Opens Steam Big Picture for the current user, whether or not Steam is already running.

A running Steam sometimes ignores "steam steam://open/bigpicture", while its tray menu keeps working,
so the menu goes first. Inside Big Picture that menu item turns into "Exit Big Picture", hence the
exact names: a loose match would close Big Picture instead.
"""
import os
import time

URL = "steam://open/bigpicture"
LABELS = {"big picture", "big-picture-modus", "大屏幕", "nagy kép", "televisiotila",
          "gambar besar", "голям екран", "الصورة الكبيرة"}
ITEM = "org.kde.StatusNotifierItem"
WATCHER = "org.kde.StatusNotifierWatcher"
MENU = "com.canonical.dbusmenu"
PROPS = "org.freedesktop.DBus.Properties"


def steam_running():
    try:
        with open(os.path.expanduser("~/.steam/steam.pid")) as f:
            pid = int(f.read())
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip() == "steam"
    except (OSError, ValueError):
        return False


def click_tray():
    """Returns True if the Big Picture item was found and clicked."""
    import dbus
    bus = dbus.SessionBus()
    watcher = bus.get_object(WATCHER, "/StatusNotifierWatcher", introspect=False)
    for item in watcher.Get(WATCHER, "RegisteredStatusNotifierItems", dbus_interface=PROPS):
        name, slash, path = str(item).partition("/")
        try:
            obj = bus.get_object(name, slash + path or "/StatusNotifierItem", introspect=False)
            if str(obj.Get(ITEM, "Id", dbus_interface=PROPS)).lower() != "steam":
                continue
            menu = bus.get_object(name, obj.Get(ITEM, "Menu", dbus_interface=PROPS), introspect=False)
            _revision, root = menu.GetLayout(0, -1, dbus.Array([], signature="s"), dbus_interface=MENU)
            for entry in root[2]:
                label = str(entry[1].get("label", "")).replace("\xa0", " ").replace("_", "")
                if label.strip().lower() in LABELS:
                    menu.Event(entry[0], "clicked", dbus.String("", variant_level=1),
                               dbus.UInt32(int(time.time())), dbus_interface=MENU)
                    return True
        except dbus.DBusException:
            continue
    return False


def main():
    if steam_running():
        try:
            if click_tray():
                return
        except Exception as err:  # no tray, no D-Bus: the command below may still work
            print(f"Steam tray menu is unavailable: {err}", flush=True)
    os.execvp("steam", ["steam", URL])


if __name__ == "__main__":
    main()
