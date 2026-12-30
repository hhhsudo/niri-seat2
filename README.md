# seat2

**Two players, one Linux PC, two separate desktops.** You keep your niri, KDE Plasma or
Hyprland session on the main monitor. The second player gets a full KDE Plasma desktop on the second monitor, with their own
keyboard, mouse, sound, Linux user and Steam account. No second GPU, virtual machine or reboot.

> **This project is vibe-coded.** Claude (AI) wrote the code; a human came up with the idea and tested
> it on one PC. It uses sudo to switch to the second user, so read the scripts before running them.

[Русская версия](README.ru.md)

## Features

- **Separate input.** The second keyboard and mouse control only the second desktop. They can be
  unplugged and plugged back in.
- **Separate user.** Own files, settings, browser and Steam login.
- **Separate sound.** Send the second player's audio to any output, such as their monitor.
- **Big Picture for Two.** One click and a password open Steam Big Picture fullscreen on both desktops.
- **Launcher entries.** Start and stop without a terminal.

| Launcher entry | What it does |
|---|---|
| Player 2 Desktop | Starts the second desktop |
| Stop Player 2 Desktop | Closes it, along with every app running in it |
| Big Picture for Two | Asks for your password, then opens Big Picture on both desktops |

## How it works

KWin runs as the second user, in a fullscreen window inside your desktop. `seat2.py` grabs the second
keyboard and mouse through evdev and passes their events to that KWin through libei.

On KDE, a small KWin script puts that window on the second monitor and keeps it on every virtual
desktop. With exactly two monitors it also keeps your cursor from wandering onto the second one.
While seat2 runs, your screens do not lock or turn off by themselves, because Plasma cannot
see the second player's activity.

On Hyprland, seat2 adds temporary window rules and moves the second monitor away in the layout, so
your cursor cannot reach it. Your config file is not changed, and the config is reloaded when the
second desktop closes.

Everything specific to one desktop is in `hosts/`.

niri does not support `wp_single_pixel_buffer_manager_v1`
([issue #619](https://github.com/niri-wm/niri/issues/619)), and nested KWin does not start without
it. `spb-shim.c` is a small `LD_PRELOAD` library that fills the gap. KDE and Hyprland do not need it.

## Requirements

Developed and used on Arch Linux with niri 26.04, Plasma 6.8 or Hyprland 0.57 as the main desktop, and an AMD GPU.
Other setups are untested.

```sh
sudo pacman -S --needed plasma-desktop kwin xorg-xwayland kitty gcc wayland libei \
    python-dbus python-evdev acl libcap libnotify qt6-tools
```

`konsole` works in place of `kitty`. Steam is only needed for Big Picture for Two. You also need a second monitor, keyboard and mouse.

## Setup

1. **Create the second user.** The `input` group lets it read the keyboard and mouse.
   ```sh
   sudo useradd -m -G input,video player2
   sudo passwd player2
   sudo loginctl enable-linger player2
   ```

2. **Install.** The launcher entries point to this folder, so do not move it afterwards.
   ```sh
   git clone https://github.com/hhhsudo/seat2 ~/seat2
   cd ~/seat2
   ./install.sh
   ```

3. **Set the devices** in `~/.config/seat2/config`. Find the USB IDs with `lsusb`:
   ```sh
   SEAT2_USB_ID=0724:0db0            # one receiver for both
   SEAT2_USB_ID=046d:c31c,046d:c077  # separate keyboard and mouse
   ```
   Do not list your own devices: they stop working in your session while seat2 runs.
   If both players have identical models, seat2 cannot tell them apart.

4. **KDE only:** nothing to set up if the second monitor is the only one besides your primary.
   Otherwise set its name in `SEAT2_OUTPUT` (list: `kscreen-doctor -o`). You are done.

   **Hyprland only:** the same, if the second monitor is not simply the second one in
   `hyprctl monitors`. A Lua config is required.

5. **niri only: add the window rules** from [`examples/niri.kdl`](examples/niri.kdl) to your niri config,
   with your own output names.

6. **niri only: remove `cap_sys_nice` from KWin.** The shim does not load while KWin has it.
   ```sh
   sudo setcap -r /usr/bin/kwin_wayland
   ```
   Every `kwin` package update restores it. seat2 notices and prints this command again.

Now open **Player 2 Desktop** from your launcher, or run `./seat2`.

### Starting without a password

By default a terminal opens to ask for your password, and it must stay open while the second
desktop runs. To skip it for normal starts, let your user run commands as `player2`:

```sh
echo "$USER ALL=(player2) NOPASSWD: ALL" | sudo install -m 440 /dev/stdin /etc/sudoers.d/99-seat2
sudo visudo -c
```

This does not give passwordless root. Big Picture for Two still asks for the password.

## Security

**This is not a security boundary. Use it only with people you trust.** The second user:

- is in the `input` group and can read every keyboard, including yours;
- can connect to your desktop session and to your sound server.

## LAN games

Both desktops share one network address. Host the game on one and connect to `127.0.0.1` from the
other. Automatic LAN discovery often fails in this setup, so enter the address by hand.

## Troubleshooting

The log is `~/.local/state/seat2.log`.

| Problem | What to do |
|---|---|
| KWin does not start after an update | Run the `setcap -r` command from step 6 (niri only) |
| `No matching keyboard or mouse found` | Check `SEAT2_USB_ID` against `lsusb` |
| `Could not grab` | Another program has taken the device exclusively |
| The menu only offers "Run firefox" | Look for `[apps]` lines in the log |
| The desktop opens on the wrong monitor | niri: check the output name in your rules. KDE and Hyprland: set `SEAT2_OUTPUT` |

## Uninstall

```sh
./install.sh uninstall
rm -r ~/.config/seat2
```

To undo the setup steps on niri, reinstall `kwin` to restore its capability, delete
`/etc/sudoers.d/99-seat2` if you created it, and remove the rules from your niri config.

## License

[MIT](LICENSE)
