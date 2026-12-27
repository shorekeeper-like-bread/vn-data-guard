"""Cửa sổ dùng khung WebView2 có sẵn trong Windows, bị chặn mọi kết nối ra ngoài máy.

Nạp được file này nghĩa là máy có đủ .NET Framework và WebView2.
"""
import os
import shutil
import time
from pathlib import Path

os.environ['PYTHONNET_RUNTIME'] = 'netfx'  # .NET Framework có sẵn trong mọi Windows 10 và 11

import webview  # noqa: E402
from webview.platforms import edgechromium  # noqa: E402

from Microsoft.Web.WebView2.Core import CoreWebView2Environment, CoreWebView2EnvironmentOptions  # noqa: E402
from System import Action, Environment  # noqa: E402
from System.Drawing import Size  # noqa: E402
from System.Threading.Tasks import Task, TaskScheduler  # noqa: E402

from .config import DATA  # noqa: E402
from .cua_so import TEN, cho_dong  # noqa: E402
from .scanner import log_error  # noqa: E402

CoreWebView2Environment.GetAvailableBrowserVersionString()  # báo lỗi nếu máy thiếu WebView2
from webview.platforms import winforms  # noqa: E402

if not winforms.is_chromium:
    raise ImportError('pywebview không nhận ra WebView2')  # để nguyên thì nó mở bằng Internet Explorer

# Để nguyên thì khung gọi máy chủ của Microsoft ngay khi mở (đo ngày 24/12/2026: config.edge.skype.com). Các cờ này đẩy mọi địa chỉ khác
# 127.0.0.1 vào một proxy không tồn tại. Microsoft có thể đổi cờ bất cứ lúc nào nên tests/test_cua_so.py đo lại bằng nhật ký mạng.
CHAN_MANG = ('--proxy-server=http://127.0.0.1:9 --host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE 127.0.0.1" --disable-background-networking '
             '--disable-component-update --disable-domain-reliability --no-pings')


class _Khung(edgechromium.WebView2):
    """pywebview không cho đặt cờ, nên tự tạo môi trường rồi mới gắn vào khung."""
    hong = dang_dong = False

    def EnsureCoreWebView2Async(self, _):
        self.CreationProperties.AdditionalBrowserArguments = CHAN_MANG  # phòng khi khung tự khởi tạo mà không qua các bước dưới
        chon = CoreWebView2EnvironmentOptions(CHAN_MANG, 'vi')
        chon.IsCustomCrashReportingEnabled = True  # khung gặp lỗi thì không gửi file lỗi về Microsoft
        self.CoreWebView2InitializationCompleted += self._san_sang
        CoreWebView2Environment.CreateAsync(None, self.CreationProperties.UserDataFolder, chon).ContinueWith(
            Action[Task[CoreWebView2Environment]](self._gan), TaskScheduler.FromCurrentSynchronizationContext())

    def _gan(self, viec):
        try:
            rieng = viec.Result.CreateCoreWebView2ControllerOptions()
            rieng.IsInPrivateModeEnabled = True
            super().EnsureCoreWebView2Async(viec.Result, rieng)
        except Exception as e:
            self._bo(e)

    def _san_sang(self, khung, ket_qua):
        if not ket_qua.IsSuccess:
            return self._bo(ket_qua.InitializationException)
        khung.AllowExternalDrop = False  # thả một file vào cửa sổ sẽ mở file đó đè lên giao diện
        khung.CoreWebView2.Settings.IsReputationCheckingRequired = False  # SmartScreen gửi địa chỉ trang về Microsoft

    def _bo(self, loi):
        """Đóng cửa sổ trống; cua_so.chay sẽ chuyển sang trình duyệt."""
        if _Khung.dang_dong:  # người dùng đóng khi khung chưa mở xong, không phải khung hỏng
            return
        log_error(loi)
        _Khung.hong = True
        self.FindForm().Close()


edgechromium.WebView2 = _Khung


class CuaSo:
    """Cửa sổ và những hộp thoại của Windows mà web.py cần."""

    def __init__(self, link, state, da_mo):
        self.w = webview.create_window(TEN, link, width=1240, height=820, min_size=(720, 500), background_color='#F5F7F9', text_select=True)
        self.w.events.before_show += self._vua_man_hinh
        self.w.events.shown += lambda: da_mo(self._hwnd())
        self.w.events.closing += lambda: self._dong(state.scan)

    def chay(self):
        """Giữ đến khi người dùng đóng cửa sổ. False: khung không mở được."""
        tam = DATA / 'webview'
        shutil.rmtree(tam, ignore_errors=True)  # sót lại nếu lần trước bị tắt ngang
        webview.start(icon=str(Path(__file__).with_name('static') / 'icon.ico'), storage_path=str(tam))
        for _ in range(30):  # tiến trình phụ của khung còn giữ file một lúc sau khi cửa sổ đóng, pywebview chỉ thử xóa một lần
            shutil.rmtree(tam, ignore_errors=True)
            if not tam.exists():
                break
            time.sleep(0.1)
        return not _Khung.hong

    def _dong(self, quet):
        """False thì cửa sổ không đóng."""
        _Khung.dang_dong = cho_dong(quet, self._hwnd())
        return _Khung.dang_dong

    def _vua_man_hinh(self):
        f = self.w.native
        vung = winforms.WinForms.Screen.FromControl(f).WorkingArea
        f.Size = Size(min(f.Width, vung.Width), min(f.Height, vung.Height))

    def _hwnd(self):
        return self.w.native.Handle.ToInt64()

    def _hop_thoai(self, kieu, **kw):
        ra = []  # hộp thoại phải chạy trên luồng giao diện, còn web.py gọi từ luồng của server
        self.w.native.Invoke(Action(lambda: ra.extend(self.w.create_file_dialog(kieu, **kw) or ())))
        return ra[0] if ra else ''

    def chon_thu_muc(self, mo_tai):
        """Đường dẫn người dùng chọn, rỗng nếu bấm Hủy."""
        return self._hop_thoai(webview.FileDialog.FOLDER, directory=mo_tai if os.path.isdir(mo_tai) else _tai_lieu())

    def noi_luu(self, ten):
        return self._hop_thoai(webview.FileDialog.SAVE, directory=_tai_lieu(), save_filename=ten, file_types=('PDF (*.pdf)',))


def _tai_lieu():
    return Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)
