"""Chế độ cửa sổ riêng của bản .exe. Máy thiếu WebView2 thì vẫn dùng được bằng trình duyệt."""
import ctypes
import webbrowser

from .scanner import log_error

TEN = 'VN Data Guard'
user32 = ctypes.WinDLL('user32')
user32.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
user32.IsIconic.argtypes = user32.IsWindowVisible.argtypes = user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]


def bao(chu, kieu=0x40, hwnd=None):
    """Hộp thông báo của Windows, trả về mã nút đã bấm."""
    return user32.MessageBoxW(hwnd, chu, TEN, kieu)


def len_truoc(hwnd):
    """Hiện lại cửa sổ đang có. False: cửa sổ đó đã đóng."""
    if not user32.IsWindowVisible(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    return True


def cho_dong(quet, hwnd=None):
    """Hỏi lại nếu đang quét. False: người dùng muốn quét tiếp."""
    if quet and quet.running:
        if bao('Đang quét. Đóng phần mềm sẽ dừng lần quét này, kết quả của phần đã quét được giữ lại.\n\nBạn vẫn muốn đóng?', 0x134, hwnd) != 6:  # Có/Không, mặc định Không
            return False
        quet.cancel()
        quet.luong.join(5)
    return True


def chay(link, state, da_mo):
    """Mở cửa sổ và giữ đến khi người dùng đóng. da_mo(hwnd) được gọi khi cửa sổ đã hiện, hwnd = 0 nếu phải dùng trình duyệt."""
    try:
        from .khung import CuaSo  # máy thiếu .NET Framework hoặc WebView2 thì lỗi ở đây
        state.cua_so = CuaSo(link, state, da_mo)
        if state.cua_so.chay():
            return
    except Exception as e:
        log_error(e)
    state.cua_so = None
    da_mo(0)
    webbrowser.open(link)
    while True:
        bao('Máy này không mở được cửa sổ riêng (thiếu Microsoft Edge WebView2), nên phần mềm chạy trong trình duyệt.\n\nCứ để hộp thoại này mở. Dùng xong thì bấm OK để tắt phần mềm.')
        if cho_dong(state.scan):
            return
