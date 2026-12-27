"""Duyệt thư mục hoặc database và quét từng file, từng bảng trong tiến trình con.

shortcut: quét tuần tự bằng một tiến trình con; khi khách có trên vài chục nghìn file thì chạy nhiều tiến trình.
"""
import json
import logging
import multiprocessing
import os
import threading
import time
import traceback

from .config import DATA, FILE_SECONDS
from .keys import fingerprint
from .masking import mask_name, mask_path
from .readers.csdl import MAY_CHU
from .worker import serve

log = logging.getLogger('vndataguard')

THAY_THE = 0x20000000          # cờ "name surrogate" trong reparse tag: symlink, junction, mount point
TREN_MAY = 0x400000 | 0x40000 | 0x1000  # RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE: đọc là phải tải từ đám mây về


def log_error(e):
    """Chỉ ghi tên lỗi và dòng code. Thông báo lỗi có thể chứa đường dẫn hoặc dữ liệu nên không ghi."""
    khung = traceback.extract_tb(e.__traceback__)[-1:]
    log.error('%s tại %s', type(e).__name__, ', '.join(f'{os.path.basename(k.filename)}:{k.lineno}' for k in khung))


def long_path(p):
    """Cho phép đường dẫn dài hơn 260 ký tự."""
    p = os.path.abspath(p)
    return p if p.startswith('\\\\?\\') else '\\\\?\\UNC' + p[1:] if p.startswith('\\\\') else '\\\\?\\' + p


def walk(root, huy=None):
    """[(đường dẫn tương đối, lý do bỏ qua hoặc '')]. Không bao giờ đi theo symlink hay junction."""
    ra, cho, rieng = [], [''], os.path.normcase(os.path.realpath(DATA))
    while cho and not (huy and huy.is_set()):
        d = cho.pop()
        try:
            if os.path.normcase(os.path.join(root, d)).rstrip('\\') == rieng:
                continue  # database của chính công cụ
            with os.scandir(os.path.join(long_path(root), d)) as it:
                muc = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            ra.append((os.path.join(d, ''), 'denied'))
            continue
        con = []
        for e in muc:
            rel = os.path.join(d, e.name)
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                ra.append((rel, 'denied'))
                continue
            if st.st_reparse_tag & THAY_THE:
                ra.append((rel, 'link'))
            elif e.is_dir(follow_symlinks=False):
                con.append(rel)
            else:
                ra.append((rel, 'office_temp' if e.name.startswith('~$') else 'cloud' if st.st_file_attributes & TREN_MAY else ''))
        cho += reversed(con)
    return ra


class Child:
    """Tiến trình con đọc file. Treo hoặc sập thì thay bằng tiến trình mới."""

    def __init__(self, key, target=serve):
        self.key, self.target, self.p = key, target, None

    def run(self, path, rel, skip, huy):
        """Kết quả của worker.analyze, hoặc None nếu người dùng bấm hủy."""
        if not self.p:
            ctx = multiprocessing.get_context('spawn')
            self.conn, dau_kia = ctx.Pipe()
            self.p = ctx.Process(target=self.target, args=(dau_kia, self.key), daemon=True)
            self.p.start()
            dau_kia.close()  # để biết ngay khi tiến trình con chết
        het_gio, tin = time.monotonic() + FILE_SECONDS + 10, b''  # tiến trình con tự dừng ở FILE_SECONDS và trả phần đã đọc
        try:
            self.conn.send((path, rel, skip))
            while not tin:
                if self.conn.poll(0.2):
                    tin = self.conn.recv_bytes()
                    het_gio = time.monotonic() + FILE_SECONDS + 10  # tin rỗng: vừa đọc xong một ảnh, file dài chứ không treo
                if huy.is_set():
                    self.close()
                    return None
                if time.monotonic() > het_gio:
                    loi = 'timeout'
                    break
            else:
                return json.loads(tin)
        except (EOFError, OSError):
            loi = 'crash'
        self.close()
        return {'status': 'skipped', 'reason': loi}

    def close(self):
        if self.p:
            self.p.kill()
            self.p.join()
            self.conn.close()
            self.p = None


