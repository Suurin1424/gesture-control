"""Profile gestow zalezne od aktywnego okna (Windows).

Kazdy profil ma wlasne przypisania gestow do klawiszy oraz reguly, kiedy jest aktywny:
nazwy programow (np. POWERPNT.EXE) albo fragmenty tytulu okna (np. "Prezentacje Google").
"""
import ctypes
import sys
from pathlib import Path
from typing import NamedTuple

DEFAULT_PROFILE = "Domyślny"


class WindowInfo(NamedTuple):
    pid: int
    exe: str    # nazwa pliku programu, np. POWERPNT.EXE ("" gdy brak dostepu)
    title: str  # tytul okna


if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.restype = ctypes.c_int
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                     wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    def get_foreground_window() -> WindowInfo | None:
        """Informacje o oknie, ktore ma teraz fokus (do niego pynput wysyla klawisze)."""
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return None

        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

        length = _user32.GetWindowTextLengthW(hwnd)
        title = ctypes.create_unicode_buffer(length + 1)
        _user32.GetWindowTextW(hwnd, title, length + 1)

        exe = ""
        handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if handle:  # moze sie nie udac np. dla programow uruchomionych jako administrator
            try:
                size = wintypes.DWORD(1024)
                path = ctypes.create_unicode_buffer(size.value)
                if _kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
                    exe = Path(path.value).name
            finally:
                _kernel32.CloseHandle(handle)
        return WindowInfo(pid.value, exe, title.value)
else:
    def get_foreground_window() -> WindowInfo | None:
        return None  # poza Windows zawsze profil domyslny


def load_profiles(config: dict) -> tuple[dict, str]:
    """Zwraca (profile, nazwa profilu domyslnego). Obsluguje tez stary format z samym "mappings"."""
    if "profiles" in config:
        profiles = config["profiles"]
        default = config.get("default_profile") or next(iter(profiles))
    else:
        profiles = {DEFAULT_PROFILE: {"processes": [], "titles": [],
                                      "mappings": dict(config.get("mappings", {}))}}
        default = DEFAULT_PROFILE
    for profile in profiles.values():
        profile.setdefault("processes", [])
        profile.setdefault("titles", [])
        profile.setdefault("mappings", {})
    return profiles, default


def match_profile(profiles: dict, default: str, window: WindowInfo) -> str:
    """Pierwszy profil, ktorego regula pasuje do okna; w przeciwnym razie profil domyslny."""
    exe = window.exe.casefold()
    title = window.title.casefold()
    for name, profile in profiles.items():
        if exe and exe in (p.casefold() for p in profile["processes"]):
            return name
        if any(t and t.casefold() in title for t in profile["titles"]):
            return name
    return default


class ProfileSelector:
    """Co interval_s sprawdza aktywne okno i wybiera profil.

    Okna wlasnego programu (podglad kamery, okno startowe) sa pomijane - wtedy
    zostaje poprzedni profil, bo klikniecie w podglad nie zmienia sterowanej aplikacji.
    """

    def __init__(self, profiles: dict, default: str, ignore_pids: set[int], interval_s: float = 0.5):
        self.profiles = profiles
        self.default = default
        self.ignore_pids = ignore_pids
        self.interval_s = interval_s
        self.active = default
        self._last_check = float("-inf")

    def update(self, t: float) -> str:
        if t - self._last_check >= self.interval_s:
            self._last_check = t
            window = get_foreground_window()
            if window is not None and window.pid not in self.ignore_pids:
                self.active = match_profile(self.profiles, self.default, window)
        return self.active
