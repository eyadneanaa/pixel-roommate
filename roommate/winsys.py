"""Windows helpers via ctypes (no pywin32 needed)."""
import ctypes
import os
import subprocess
import sys
from ctypes import wintypes

import psutil

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32")

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
HWND_BOTTOM = wintypes.HWND(1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
MONITOR_DEFAULTTONEAREST = 2
CSIDL_STARTUP = 7
ERROR_ALREADY_EXISTS = 183
# SHQueryUserNotificationState: not present (locked/screensaver), busy
# (fullscreen app), D3D fullscreen, presentation mode
QUNS_HIDDEN = (1, 2, 3, 4)
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _sig(fn, args, res):
    fn.argtypes, fn.restype = args, res


_sig(user32.GetLastInputInfo, [ctypes.POINTER(LASTINPUTINFO)], wintypes.BOOL)
_sig(kernel32.GetTickCount, [], wintypes.DWORD)
_sig(user32.GetForegroundWindow, [], wintypes.HWND)
_sig(user32.GetWindowThreadProcessId, [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD)
_sig(user32.GetClassNameW, [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
_sig(user32.GetWindowRect, [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL)
_sig(user32.IsZoomed, [wintypes.HWND], wintypes.BOOL)
_sig(user32.MonitorFromWindow, [wintypes.HWND, wintypes.DWORD], wintypes.HMONITOR)
_sig(user32.GetMonitorInfoW, [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)], wintypes.BOOL)
_sig(user32.SetWindowPos, [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                           ctypes.c_int, ctypes.c_int, wintypes.UINT], wintypes.BOOL)
_sig(user32.RegisterHotKey, [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT], wintypes.BOOL)
_sig(user32.UnregisterHotKey, [wintypes.HWND, ctypes.c_int], wintypes.BOOL)
_sig(shell32.SHGetFolderPathW, [wintypes.HWND, ctypes.c_int, wintypes.HANDLE, wintypes.DWORD,
                                wintypes.LPWSTR], ctypes.c_long)
_sig(shell32.SHQueryUserNotificationState, [ctypes.POINTER(ctypes.c_int)], ctypes.c_long)
_sig(kernel32.CreateMutexW, [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE)


# ------------------------------------------------------------------ input
def idle_seconds():
    """Seconds since the last mouse/keyboard input anywhere on the system."""
    lii = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


# ------------------------------------------------------- foreground window
def _process_name(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except (psutil.Error, ValueError):
        return ""


def _is_fullscreen(hwnd, own_hwnd):
    if not hwnd or hwnd == own_hwnd:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():   # never pause because of our own windows
        return False
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, buf, 64)
    if buf.value in SHELL_CLASSES:
        return False
    state = ctypes.c_int(0)
    if shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value in QUNS_HIDDEN:
        return True
    if user32.IsZoomed(hwnd):  # maximized windows are not fullscreen
        return False
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return False
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not mon or not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def foreground_info(own_hwnd):
    """(lowercase process name of the active window, is it fullscreen?)"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", False
    return _process_name(hwnd), _is_fullscreen(hwnd, own_hwnd)


# ----------------------------------------------------------------- window
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT, WS_EX_LAYERED = 0x20, 0x80000
_sig(user32.GetWindowLongPtrW, [wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t)
_sig(user32.SetWindowLongPtrW, [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t)


def set_click_through(hwnd, on):
    """Toggle WS_EX_TRANSPARENT: when on, every click goes to what's underneath."""
    if not hwnd:
        return
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    new = (style | WS_EX_TRANSPARENT | WS_EX_LAYERED) if on else (style & ~WS_EX_TRANSPARENT)
    if new != style:
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new)


def pin_bottom(hwnd):
    if hwnd:
        user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)


def parse_hotkey(text):
    """'Ctrl+Alt+P' -> (modifiers, virtual key). vk is 0 if unparseable."""
    mods, vk = MOD_NOREPEAT, 0
    for part in (p.strip().lower() for p in text.split("+")):
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in ("win", "windows"):
            mods |= MOD_WIN
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x6F + int(part[1:])
        else:
            return mods, 0
    return mods, vk


def register_hotkey(hwnd, hotkey_id, mods, vk):
    return bool(user32.RegisterHotKey(hwnd, hotkey_id, mods, vk))


def unregister_hotkey(hwnd, hotkey_id):
    user32.UnregisterHotKey(hwnd, hotkey_id)


def single_instance(name):
    """Returns a mutex handle, or None if another instance is already running."""
    handle = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return None
    return handle


# ---------------------------------------------------------------- startup
def startup_folder():
    buf = ctypes.create_unicode_buffer(260)
    if shell32.SHGetFolderPathW(None, CSIDL_STARTUP, None, 0, buf) == 0 and buf.value:
        return buf.value
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")


def shortcut_path():
    return os.path.join(startup_folder(), "Pixel Roommate.lnk")


def startup_enabled():
    return os.path.exists(shortcut_path())


def _launch_command():
    if getattr(sys, "frozen", False):
        return sys.executable, "", os.path.dirname(sys.executable)
    script = os.path.abspath(sys.argv[0])
    exe = sys.executable
    pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pythonw):
        exe = pythonw  # no console window at login
    return exe, f'"{script}"', os.path.dirname(script)


def set_startup(enabled):
    """Create or delete the shortcut in shell:startup."""
    path = shortcut_path()
    if not enabled:
        if os.path.exists(path):
            os.remove(path)
        return
    target, args, workdir = _launch_command()
    # Paths go through environment variables, so no quoting issues.
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:PR_LNK);"
          "$s.TargetPath=$env:PR_TARGET;$s.Arguments=$env:PR_ARGS;"
          "$s.WorkingDirectory=$env:PR_WD;$s.Description='Pixel Roommate';$s.Save()")
    env = dict(os.environ, PR_LNK=path, PR_TARGET=target, PR_ARGS=args, PR_WD=workdir)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
        env=env, check=True, timeout=30, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW)
    if not os.path.exists(path):
        raise RuntimeError("shortcut was not created")
