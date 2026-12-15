"""Pixel Roommate - a pixel-art roommate who lives on your whole desktop.

Run:   python pixel_roommate.py
Icon:  python pixel_roommate.py --export-icon icon.ico   (used by build.bat)
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes
from datetime import datetime

import psutil
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QAction, QCursor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from roommate import config, winsys
from roommate.media import AudioPeak, MediaWatcher
from roommate.pet import PH, PW, WIN_H, WIN_W, Pet
from roommate.render import Renderer
from roommate.sprites import SpriteBank

APP_NAME = "Pixel Roommate"
HOTKEY_ID = 0x5052
DRAG_THRESHOLD = 6

W = Qt.WindowType
BASE_FLAGS = W.FramelessWindowHint | W.Tool | W.WindowDoesNotAcceptFocus | W.NoDropShadowWindowHint


def _transparent(widget):
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


class CharWindow(QWidget):
    """The roommate. Always on top; click-through except over the sprite."""

    def __init__(self, ctl):
        super().__init__(None, BASE_FLAGS | W.WindowStaysOnTopHint)
        _transparent(self)
        self.setWindowTitle(APP_NAME)
        self.ctl = ctl
        self.S = ctl.S
        self.setFixedSize(WIN_W * self.S, WIN_H * self.S)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.content = None
        self.paused = False
        self.hwnd = 0
        self.interactive = None
        self.press = None
        self.press_lx = 0.0
        self.dragging = False

    def showEvent(self, e):
        super().showEvent(e)
        if not self.hwnd:
            self.hwnd = int(self.winId())
            self.ctl.on_char_created()
        self.interactive = None   # re-apply click-through after every show
        self.update_hover()

    def show_frame(self, origin, content):
        if (self.x(), self.y()) != origin:
            self.move(*origin)
        if content != self.content:
            self.content = content
            self.update()

    def update_hover(self):
        """Clickable only while the cursor is over the sprite (or dragging)."""
        if not self.hwnd:
            return
        if self.press is not None or self.dragging:
            inside = True
        else:
            pos = QCursor.pos()
            lx = (pos.x() - self.x()) / self.S
            ly = (pos.y() - self.y()) / self.S
            rx, ry, rw, rh = self.ctl.pet.rect
            inside = rx - 1 <= lx <= rx + rw + 1 and ry - 1 <= ly <= ry + rh + 1
        if inside != self.interactive:
            self.interactive = inside
            winsys.set_click_through(self.hwnd, not inside)

    def paintEvent(self, e):
        p = QPainter(self)
        self.ctl.renderer.paint_content(p, self.content, self.paused)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.ctl.menu.popup(e.globalPosition().toPoint())
        elif e.button() == Qt.MouseButton.LeftButton and self.ctl.running:
            self.press = e.globalPosition()
            self.press_lx = e.position().x() / self.S

    def mouseMoveEvent(self, e):
        if self.press is None:
            return
        g = e.globalPosition()
        if not self.dragging and (g - self.press).manhattanLength() > DRAG_THRESHOLD:
            self.dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.ctl.pet.start_drag()
        if self.dragging:
            self.ctl.pet.drag_to(g.x(), g.y())
            self.ctl.render(self.ctl.pet.frame())   # follow the mouse, not the 10 FPS clock

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.press is None:
            return
        if self.dragging:
            self.ctl.pet.drop()
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.ctl.tick_now()
        else:
            self.ctl.pet.click(self.press_lx)
            self.ctl.tick_now()
        self.press = None
        self.dragging = False

    def nativeEvent(self, event_type, message):
        try:
            name = event_type.data() if hasattr(event_type, "data") else bytes(event_type)
            if name == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == winsys.WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    self.ctl.toggle_pause()
                    return True, 0
        except (TypeError, ValueError, OverflowError):
            pass
        return super().nativeEvent(event_type, message)


class FurnitureWindow(QWidget):
    """A static piece of furniture. Transparent pixels let clicks through."""

    def __init__(self, ctl, pixmap, on_top):
        super().__init__(None, BASE_FLAGS | (W.WindowStaysOnTopHint if on_top else W.WindowStaysOnBottomHint))
        _transparent(self)
        self.ctl = ctl
        self.on_top = on_top
        self.pixmap = pixmap
        self.setFixedSize(pixmap.size())

    def pin(self):
        if not self.on_top and self.isVisible():
            winsys.pin_bottom(int(self.winId()))

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pixmap)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.ctl.menu.popup(e.globalPosition().toPoint())


class PartnerWindow(QWidget):
    """The dance partner. Click-through; exists only while she is on screen."""

    def __init__(self, ctl):
        super().__init__(None, BASE_FLAGS | W.WindowStaysOnTopHint | W.WindowTransparentForInput)
        _transparent(self)
        self.renderer = ctl.renderer
        self.setFixedSize(PW * ctl.S, PH * ctl.S)
        self.content = None

    def show_frame(self, origin, content):
        if (self.x(), self.y()) != origin:
            self.move(*origin)
        if content != self.content:
            self.content = content
            self.update()
        if not self.isVisible():
            self.show()

    def paintEvent(self, e):
        p = QPainter(self)
        self.renderer.paint_content(p, self.content)
        p.end()


class OverlayWindow(QWidget):
    """Full-screen, click-through layer for bullets and cracked glass.

    Created when the first shot is fired and destroyed once the last impact has
    faded, so it costs nothing the rest of the time. Only the area that changed
    is repainted each frame.
    """

    def __init__(self, renderer, geometry):
        super().__init__(None, BASE_FLAGS | W.WindowStaysOnTopHint | W.WindowTransparentForInput)
        _transparent(self)
        self.renderer = renderer
        self.setGeometry(geometry)
        self.shots = None
        self.dirty = None

    def set_shots(self, shots):
        if shots == self.shots:
            return
        rect = self.renderer.shots_rect(shots, self.x(), self.y())
        area = rect if self.dirty is None else (self.dirty if rect is None else self.dirty.united(rect))
        self.shots, self.dirty = shots, rect
        if area is not None:
            self.update(area)
        if not self.isVisible():
            self.show()

    def paintEvent(self, e):
        p = QPainter(self)
        self.renderer.paint_shots(p, self.shots, self.x(), self.y())
        p.end()


class BubbleWindow(QWidget):
    """Speech bubble. Never takes clicks."""

    def __init__(self, renderer):
        super().__init__(None, BASE_FLAGS | W.WindowStaysOnTopHint | W.WindowTransparentForInput)
        _transparent(self)
        self.renderer = renderer
        self.text = None
        self.tail_x = 0

    def show_bubble(self, bubble, bounds):
        if bubble is None:
            if self.isVisible():
                self.hide()
            self.text = None
            return
        text, ax, ay = bubble
        if text != self.text:
            self.text = text
            self.setFixedSize(*self.renderer.bubble_size(text))
            self.update()
        w, h = self.width(), self.height()
        x = int(min(max(ax - w // 2, bounds.left()), bounds.right() + 1 - w))
        y = int(max(ay - h, bounds.top()))
        tail = ax - x
        if tail != self.tail_x:
            self.tail_x = tail
            self.update()
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)
        if not self.isVisible():
            self.show()

    def paintEvent(self, e):
        if self.text:
            p = QPainter(self)
            self.renderer.paint_bubble(p, self.text, self.width(), self.height(), self.tail_x)
            p.end()


class Roommate(QObject):
    def __init__(self, app, cfg, cfg_path):
        super().__init__()
        self.app, self.cfg, self.cfg_path = app, cfg, cfg_path
        self.S = cfg["scale"]
        self.bank = SpriteBank(self.S, cfg["colors"])
        self.renderer = Renderer(self.bank, self.S, cfg["bubble_font"])
        self.pet = Pet(cfg, self.S)
        self.pet.on_outfit = lambda outfit: self._save({"outfit": outfit})
        self.work_apps = {a.lower() for a in cfg["work_apps"]}
        self.manual_paused = False
        self.fs_paused = False
        self.using = None
        self.last = time.monotonic()
        self.was_dancing = False

        self.screen = self._pick_screen()
        on_top = cfg["furniture_on_top"]
        self.desk = FurnitureWindow(self, self.bank.get(("deskset",)), on_top)
        self.bed = FurnitureWindow(self, self.bank.get(("bed",)), on_top)
        self.closet = FurnitureWindow(self, self.bank.get(("closet", 0)), on_top)
        self.furniture = ((self.desk, "desk"), (self.bed, "bed"), (self.closet, "closet"))
        self.char = CharWindow(self)
        self.bubble = BubbleWindow(self.renderer)
        # created on demand, destroyed when done (no idle cost)
        self.partner = self.partner_bubble = self.overlay = None
        self._build_menu()

        self.media = MediaWatcher(cfg["music_check_seconds"]) if cfg["music_detection"] else None
        self.peak = AudioPeak() if cfg["audio_pulse"] else None

        self.anim = QTimer(self)
        self.anim.setInterval(int(1000 / cfg["fps"]))   # fps is capped at 10 in config.py
        self.anim.timeout.connect(self._tick)
        self.sys_timer = QTimer(self)
        self.sys_timer.setInterval(int(cfg["system_check_seconds"] * 1000))
        self.sys_timer.timeout.connect(self._check)
        self.hover = QTimer(self)
        self.hover.setInterval(100)
        self.hover.timeout.connect(self.char.update_hover)

        self._layout()
        self.screen.availableGeometryChanged.connect(lambda *_: self._layout())
        g = self.screen.availableGeometry()
        self.pet.spawn(g.center().x(), g.bottom())
        self.pet.greet(datetime.now().hour)
        psutil.cpu_percent(None)  # prime: later calls return usage since the previous call

        for win, _ in self.furniture:
            win.show()
        self.char.show()
        self._tick()
        if self.media:
            self.media.start()
        self.anim.start()
        self.sys_timer.start()
        self.hover.start()
        QTimer.singleShot(0, self._pin_furniture)
        QTimer.singleShot(500, self._check)

    # ------------------------------------------------------------ setup
    def _pick_screen(self):
        screens = QGuiApplication.screens()
        i = self.cfg["screen"]
        return screens[i] if i < len(screens) else QGuiApplication.primaryScreen()

    def _layout(self):
        g = self.screen.availableGeometry()
        for win, key in self.furniture:
            spec = self.cfg[key]
            corner = spec["corner"]
            w, h = win.width(), win.height()
            if "left" in corner:
                x = g.left() + spec["x"]
            elif "center" in corner:      # x shifts right of centre
                x = g.left() + (g.width() - w) // 2 + spec["x"]
            else:
                x = g.right() + 1 - w - spec["x"]
            y = g.top() + spec["y"] if "top" in corner else g.bottom() + 1 - h - spec["y"]
            win.move(x, y)
        # Bullet overlay: the work area minus one pixel row. A topmost window that
        # covers the whole monitor makes Windows think a fullscreen app is running
        # (taskbar, notifications, and our own fullscreen auto-pause would react).
        s = self.shot_area = g.adjusted(0, 0, 0, -1)
        self.pet.set_layout((g.left(), g.top(), g.right() + 1, g.bottom() + 1),
                            (s.left(), s.top(), s.right() + 1, s.bottom() + 1),
                            (self.desk.x(), self.desk.y()), (self.bed.x(), self.bed.y()),
                            (self.closet.x(), self.closet.y()))

    def _build_menu(self):
        self.icon_on = QIcon(QPixmap.fromImage(self.bank.icon_image("open")))
        self.icon_off = QIcon(QPixmap.fromImage(self.bank.icon_image("closed")))
        m = self.menu = QMenu()
        self.act_sleep = m.addAction("Sleep")
        self.act_sleep.triggered.connect(self._toggle_sleep)
        self.act_dance = QAction("Dance", m, checkable=True)
        self.act_dance.triggered.connect(self.pet.set_force_dance)
        m.addAction(self.act_dance)
        self.act_partner = QAction("Dance partner", m, checkable=True)
        self.act_partner.triggered.connect(self._set_partner)
        m.addAction(self.act_partner)
        m.addAction("Change outfit").triggered.connect(self.pet.request_closet)
        self.act_revenge = QAction("Revenge mode", m, checkable=True)
        self.act_revenge.triggered.connect(self._set_revenge)
        m.addAction(self.act_revenge)
        m.addSeparator()
        self.act_pause = m.addAction("Pause")
        self.act_pause.triggered.connect(self.toggle_pause)
        self.act_startup = QAction("Run at startup", m, checkable=True)
        self.act_startup.setChecked(winsys.startup_enabled())
        self.act_startup.triggered.connect(self._set_startup)
        m.addAction(self.act_startup)
        m.addAction("Open config file").triggered.connect(lambda: os.startfile(self.cfg_path))
        m.addSeparator()
        m.addAction("Quit").triggered.connect(self.quit)
        m.aboutToShow.connect(self._sync_menu)
        self.tray = QSystemTrayIcon(self.icon_on, self)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()
        self._sync_menu()

    def on_char_created(self):
        mods, vk = winsys.parse_hotkey(self.cfg["hotkey"])
        if not (vk and winsys.register_hotkey(self.char.hwnd, HOTKEY_ID, mods, vk)):
            self.tray.showMessage(
                APP_NAME, f"Couldn't register hotkey {self.cfg['hotkey']} (taken by another app?). "
                "Use the tray menu to pause.", QSystemTrayIcon.MessageIcon.Warning, 5000)

    # ----------------------------------------------------------- running
    @property
    def running(self):
        return not (self.manual_paused or self.fs_paused)

    def _tick(self):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        pos = QCursor.pos()
        self.pet.cursor = (pos.x(), pos.y())
        dancing = self.pet.mode == "dance"
        if self.peak:
            if dancing and not self.was_dancing:
                self.peak.reset()
            self.pet.peak = self.peak.get() if dancing else None
        self.was_dancing = dancing
        self.render(self.pet.tick(dt))

    def tick_now(self):
        """Render immediately with dt=0 and restart the frame timer (hit flash, drop)."""
        self.last = time.monotonic()
        self._tick()
        if self.running:
            self.anim.start()

    def render(self, frame):
        bounds = self.screen.geometry()
        self.char.show_frame(frame["origin"], frame["content"])
        self.bubble.show_bubble(frame["bubble"], bounds)
        if frame["using"] != self.using:
            self.using = frame["using"]
            self._sync_furniture()

        partner = frame["partner"]
        if partner is None:
            if self.partner:
                self._drop("partner", "partner_bubble")
        else:
            if self.partner is None:
                self.partner = PartnerWindow(self)
                self.partner_bubble = BubbleWindow(self.renderer)
            origin, content, bubble = partner
            self.partner.show_frame(origin, content)
            self.partner_bubble.show_bubble(bubble, bounds)

        shots = frame["shots"]
        if shots is None:
            if self.overlay:
                self._drop("overlay")
        else:
            if self.overlay is None:
                self.overlay = OverlayWindow(self.renderer, self.shot_area)
            self.overlay.set_shots(shots)

    def _drop(self, *names):
        """Destroy on-demand windows (partner, overlay) once they're done."""
        for name in names:
            win = getattr(self, name)
            if win is not None:
                win.hide()
                win.deleteLater()
                setattr(self, name, None)

    def _sync_furniture(self):
        visible = not self.fs_paused
        for win, name in self.furniture:
            want = visible and self.using != name  # hidden while the character draws it
            if win.isVisible() != want:
                win.setVisible(want)
                win.pin()

    def _pin_furniture(self):
        for win, _ in self.furniture:
            win.pin()

    def _check(self):
        """Every 2 s: z-order, fullscreen, idle, CPU, active app, music."""
        self._pin_furniture()
        if self.manual_paused:
            return
        try:
            proc, fullscreen = winsys.foreground_info(self.char.hwnd)
        except OSError:
            proc, fullscreen = "", False
        fs = self.cfg["pause_on_fullscreen"] and fullscreen
        if fs != self.fs_paused:
            self.fs_paused = fs
            self._sync_run()
        if fs:
            return
        music = bool(self.media and self.media.playing)
        self.pet.update_sensors(winsys.idle_seconds(), psutil.cpu_percent(None),
                                proc in self.work_apps, music)

    def toggle_pause(self):
        self.manual_paused = not self.manual_paused
        self._sync_run()
        if not self.manual_paused:
            QTimer.singleShot(0, self._check)

    def _sync_run(self):
        visible = not self.fs_paused   # hide everything over fullscreen apps
        self.char.setVisible(visible)
        if not visible:
            self.bubble.hide()
            for win in (self.partner, self.partner_bubble, self.overlay):
                if win is not None:
                    win.hide()   # shown again by the next render
        self._sync_furniture()
        if self.running and not self.anim.isActive():
            self.last = time.monotonic()
            self.anim.start()
        elif not self.running and self.anim.isActive():
            self.anim.stop()
        if visible:
            self.hover.start()
        else:
            self.hover.stop()
        if self.media:
            self.media.paused = not self.running
        self.char.paused = self.manual_paused
        self.char.update()
        self._sync_menu()

    def _sync_menu(self):
        hk = self.cfg["hotkey"]
        self.act_pause.setText(f"Resume\t{hk}" if self.manual_paused else f"Pause\t{hk}")
        pet = self.pet
        asleep = pet.mode == "sleep" or pet.force_sleep or (pet.mode == "walk" and pet.after == "sleep")
        self.act_sleep.setText("Wake up" if asleep else "Sleep")
        self.act_dance.setChecked(pet.force_dance)
        self.act_partner.setChecked(pet.partner_on)
        self.act_revenge.setChecked(pet.revenge_on)
        self.tray.setIcon(self.icon_on if self.running else self.icon_off)
        state = "paused" if self.manual_paused else "auto-paused (fullscreen)" if self.fs_paused else "running"
        self.tray.setToolTip(f"{APP_NAME} - {state}")

    def _toggle_sleep(self):
        pet = self.pet
        asleep = pet.mode == "sleep" or pet.force_sleep or (pet.mode == "walk" and pet.after == "sleep")
        pet.set_force_sleep(not asleep)

    def _set_partner(self, on):
        self.pet.set_partner(on)
        self._save({"dance_partner": on})

    def _set_revenge(self, on):
        self.pet.set_revenge(on)
        self._save({"revenge_mode": on})

    def _save(self, updates):
        self.cfg.update(updates)
        if not config.save(self.cfg_path, updates):
            self.tray.showMessage(APP_NAME, "Couldn't save to config.json (is it valid JSON?).",
                                  QSystemTrayIcon.MessageIcon.Warning, 4000)

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggle_pause()

    def _set_startup(self, checked):
        try:
            winsys.set_startup(checked)
        except Exception as ex:  # noqa: BLE001 - show any failure to the user
            self.tray.showMessage(APP_NAME, f"Couldn't update the startup shortcut: {ex}",
                                  QSystemTrayIcon.MessageIcon.Warning, 5000)
        self.act_startup.setChecked(winsys.startup_enabled())

    def quit(self):
        if self.char.hwnd:
            winsys.unregister_hotkey(self.char.hwnd, HOTKEY_ID)
        if self.media:
            self.media.stop()
        for t in (self.anim, self.sys_timer, self.hover):
            t.stop()
        self.tray.hide()
        self.app.quit()


