"""Bound browser starts on the Windows office PC."""

import ctypes
import sys


def available_mb():
    if sys.platform != "win32":
        return None

    class Memory(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_uint32),
            ("load", ctypes.c_uint32),
            ("total", ctypes.c_uint64),
            ("available", ctypes.c_uint64),
            ("remaining", ctypes.c_uint64 * 5),
        ]

    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        raise OSError("Windows memory status unavailable")
    return memory.available // (1024 * 1024)


def check_memory():
    free = available_mb()
    if free is not None and free < 1536:
        raise MemoryError(f"Browser deferred with {free} MB available")


def close_browser(pw, ctx):
    try:
        if ctx:
            ctx.close()
    finally:
        if pw:
            pw.stop()
