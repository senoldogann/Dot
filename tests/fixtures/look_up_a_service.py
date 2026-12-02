"""Looks the mach service named by the first argument up and prints what macOS answered (0: found, 1100: refused by a
sandbox profile), asking the service for nothing (item 2364: CoreDevice's services, no device is reached)."""

import ctypes
import sys

lib = ctypes.CDLL(None)
lookup = lib.bootstrap_look_up
lookup.argtypes = [ctypes.c_uint, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint)]
lookup.restype = ctypes.c_int
port = ctypes.c_uint(0)
bootstrap = ctypes.c_uint.in_dll(lib, "bootstrap_port")
print(lookup(bootstrap.value, sys.argv[1].encode(), ctypes.byref(port)))