def export_icon(path):
    app = QGuiApplication(sys.argv)  # noqa: F841 - image plugins need an app
    ok = SpriteBank(1).icon_image("open", 64).save(path)
    print(("wrote " if ok else "FAILED to write ") + path)
    return 0 if ok else 1


def diagnose(path):
    """Write what the sensors see to a text file (the exe has no console)."""
    app = QGuiApplication(sys.argv)  # noqa: F841 - initialises COM for pycaw
    watcher = MediaWatcher(1)
    watcher.start()
    for _ in range(50):
        if watcher.available is not None:
            break
        time.sleep(0.1)
    time.sleep(0.3)
    proc, fullscreen = winsys.foreground_info(0)
    lines = [
        f"media sessions available: {watcher.available}",
        f"music playing: {watcher.playing}",
        f"audio peak: {AudioPeak().get()}",
        f"foreground app: {proc}  fullscreen: {fullscreen}",
        f"idle seconds: {winsys.idle_seconds():.1f}",
        f"cpu %: {psutil.cpu_percent(0.5)}",
        f"startup shortcut: {winsys.startup_enabled()} ({winsys.shortcut_path()})",
    ]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    watcher.stop()
    return 0


def main():
    if "--export-icon" in sys.argv:
        i = sys.argv.index("--export-icon")
        return export_icon(sys.argv[i + 1] if i + 1 < len(sys.argv) else "icon.ico")
    if "--diag" in sys.argv:
        i = sys.argv.index("--diag")
        return diagnose(sys.argv[i + 1] if i + 1 < len(sys.argv) else "diag.txt")

    mutex = winsys.single_instance("Local\\PixelRoommate.SingleInstance")
    if mutex is None:
        return 0  # already running
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PixelRoommate")

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    cfg, cfg_path, err = config.load()
    roommate = Roommate(app, cfg, cfg_path)
    if err:
        roommate.tray.showMessage(APP_NAME, f"config.json has a problem ({err}). Using defaults.",
                                  QSystemTrayIcon.MessageIcon.Warning, 6000)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
