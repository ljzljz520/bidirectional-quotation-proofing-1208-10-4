"""ctypes bridge to the compiled bidi core, with pure-Python fallback.

If libbidinative.so is present (build via build_native.sh) the hot
paragraph functions run in C; otherwise the implementations in bidi.py
are used.  Both paths are kept semantically identical and cross-checked
by the test suite.
"""

import ctypes
import os

from .. import bidi as _py

_LIB = None
try:
    _path = os.path.join(os.path.dirname(__file__), "libbidinative.so")
    if os.path.exists(_path):
        _LIB = ctypes.CDLL(_path)
        _LIB.bidi_resolve.argtypes = [
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        _LIB.bidi_resolve.restype = None
        _LIB.bidi_reorder.argtypes = [
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        _LIB.bidi_reorder.restype = ctypes.c_int
        _LIB.bidi_base_direction.argtypes = [
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.c_int]
        _LIB.bidi_base_direction.restype = ctypes.c_int
except OSError:
    _LIB = None


def native_available() -> bool:
    return _LIB is not None


def _to_carray(values):
    n = len(values)
    arr = (ctypes.c_int * n)(*values)
    return arr, n


def base_direction(text, types):
    if _LIB is None:
        return _py.base_direction(text, types)
    cps, n = _to_carray([ord(ch) for ch in text])
    tarr, _ = _to_carray(types)
    return int(_LIB.bidi_base_direction(cps, tarr, n))


def explicit_then_resolve(text, raw_types, base):
    """Mirror bidi.resolve_levels but run the whole pipeline in C."""
    if _LIB is None:
        levels, types = _py.explicit_levels(text, base, raw_types)
        # reuse the python remainder by calling its internal resolve body
        return _py._resolve_from_explicit(text, levels, types, base)
    cps, n = _to_carray([ord(ch) for ch in text])
    in_types, _ = _to_carray(raw_types)
    lv_buf = (ctypes.c_int * n)()
    ty_buf = (ctypes.c_int * n)()
    _LIB.bidi_resolve(cps, in_types, n, base, lv_buf, ty_buf)
    return list(lv_buf), list(ty_buf)


def reorder(levels, types, lo, hi):
    if _LIB is None:
        return _py.reorder(levels, types, lo, hi)
    n = len(levels)
    lv_arr, _ = _to_carray(levels)
    ty_arr, _ = _to_carray(types)
    work = (ctypes.c_int * n)()
    out = (ctypes.c_int * n)()
    count = _LIB.bidi_reorder(lv_arr, ty_arr, lo, hi, work, out)
    return [out[k] for k in range(count)]
