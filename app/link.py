"""The line to SpaceEngine: sends it commands and reads its memory (read-only).

Commands: SpaceEngine runs a .se script when a second copy of it is started with
one; it hands the file name over with a WM_COPYDATA window message. We send the
same message, so nothing is injected or changed in the program."""
import ctypes
import os
import struct
from ctypes import wintypes

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32.OpenProcess.restype = wintypes.HANDLE
k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
psapi.EnumProcesses.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
psapi.EnumProcessModules.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                           ctypes.POINTER(wintypes.DWORD)]
u32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p, wintypes.UINT,
                                    wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
u32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


class CopyData(ctypes.Structure):
    _fields_ = [("dwData", ctypes.c_size_t), ("cbData", wintypes.DWORD), ("lpData", ctypes.c_void_p)]


def find_process(exe):
    """(pid, handle, path) of the running program, or None."""
    pids, got = (wintypes.DWORD * 4096)(), wintypes.DWORD()
    psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(got))
    for pid in pids[:got.value // 4]:
        h = k32.OpenProcess(0x0410, False, pid)            # read memory + query
        if not h:
            continue
        buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) and \
                os.path.basename(buf.value).lower() == exe.lower():
            return pid, h, buf.value
        k32.CloseHandle(h)
    return None


class Process:
    def __init__(self, exe="SpaceEngine.exe"):
        found = find_process(exe)
        if not found:
            raise ProcessLookupError(exe)
        self.pid, self.handle, self.path = found
        mods, need = (ctypes.c_void_p * 8)(), wintypes.DWORD()
        if not psapi.EnumProcessModules(self.handle, mods, ctypes.sizeof(mods), ctypes.byref(need)):
            self.close()
            raise ProcessLookupError("still starting")
        self.base = mods[0]

    def close(self):
        if self.handle:
            k32.CloseHandle(self.handle)
            self.handle = None

    def alive(self):
        code = wintypes.DWORD()
        return bool(self.handle and k32.GetExitCodeProcess(self.handle, ctypes.byref(code)) and code.value == 259)

    def read(self, addr, n):
        """bytes, or None when the address is not readable."""
        if not addr or addr < 0x10000 or addr > 0x7FFFFFFFFFFF:
            return None
        buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.handle, addr, buf, n, ctypes.byref(got)) or got.value != n:
            return None
        return buf.raw

    def get(self, fmt, addr):
        b = self.read(addr, struct.calcsize("<" + fmt))
        if b is None:
            return None
        v = struct.unpack("<" + fmt, b)
        return v[0] if len(v) == 1 else v

    def string(self, addr, wide=False):
        """An MSVC std::string / std::wstring."""
        b = self.read(addr, 32)
        if b is None:
            return None
        size, cap = struct.unpack_from("<QQ", b, 16)
        w = 2 if wide else 1
        if size > 4096 or cap < size or cap > 1 << 20:
            return None
        if cap < 16 // w:
            raw = b[:size * w]
        else:
            raw = self.read(struct.unpack_from("<Q", b)[0], size * w) if size else b""
        return None if raw is None else raw.decode("utf-16-le" if wide else "utf-8", "replace")

    def windows(self):
        out = []

        def each(hwnd, _):
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == self.pid and u32.IsWindowVisible(hwnd):
                out.append(hwnd)
            return True
        u32.EnumWindows(ENUM(each), 0)
        return out

    def send(self, text):
        """Hand over a .se file (or se:// address) like a second copy of SpaceEngine does."""
        ok = False
        buf = ctypes.create_unicode_buffer(text)
        cd = CopyData(1, ctypes.sizeof(buf), ctypes.cast(buf, ctypes.c_void_p))
        for w in self.windows():
            res = ctypes.c_size_t()
            ok = bool(u32.SendMessageTimeoutW(w, 0x4A, 0, ctypes.byref(cd), 2, 2000, ctypes.byref(res))) or ok
        return ok
