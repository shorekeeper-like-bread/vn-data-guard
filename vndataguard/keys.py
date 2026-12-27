"""Khóa HMAC tạo riêng trên máy này, được Windows DPAPI mã hóa trước khi ghi ra đĩa."""
import ctypes
import hashlib
import hmac
import secrets
from ctypes import wintypes


def fingerprint(key, value):
    """Dấu vân tay để so trùng. Hash thường không đủ: chỉ có vài trăm tỷ số CCCD, máy tính cá nhân dò hết được."""
    return hmac.new(key, value.encode('utf-8', 'surrogatepass'), hashlib.sha256).hexdigest()[:32]


class _Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_char))]


def _dpapi(ham, data):
    """Chỉ đúng tài khoản Windows này trên đúng máy này mở lại được."""
    vao, ra = _Blob(len(data), ctypes.create_string_buffer(data, len(data))), _Blob()
    khong_hoi = 1  # CRYPTPROTECT_UI_FORBIDDEN
    if not getattr(ctypes.windll.crypt32, ham)(ctypes.byref(vao), None, None, None, None, khong_hoi, ctypes.byref(ra)):
        raise OSError('DPAPI')
    try:
        return ctypes.string_at(ra.data, ra.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ra.data)


def protect(data):
    return _dpapi('CryptProtectData', data)


def unprotect(data):
    return _dpapi('CryptUnprotectData', data)


def load(folder):
    """(khóa, đã mất khóa cũ). Mất khóa cũ khi thư mục dữ liệu được chép từ máy hoặc tài khoản khác."""
    p, mat = folder / 'hmac.key', False
    if p.exists():
        try:
            return unprotect(p.read_bytes()), False
        except OSError:
            mat = True
            p.replace(folder / 'hmac.key.old')
    key = secrets.token_bytes(32)
    p.write_bytes(protect(key))
    return key, mat
