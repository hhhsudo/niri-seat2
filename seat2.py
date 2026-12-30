#!/usr/bin/env python3
"""Takes over the second player's mouse and keyboard and feeds them to their KWin through libei.

Runs inside the second user's session (see session.sh). No root needed: that user is in the
input group. KWin is found through DBUS_SESSION_BUS_ADDRESS, devices through SEAT2_USB_ID.
"""
import ctypes as C
import os
import select
import signal
import sys
import time

import dbus
import evdev
from evdev import ecodes as e

RESCAN = 2  # seconds between checks for newly connected devices

KWIN = "org.kde.KWin"
EIS_PATH = "/org/kde/KWin/EIS/RemoteDesktop"
EIS_IFACE = "org.kde.KWin.EIS.RemoteDesktop"
EIS_KEYBOARD, EIS_POINTER = 1, 2  # connectToEIS bits, these differ from libei

CONNECT, DISCONNECT, SEAT_ADDED = 1, 2, 3
DEVICE_ADDED, DEVICE_REMOVED, PAUSED, RESUMED = 5, 6, 7, 8
POINTER, KEYBOARD, SCROLL, BUTTON = 1, 4, 16, 32

lib = C.CDLL("libei.so.1")


def fn(name, res, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = res, list(args)
    return f


P, I, U32, B, D = C.c_void_p, C.c_int, C.c_uint32, C.c_bool, C.c_double
new_sender = fn("ei_new_sender", P, P)
configure_name = fn("ei_configure_name", None, P, C.c_char_p)
setup_fd = fn("ei_setup_backend_fd", I, P, I)
get_fd = fn("ei_get_fd", I, P)
dispatch = fn("ei_dispatch", None, P)
get_event = fn("ei_get_event", P, P)
event_type = fn("ei_event_get_type", I, P)
event_seat = fn("ei_event_get_seat", P, P)
event_device = fn("ei_event_get_device", P, P)
event_unref = fn("ei_event_unref", P, P)
dev_has = fn("ei_device_has_capability", B, P, I)
dev_ref = fn("ei_device_ref", P, P)
dev_unref = fn("ei_device_unref", P, P)
start = fn("ei_device_start_emulating", None, P, U32)
motion = fn("ei_device_pointer_motion", None, P, D, D)
button = fn("ei_device_button_button", None, P, U32, B)
scroll = fn("ei_device_scroll_discrete", None, P, C.c_int32, C.c_int32)
key = fn("ei_device_keyboard_key", None, P, U32, B)
frame = fn("ei_device_frame", None, P, C.c_uint64)
now = fn("ei_now", C.c_uint64, P)
seat_bind = lib.ei_seat_bind_capabilities  # variadic
seat_bind.restype = None


def connect_kwin(timeout=15):
    """Returns (D-Bus connection, EIS fd). Keep the connection open or KWin drops the client."""
    bus = dbus.SessionBus()
    deadline = time.monotonic() + timeout
    while True:
        try:
            obj = bus.get_object(KWIN, EIS_PATH, introspect=False)
            fd, _cookie = obj.connectToEIS(dbus.Int32(EIS_KEYBOARD | EIS_POINTER),
                                           dbus_interface=EIS_IFACE)
            return bus, fd.take()
        except dbus.DBusException as err:
            if time.monotonic() > deadline:
                sys.exit(f"KWin refused the EIS connection: {err}")
            time.sleep(0.3)


class Bridge:
    def __init__(self, eis_fd):
        self.ei = new_sender(None)
        configure_name(self.ei, b"seat2")
        if setup_fd(self.ei, eis_fd) != 0:
            sys.exit("libei rejected the connection to KWin")
        self.fd = get_fd(self.ei)
        self.devices = {}      # device -> ready to receive
        self.seq = 0
        self.dx = self.dy = 0
        self.dirty = set()
        self.held = {}         # code -> (function, device)

    def pump(self):
        dispatch(self.ei)
        while ev := get_event(self.ei):
            kind = event_type(ev)
            if kind == DISCONNECT:
                sys.exit("KWin disconnected")
            elif kind == SEAT_ADDED:
                seat_bind(C.c_void_p(event_seat(ev)), C.c_int(POINTER), C.c_int(KEYBOARD),
                          C.c_int(BUTTON), C.c_int(SCROLL), C.c_void_p(None))
            elif kind == DEVICE_ADDED:
                self.devices[dev_ref(event_device(ev))] = False
            elif kind in (RESUMED, PAUSED):
                dev = event_device(ev)
                self.devices[dev] = kind == RESUMED
                if kind == RESUMED:
                    self.seq += 1
                    start(dev, self.seq)
            elif kind == DEVICE_REMOVED:
                dev = event_device(ev)
                if self.devices.pop(dev, None) is not None:
                    dev_unref(dev)
            event_unref(ev)

    def device(self, cap):
        return next((d for d, ok in self.devices.items() if ok and dev_has(d, cap)), None)

    def ready(self):
        return all(self.device(c) for c in (POINTER, KEYBOARD, BUTTON, SCROLL))

    def send(self, cap, func, *args):
        if dev := self.device(cap):
            func(dev, *args)
            self.dirty.add(dev)
        return dev

    def handle(self, ev):
        if ev.type == e.EV_REL:
            if ev.code == e.REL_X:
                self.dx += ev.value
            elif ev.code == e.REL_Y:
                self.dy += ev.value
            elif ev.code == e.REL_WHEEL:
                self.send(SCROLL, scroll, 0, -120 * ev.value)
            elif ev.code == e.REL_HWHEEL:
                self.send(SCROLL, scroll, 120 * ev.value, 0)
        elif ev.type == e.EV_KEY and ev.value in (0, 1):
            is_button = e.BTN_MOUSE <= ev.code <= e.BTN_TASK
            func, cap = (button, BUTTON) if is_button else (key, KEYBOARD)
            dev = self.send(cap, func, ev.code, bool(ev.value))
            if ev.value and dev:
                self.held[ev.code] = (func, dev)
            else:
                self.held.pop(ev.code, None)
        elif ev.type == e.EV_SYN and ev.code == e.SYN_REPORT:
            self.flush()

    def flush(self):
        if self.dx or self.dy:
            self.send(POINTER, motion, self.dx, self.dy)
            self.dx = self.dy = 0
        for dev in self.dirty:
            if dev in self.devices:
                frame(dev, now(self.ei))
        self.dirty.clear()

    def release_all(self):
        for code, (func, dev) in self.held.items():
            if dev in self.devices:
                func(dev, code, False)
                self.dirty.add(dev)
        self.held.clear()
        self.flush()


class Inputs:
    """The second player's devices. Finds them again after they are unplugged."""

    def __init__(self, usb_ids):
        self.usb_ids = usb_ids
        self.devices = {}     # fd -> InputDevice
        self.ignored = set()  # paths already checked that are not ours
        self.failed = set()   # paths we could not grab, to report them only once

    def scan(self):
        """Grabs every new matching node that has keys or motion."""
        paths = set(evdev.list_devices())
        self.ignored &= paths  # a path can be reused by another device
        self.failed &= paths
        for path in sorted(paths - self.ignored - {d.path for d in self.devices.values()}):
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            caps = dev.capabilities()
            if (dev.info.vendor, dev.info.product) not in self.usb_ids or not (e.EV_KEY in caps or e.EV_REL in caps):
                self.ignored.add(path)
                dev.close()
                continue
            try:
                dev.grab()
            except OSError as err:
                if path not in self.failed:
                    print(f"Could not grab {path} ({dev.name}): {err}", flush=True)
                    self.failed.add(path)
                dev.close()
                continue
            self.devices[dev.fd] = dev
            print(f"Grabbed {path} ({dev.name})", flush=True)

    def drop(self, fd):
        dev = self.devices.pop(fd)
        print(f"Disconnected: {dev.path} ({dev.name})", flush=True)
        self._close(dev)

    def close(self):
        for dev in self.devices.values():
            self._close(dev)
        self.devices.clear()

    @staticmethod
    def _close(dev):
        try:
            dev.close()  # closing also releases the grab
        except OSError:
            pass


def parse_ids(text):
    """'0724:0db0, 046d:c52b' -> {(0x0724, 0x0db0), (0x046d, 0xc52b)}"""
    try:
        ids = {tuple(int(x, 16) for x in item.split(":")) for item in text.replace(",", " ").split()}
    except ValueError:
        ids = set()
    if not ids or any(len(i) != 2 for i in ids):
        sys.exit(f"SEAT2_USB_ID must look like 0724:0db0 or 0724:0db0,046d:c52b, got {text!r}")
    return ids


def main():
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # same as Ctrl+C
    inputs = Inputs(parse_ids(os.environ.get("SEAT2_USB_ID", "")))
    _bus, eis_fd = connect_kwin()
    bridge = Bridge(eis_fd)
    while not bridge.ready():
        if not select.select([bridge.fd], [], [], 5)[0]:
            sys.exit("KWin offered no input devices within 5 seconds")
        bridge.pump()
    print("Connected to KWin.", flush=True)

    next_scan = 0
    waiting = False
    try:
        while True:
            if time.monotonic() >= next_scan:
                inputs.scan()
                next_scan = time.monotonic() + RESCAN
                if not inputs.devices and not waiting:
                    print("No matching keyboard or mouse found, waiting.", flush=True)
                waiting = not inputs.devices
            timeout = max(0, next_scan - time.monotonic())
            for fd in select.select([bridge.fd, *inputs.devices], [], [], timeout)[0]:
                if fd == bridge.fd:
                    bridge.pump()
                    continue
                try:
                    for ev in inputs.devices[fd].read():
                        bridge.handle(ev)
                except OSError:  # unplugged
                    bridge.release_all()
                    inputs.drop(fd)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.release_all()
        inputs.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
