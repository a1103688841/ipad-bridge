"""Persistent native Windows reminder shown while the iPad has input control."""
import logging
import threading
import winreg

from winrt.windows.ui.notifications import (
    ToastNotification,
    ToastNotificationManager,
    ToastTemplateType,
)

log = logging.getLogger(__name__)

APP_ID = "iPadBridge.Desktop"
TAG = "returnHint"
GROUP = "ipadBridge"
REGISTRY_KEY = r"Software\Classes\AppUserModelId" + "\\" + APP_ID
_ICON_URI = r"%SystemRoot%\System32\imageres.dll,-102"


def register_app_id():
    """Make the unpackaged app known to Windows notifications (current user only)."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "iPad Bridge")
        winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, _ICON_URI)
        winreg.SetValueEx(key, "IconBackgroundColor", 0, winreg.REG_SZ, "0")


def build_reminder_xml(hotkey):
    """Build a reminder-scenario toast that stays visible until dismissed or hidden."""
    doc = ToastNotificationManager.get_template_content(ToastTemplateType.TOAST_TEXT02)
    root = doc.document_element
    root.set_attribute("scenario", "reminder")
    root.set_attribute("duration", "long")
    texts = doc.get_elements_by_tag_name("text")
    texts.item(0).append_child(doc.create_text_node("正在控制 iPad"))
    texts.item(1).append_child(doc.create_text_node("按 %s 切回电脑" % hotkey))
    audio = doc.create_element("audio")
    audio.set_attribute("silent", "true")
    root.append_child(audio)
    return doc


class ReturnReminder:
    """Show one persistent reminder while in iPad mode and remove it on return."""

    def __init__(self, hotkey):
        self.hotkey = hotkey
        self.message = "按 %s 切回电脑" % hotkey
        self._lock = threading.Lock()
        self._registered = False
        self._notifier = None
        self._toast = None

    def show(self):
        with self._lock:
            if self._toast is not None:
                return True
            try:
                if not self._registered:
                    register_app_id()
                    self._registered = True
                if self._notifier is None:
                    self._notifier = ToastNotificationManager.create_toast_notifier(APP_ID)
                toast = ToastNotification(build_reminder_xml(self.hotkey))
                toast.tag = TAG
                toast.group = GROUP
                self._notifier.show(toast)
                self._toast = toast
                log.info("showing persistent return reminder: %s", self.message)
                return True
            except Exception:
                log.exception("could not show Windows return reminder")
                return False

    def hide(self):
        with self._lock:
            toast, self._toast = self._toast, None
            if toast is None or self._notifier is None:
                return
            try:
                self._notifier.hide(toast)
            except Exception:
                log.warning("could not hide Windows return reminder", exc_info=True)
            try:
                ToastNotificationManager.history.remove(TAG, GROUP, APP_ID)
            except Exception:
                log.debug("could not remove return reminder history", exc_info=True)
