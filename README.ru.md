# niri-seat2

**Два игрока, один компьютер с Linux, два отдельных рабочих стола.** Вы остаётесь в своей сессии
niri на основном мониторе. Второй игрок получает полноценный KDE Plasma на втором мониторе, со
своей клавиатурой, мышью, звуком, пользователем Linux и аккаунтом Steam. Вторая видеокарта,
виртуальная машина и перезагрузка не нужны.

[English version](README.md): полная инструкция, безопасность и решение проблем.

## Что появится в лаунчере

| Значок | Что делает |
|---|---|
| Player 2 Desktop | Включает второй рабочий стол |
| Stop Player 2 Desktop | Закрывает его вместе со всеми программами |
| Big Picture for Two | Спрашивает пароль и открывает Steam Big Picture на обоих столах |

## Быстрая установка (Arch Linux)

```sh
sudo pacman -S --needed niri plasma-desktop kwin xorg-xwayland kitty gcc wayland libei \
    python-dbus python-evdev acl libcap libnotify qt6-tools
sudo useradd -m -G input,video player2
sudo passwd player2
sudo loginctl enable-linger player2
sudo setcap -r /usr/bin/kwin_wayland

git clone https://github.com/hhhsudo/niri-seat2 ~/niri-seat2
cd ~/niri-seat2
./install.sh
```

Затем:

1. Впишите в `~/.config/seat2/config` USB ID второй клавиатуры и мыши (`SEAT2_USB_ID`, список
   покажет `lsusb`). Свои устройства не указывайте: в вашей сессии они перестанут работать.
2. Добавьте в конфиг niri правила из [`examples/niri.kdl`](examples/niri.kdl) со своими мониторами.
3. Откройте **Player 2 Desktop** в лаунчере.

После каждого обновления пакета `kwin` команду `setcap -r` нужно повторить.

**Это не защита одного пользователя от другого.** Второй пользователь может читать ввод со всех
клавиатур и подключаться к вашей сессии, поэтому используйте только с теми, кому доверяете.
