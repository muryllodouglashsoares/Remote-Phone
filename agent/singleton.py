"""Instância única: um mutex nomeado impede abrir o Phone Remote duas vezes."""
import ctypes
import sys

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Local\\PhoneRemoteAgent"


class SingleInstance:
    def __init__(self):
        self._handle = None

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        self._handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(ctypes.c_void_p(self._handle))
            self._handle = None
            return False
        return True

    def release(self) -> None:
        if self._handle and sys.platform == "win32":
            ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(self._handle))
            self._handle = None