def loi_thu_muc(path):
    """Câu báo lỗi nếu không quét được thư mục này. Không chép lại đường dẫn vì câu này có thể được ghi vào log."""
    if not path:
        return 'Hãy nhập đường dẫn thư mục.'
    if not os.path.isabs(path):
        return 'Cần đường dẫn đầy đủ, ví dụ D:\\Tai lieu.'
    if os.path.isfile(path):
        return 'Đây là một file. Hãy nhập thư mục chứa file đó.'
    if not os.path.isdir(path):
        return 'Không tìm thấy thư mục này. Kiểm tra lại đường dẫn.'
    try:
        os.scandir(path).close()
    except OSError:
        return 'Tài khoản Windows đang dùng không có quyền mở thư mục này.'


class Scan:
    """Một lần quét chạy nền. Giao diện đọc các thuộc tính để hiện tiến độ."""
    vat = 'file'

    def __init__(self, store, key, root):
        self.root = os.path.realpath(root)
        self._bat_dau(store, key, mask_path(os.path.normpath(root)), 'folder', Child(key))

    def _bat_dau(self, store, key, ten, loai, con):
        self.store, self.key, self.con = store, key, con
        self.huy = threading.Event()
        self.total, self.done, self.found, self.current, self.running = 0, 0, 0, '', True
        self.id = store.start(ten, loai)
        self.luong = threading.Thread(target=self._chay, daemon=True)
        self.luong.start()

    def cancel(self):
        self.huy.set()

    def _chay(self):
        ket_thuc = 'interrupted'
        try:
            self._lam()
            ket_thuc = 'cancelled' if self.huy.is_set() else 'done'
        except Exception as e:
            log_error(e)
        finally:
            self.con.close()
            self.store.finish(self.id, ket_thuc)
            log.info('lần quét %s: %s, %s/%s file, %s phát hiện', self.id, ket_thuc, self.done, self.total, self.found)
            self.current, self.running = '', False

    def _lam(self):
        viec = self._liet_ke()
        self.total = len(viec)
        self.store.set_total(self.id, self.total)
        for muc in viec:
            self.current, dau_vet, *lenh = self._mot_muc(*muc)
            ket = None if self.huy.is_set() else self.con.run(*lenh, self.huy)
            if not ket:
                break
            if 'error' in ket:
                log.info('lần quét %s, file thứ %s: %s (%s)', self.id, self.done + 1, ket['reason'], ket['error'])
            self.store.add(self.id, self.current, fingerprint(self.key, dau_vet), ket)
            self.done += 1
            self.found += sum(ket.get('counts', {}).values())

    def _liet_ke(self):
        return walk(self.root, self.huy)

    def _mot_muc(self, rel, skip):
        """(tên đã che, chuỗi để nhớ "nhận nhầm" của file này, *tham số của Child.run)"""
        path = os.path.join(self.root, rel)
        if not skip and not self._ben_trong(path):
            skip = 'link'  # bị đổi thành liên kết sau khi duyệt
        return mask_path(rel), os.path.normcase(path), long_path(path), rel, skip

    def _ben_trong(self, path):
        that = os.path.normcase(os.path.realpath(path))
        return that.startswith(os.path.normcase(self.root).rstrip('\\') + '\\')


class QuetDb(Scan):
    """Quét một database trên máy chủ: mỗi bảng là một mục như mỗi file. Mật khẩu chỉ nằm trong bộ nhớ và mất khi quét xong."""
    vat = 'bảng'

    def __init__(self, store, key, cau_hinh, cac_bang, con):
        self.cau_hinh, self.cac_bang = cau_hinh, cac_bang
        self._bat_dau(store, key, f'{MAY_CHU[cau_hinh["loai"]]} {cau_hinh["may"]}, database {mask_name(cau_hinh["ten"])}', 'db', con)

    def _liet_ke(self):
        return [(b,) for b in self.cac_bang]

    def _mot_muc(self, b):
        c = self.cau_hinh
        return mask_name(b['ten']), f'{c["loai"]}|{c["may"]}|{c["ten"]}|{b["ten"]}'.lower(), (c, b), b['ten'], b['bo']

    def _chay(self):
        super()._chay()
        self.cau_hinh = None
