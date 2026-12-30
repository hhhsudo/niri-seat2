#!/usr/bin/env python3
"""Prints the Lua code that prepares Hyprland for the second desktop. Safe to run again and again.

Usage: hyprctl monitors -j | hyprland.py [output name] [refresh rate]
"""
import json
import sys

GAP = 10000  # pixels between the monitors: the cursor cannot cross empty space

# no_initial_focus is left out on purpose: with it, Hyprland does not make the window fullscreen.
CODE = """
local second, main = hl.get_monitor("%(second)s"), hl.get_monitor("%(main)s")
if second and main then
    if second.x ~= %(x)d then
        hl.monitor(%(second_spec)s)
        hl.window_rule({ name = "seat2", match = { title = "^KDE Wayland Compositor.*" },
                         monitor = "%(second)s", fullscreen = true, idle_inhibit = "always" })
        hl.window_rule({ name = "seat2-bigpicture", match = { class = "^steam$", title = ".*Big Picture.*" },
                         monitor = "%(main)s", fullscreen = true })
    end
    -- Monitors with an automatic position follow the second one: pin them where they were.
%(pins)s
    local window = hl.get_window("title:^KDE Wayland Compositor.*")
    if window and window.fullscreen ~= 2 then
        hl.dispatch(hl.dsp.window.fullscreen({ window = window }))
    end
    local at, active = hl.get_monitor_at_cursor(), hl.get_active_monitor()
    if (at and at.name == "%(second)s") or (active and active.name == "%(second)s") then
        hl.dispatch(hl.dsp.focus({ monitor = "%(main)s" }))
        at = hl.get_monitor_at_cursor()
        if at and at.name == "%(second)s" then
            hl.dispatch(hl.dsp.cursor.move({ x = main.x + %(cx)d, y = main.y + %(cy)d }))
        end
    end
end
"""


def size(m):
    w, h = m["width"], m["height"]
    if m["transform"] % 2:  # rotated by 90 or 270 degrees
        w, h = h, w
    return w / m["scale"], h / m["scale"]


def best_refresh(m, wanted):
    """The wanted refresh rate, or the highest one at the current resolution.

    Without a monitor rule Hyprland takes the monitor's preferred mode, often 60 Hz on a 144 Hz screen.
    """
    if wanted:
        return float(wanted)
    size_ = f"{m['width']}x{m['height']}@"
    rates = [float(mode[len(size_):].removesuffix("Hz")) for mode in m.get("availableModes", [])
             if mode.startswith(size_)]
    return max(rates + [m["refreshRate"]])


def spec(m, x, y):
    depth = ", bitdepth = 10" if "2101010" in m.get("currentFormat", "") else ""
    return (f'{{ output = "{m["name"]}", mode = "{m["width"]}x{m["height"]}@{m["refreshRate"]:.3f}", '
            f'position = "{x}x{y}", scale = "{m["scale"]}", transform = {m["transform"]}{depth} }}')


def pin(m):
    return (f'    do local m = hl.get_monitor("{m["name"]}")\n'
            f'    if m and (m.x ~= {m["x"]} or m.y ~= {m["y"]}) then hl.monitor({spec(m, m["x"], m["y"])}) end end')


def main():
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    monitors = sorted(json.load(sys.stdin), key=lambda m: m["id"])
    second = next((m for m in monitors if m["name"] == wanted), None) if wanted else \
        next(iter(monitors[1:]), None)
    if second is None or len(monitors) < 2:
        sys.exit(f"No monitor {wanted or 'besides the first one'}")
    second["refreshRate"] = best_refresh(second, sys.argv[2] if len(sys.argv) > 2 else "")
    others = [m for m in monitors if m is not second]
    first = others[0]
    w, h = size(first)
    x = round(max(m["x"] + size(m)[0] for m in others)) + GAP
    print(CODE % {
        "second": second["name"], "main": first["name"], "x": x,
        "second_spec": spec(second, x, 0), "pins": "\n".join(map(pin, others)),
        "cx": w / 2, "cy": h / 2,
    })


if __name__ == "__main__":
    main()
