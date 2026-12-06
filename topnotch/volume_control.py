from __future__ import annotations

import ctypes
import uuid
from typing import Optional, Tuple


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(s: str) -> GUID:
    u = uuid.UUID(s)
    return GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))


CLSID_MMDeviceEnumerator = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_IMMDeviceEnumerator = _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_IAudioEndpointVolume = _guid("5CDF2C82-841E-4546-9722-0CF74078229A")


def _vtable_func(ptr: ctypes.c_void_p, index: int, restype, *argtypes):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    func_ptr = vtable[index]
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(func_ptr)


class WindowsVolumeControl:
    """Pure-ctypes Windows CoreAudio master volume & mute controller."""

    def __init__(self) -> None:
        self._ole32 = ctypes.windll.ole32
        self._ole32.CoInitialize(None)
        self._endpoint = self._get_endpoint()

    def _get_endpoint(self) -> Optional[ctypes.c_void_p]:
        try:
            enumerator = ctypes.c_void_p()
            hr = self._ole32.CoCreateInstance(
                ctypes.byref(CLSID_MMDeviceEnumerator),
                None,
                1,
                ctypes.byref(IID_IMMDeviceEnumerator),
                ctypes.byref(enumerator),
            )
            if hr != 0 or not enumerator.value:
                return None

            get_default = _vtable_func(
                enumerator, 4, ctypes.HRESULT, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
            )
            device = ctypes.c_void_p()
            hr = get_default(enumerator, 0, 1, ctypes.byref(device))
            _vtable_func(enumerator, 2, ctypes.c_ulong)(enumerator)
            if hr != 0 or not device.value:
                return None

            activate = _vtable_func(
                device,
                3,
                ctypes.HRESULT,
                ctypes.POINTER(GUID),
                ctypes.c_uint32,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
            )
            endpoint = ctypes.c_void_p()
            hr = activate(device, ctypes.byref(IID_IAudioEndpointVolume), 1, None, ctypes.byref(endpoint))
            _vtable_func(device, 2, ctypes.c_ulong)(device)
            if hr != 0 or not endpoint.value:
                return None
            return endpoint
        except Exception:
            return None

    def get_state(self) -> Tuple[int, bool]:
        if not self._endpoint:
            self._endpoint = self._get_endpoint()
        if not self._endpoint:
            return 50, False
        try:
            level = ctypes.c_float()
            get_vol = _vtable_func(self._endpoint, 9, ctypes.HRESULT, ctypes.POINTER(ctypes.c_float))
            get_vol(self._endpoint, ctypes.byref(level))

            muted = ctypes.c_int()
            get_mute = _vtable_func(self._endpoint, 15, ctypes.HRESULT, ctypes.POINTER(ctypes.c_int))
            get_mute(self._endpoint, ctypes.byref(muted))

            return max(0, min(100, int(round(level.value * 100)))), bool(muted.value)
        except Exception:
            return 50, False

    def set_volume(self, percent: int) -> None:
        if not self._endpoint:
            self._endpoint = self._get_endpoint()
        if not self._endpoint:
            return
        try:
            scalar = max(0.0, min(1.0, percent / 100.0))
            set_vol = _vtable_func(
                self._endpoint, 7, ctypes.HRESULT, ctypes.c_float, ctypes.POINTER(GUID)
            )
            set_vol(self._endpoint, scalar, None)
        except Exception:
            pass

    def set_mute(self, muted: bool) -> None:
        if not self._endpoint:
            self._endpoint = self._get_endpoint()
        if not self._endpoint:
            return
        try:
            fn = _vtable_func(self._endpoint, 14, ctypes.HRESULT, ctypes.c_int, ctypes.POINTER(GUID))
            fn(self._endpoint, 1 if muted else 0, None)
        except Exception:
            pass
