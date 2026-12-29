"""A private AI server on the CPU, for when the game takes the whole GPU.

Uses the llama-server.exe that ships with Ollama and a model Ollama already
downloaded. Private, because any other program using Ollama with other settings
makes it unload and reload our model between replies. It closes with the app."""
import ctypes
import json
import os
import socket
import subprocess
import time
from ctypes import wintypes

import requests

OLLAMA_LIB = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "lib", "ollama")


def model_file(model):
    """Path of the model file Ollama downloaded for e.g. 'qwen3:4b-instruct'."""
    root = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
    name, _, tag = model.partition(":")
    path = os.path.join(root, "manifests", "registry.ollama.ai", "library", name, tag or "latest")
    with open(path, encoding="utf-8") as f:
        for layer in json.load(f)["layers"]:
            if layer["mediaType"].endswith("image.model"):
                return os.path.join(root, "blobs", layer["digest"].replace(":", "-"))
    raise FileNotFoundError("no model file in %s" % path)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Basic(ctypes.Structure):
    _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("Io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]


class _Throttle(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    return k


def core_mask(text):
    """'0-11,16' -> bit mask; blank -> 0 (any core)."""
    mask = 0
    for part in filter(None, (x.strip() for x in text.split(","))):
        a, _, b = part.partition("-")
        for i in range(int(a), int(b or a) + 1):
            mask |= 1 << i
    return mask


def full_speed(handle=None):
    """Keep Windows from treating us as a background app (slow cores, low clocks)
    while the game has the focus."""
    k = _kernel32()
    t = _Throttle(1, 1, 0)
    return bool(k.SetProcessInformation(handle or k.GetCurrentProcess(), 4, ctypes.byref(t), ctypes.sizeof(t)))


class Server:
    def __init__(self, model, threads, slots, ctx, log, log_path, cores=0, priority=0x8000):
        exe = os.path.join(OLLAMA_LIB, "llama-server.exe")
        if not os.path.isfile(exe):
            raise FileNotFoundError("llama-server.exe not found in " + OLLAMA_LIB)
        self.url = "http://127.0.0.1:%d" % free_port()
        cmd = [exe, "--model", model_file(model), "--host", "127.0.0.1", "--port", self.url.rsplit(":", 1)[1],
               "--no-webui", "--offline", "-dev", "none", "-ngl", "0",
               "-t", str(threads), "-tb", str(threads * 2), "-np", str(slots), "-c", str(ctx * slots),
               "--no-kv-unified", "--jinja", "--reasoning-budget", "0"]
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="-1")
        self.logfile = open(log_path, "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(cmd, stdout=self.logfile, stderr=subprocess.STDOUT, cwd=OLLAMA_LIB, env=env,
                                     stdin=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW | priority)
        h = int(self.proc._handle)
        # the server must never outlive the app, even if its window is just closed
        k = _kernel32()
        self.job = k.CreateJobObjectW(None, None)
        info = _Extended()
        info.Basic.LimitFlags = 0x2000                       # KILL_ON_JOB_CLOSE
        if not (k.SetInformationJobObject(self.job, 9, ctypes.byref(info), ctypes.sizeof(info))
                and k.AssignProcessToJobObject(self.job, h)):
            log("could not tie the AI server to this app (error %d)" % ctypes.get_last_error())
        full_speed(h)
        if cores:                                            # bit mask of logical processors
            k.SetProcessAffinityMask(h, cores)
        t0 = time.time()
        while time.time() - t0 < 120:
            if self.proc.poll() is not None:
                raise RuntimeError("the AI server stopped - see %s" % log_path)
            try:
                if requests.get(self.url + "/health", timeout=2).status_code == 200:
                    log("AI server ready: %s on the CPU, %d threads (%.1fs)" % (model, threads, time.time() - t0))
                    return
            except requests.RequestException:
                pass
            time.sleep(0.2)
        self.stop()
        raise RuntimeError("the AI server did not start - see %s" % log_path)

    def stop(self):
        self.proc.kill()
        self.proc.wait()
