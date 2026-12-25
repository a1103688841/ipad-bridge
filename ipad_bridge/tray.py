"""Notification-area icon: shows the state and offers the few actions a user needs."""
import logging
import os
import threading

import pystray
from PIL import Image, ImageDraw

log = logging.getLogger(__name__)

_COLORS = {
    "waiting": (150, 150, 150, 255),  # advertising, no iPad connected
    "disabled": (235, 145, 35, 255),   # disabled (Bluetooth connection is kept)
    "pc": (40, 120, 230, 255),        # iPad connected, input stays on the PC
    "ipad": (30, 170, 80, 255),       # input goes to the iPad
}


def _tablet(color):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((12, 4, 52, 60), radius=8, fill=color)
    d.rounded_rectangle((17, 10, 47, 50), radius=3, fill=(255, 255, 255, 255))
    d.ellipse((29, 52, 35, 58), fill=(255, 255, 255, 255))
    return img


class Tray:
    def __init__(self, on_toggle, on_quit, on_reset_bluetooth, config_path, log_path,
                 on_set_enabled=None, on_set_edge_switch=None, enabled=True, edge_switch=True,
                 hotkey="Ctrl+Alt+Q", reminder=None):
        self._enabled = bool(enabled)
        self._edge_switch = bool(edge_switch)
        self._connected = False
        self._state = "waiting" if self._enabled else "disabled"
        self._hotkey = hotkey
        self._reminder = reminder
        self._fallback_notice = False
        self._on_toggle = on_toggle
        self._on_quit = on_quit
        self._on_set_enabled = on_set_enabled or (lambda enabled: None)
        self._on_set_edge_switch = on_set_edge_switch or (lambda enabled: None)
        menu = pystray.Menu(
            pystray.MenuItem(lambda item: self._status_text(), None, enabled=False),
            pystray.MenuItem(
                "启用",
                lambda: self._on_set_enabled(not self._enabled),
                checked=lambda item: self._enabled,
            ),
            pystray.MenuItem(
                "划到屏幕边缘时切换设备",
                lambda: self._on_set_edge_switch(not self._edge_switch),
                checked=lambda item: self._edge_switch,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda item: self._switch_label(),
                lambda: self._on_toggle(),
                default=True,
                enabled=lambda item: self._enabled and self._connected,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("重置蓝牙（iPad 连不上时用）", lambda: on_reset_bluetooth()),
            pystray.MenuItem("配对新 iPad（打开蓝牙设置）", lambda: os.startfile("ms-settings:bluetooth")),
            pystray.MenuItem("打开配置文件", lambda: os.startfile(config_path)),
            pystray.MenuItem("打开日志", lambda: os.startfile(log_path)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", lambda: self._on_quit()),
        )
        self.icon = pystray.Icon("ipad-bridge", _tablet(_COLORS[self._state]),
                                 "iPad Bridge：" + self._status_text(), menu)

    def _status_text(self):
        if self._state == "disabled":
            return "iPad 已连接，已停用" if self._connected else "已停用"
        return {
            "waiting": "等待 iPad 连接…",
            "pc": "iPad 已连接，键鼠在电脑上",
            "ipad": "正在控制 iPad",
        }[self._state]

    def _switch_label(self):
        text = "切回电脑" if self._state == "ipad" else "切换到 iPad"
        return "%s（%s）" % (text, self._hotkey) if self._hotkey else text

    def _show_reminder(self):
        if self._reminder is None:
            return
        try:
            if self._reminder.show():
                self._fallback_notice = False
                return
        except Exception:
            log.exception("persistent return reminder failed")
        try:
            self.icon.notify(self._reminder.message, "iPad Bridge")
            self._fallback_notice = True
        except Exception:
            log.exception("tray notification fallback failed")

    def _hide_reminder(self):
        if self._reminder is not None:
            try:
                self._reminder.hide()
            except Exception:
                log.exception("could not hide return reminder")
        if self._fallback_notice:
            try:
                self.icon.remove_notification()
            except Exception:
                log.exception("could not remove tray notification fallback")
            self._fallback_notice = False

    def start(self):
        threading.Thread(target=self.icon.run, name="tray", daemon=True).start()

    def stop(self):
        self._hide_reminder()
        self.icon.stop()

    def update(self, connected, ipad_mode, enabled=None, edge_switch=None):
        enabled = self._enabled if enabled is None else bool(enabled)
        edge_switch = self._edge_switch if edge_switch is None else bool(edge_switch)
        connected = bool(connected)
        ipad_mode = bool(ipad_mode)
        if ipad_mode:
            state = "ipad"
        elif not enabled:
            state = "disabled"
        elif not connected:
            state = "waiting"
        else:
            state = "pc"
        new = (state, connected, enabled, edge_switch)
        old = (self._state, self._connected, self._enabled, self._edge_switch)
        if new == old:
            return
        previous_state = self._state
        appearance_changed = state != self._state or connected != self._connected
        self._state, self._connected, self._enabled, self._edge_switch = new
        if appearance_changed:
            self.icon.icon = _tablet(_COLORS[state])
            self.icon.title = "iPad Bridge：" + self._status_text()
        self.icon.update_menu()
        if state == "ipad" and previous_state != "ipad":
            self._show_reminder()
        elif previous_state == "ipad" and state != "ipad":
            self._hide_reminder()
