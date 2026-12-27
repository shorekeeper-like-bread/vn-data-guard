"""Quét nhiều máy: mỗi máy tự quét theo lịch rồi ghi kết quả đã che ra một file .vdg ở thư mục chung, máy chính gộp các file đó.

Không máy nào mở cổng mạng. File .vdg là JSON từng dòng, nén gzip: dòng đầu là máy và thư mục, mỗi dòng sau là một file,
dòng cuối đếm số file để biết kết quả không bị cụt.
"""
import argparse
import gzip
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import time
import zlib
from datetime import datetime
from itertools import islice
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import keys
from .config import DATA, REASONS
from .detectors import BY_KIND
from .masking import mask_name, mask_path
from .scanner import Child, Scan, loi_thu_muc, log_error

log = logging.getLogger('vndataguard')
PHIEN_BAN = 1
DONG_DAI, TONG_DAI = 32 * 2**20, 2 * 2**30  # giới hạn khi giải nén file của máy khác
_MA = re.compile(r'[0-9a-f]{32}')
LOI_DOC = (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError, RecursionError)


# --- máy con
class XuatFile:
    """Nhận kết quả từ Scan thay cho Store và ghi thẳng ra file."""

    def __init__(self, tep, may):
        self.f, self.may, self.n, self.xong = gzip.open(tep, 'wt', encoding='utf-8', newline='\n'), may, 0, False

    def _dong(self, x):
        self.f.write(json.dumps(x, ensure_ascii=True, separators=(',', ':')) + '\n')

    def start(self, root, kind):
        self._dong({'vdg': PHIEN_BAN, 'may': self.may, 'goc': root, 'luc': datetime.now().isoformat(timespec='seconds')})
        return 1

    def set_total(self, scan_id, n):
        pass

    def add(self, scan_id, path, path_key, ket):
        self.n += 1
        self._dong({'ten': path, 'khoa': path_key, 'tt': ket['status'], 'ly_do': ket['reason'], 'anh': ket.get('images', 0), 'dem': ket.get('counts', {}),
                    'ph': [[f[k] for k in ('kind', 'masked', 'value_key', 'place', 'confidence', 'why')] for f in ket.get('findings', ())]})

    def finish(self, scan_id, status):
        self._dong({'het': self.n})
        self.f.close()
        self.xong = status == 'done'


def _ghi_ra(tam, dich):
    """Đổi tên ở bước cuối để máy chính không bao giờ đọc phải file mới ghi một nửa. Thử lại vì mạng có thể chập chờn, hoặc máy chính đang đọc bản cũ."""
    for con_lai in reversed(range(10)):
        try:
            shutil.copyfile(tam, dich + '.tmp')
            os.replace(dich + '.tmp', dich)
            return
        except OSError:
            if not con_lai:
                raise
            time.sleep(3)


def _quet_ngam(argv):
    p = argparse.ArgumentParser(prog='VN Data Guard', description='Quét ngầm một thư mục rồi ghi kết quả đã che ra thư mục chung.')
    p.add_argument('--quet', required=True, metavar='THƯ_MỤC')
    p.add_argument('--xuat', required=True, metavar='THƯ_MỤC_CHUNG')
    try:
        a = p.parse_args(argv)
    except SystemExit:
        return 2, 'Sai tham số. Cần: --quet "thư mục cần quét" --xuat "thư mục chung". Đường dẫn trong ngoặc kép không được kết thúc bằng dấu \\.'
    loi = loi_thu_muc(a.quet)
    if loi:
        return 1, f'Thư mục cần quét: {loi}'
    key, _ = keys.load(DATA)
    may, goc = mask_name(os.environ.get('COMPUTERNAME', 'may')), os.path.realpath(a.quet)
    ten = re.sub(r'[^\w.-]+', '-', f'{may} {mask_path(goc)}')[:80]
    dich = os.path.join(a.xuat, f'{ten}-{keys.fingerprint(key, os.path.normcase(goc))[:6]}.vdg')  # quét lại thì ghi đè đúng file cũ
    try:
        open(dich + '.tmp', 'wb').close()  # biết sớm, không đợi quét xong mới báo
    except OSError:
        return 1, 'Không ghi được vào thư mục chung. Kiểm tra đường dẫn, mạng và quyền ghi của tài khoản chạy lịch.'
    for cu in DATA.glob('xuat-*'):  # sót lại từ lần quét bị tắt ngang; file đang dùng thì Windows không cho xóa
        try:
            cu.unlink()
        except OSError:
            pass
    so, tam = tempfile.mkstemp(dir=DATA, prefix='xuat-')
    os.close(so)
    try:
        ra = XuatFile(tam, may)
        Scan(ra, key, a.quet).luong.join()
        if not ra.xong:
            return 1, 'Lần quét bị gián đoạn nên không ghi kết quả ra thư mục chung.'
        _ghi_ra(tam, dich)
    except OSError as e:
        log_error(e)
        return 1, 'Quét xong nhưng không ghi được kết quả ra thư mục chung.'
    finally:
        for f in (tam, dich + '.tmp'):
            try:
                os.unlink(f)
            except OSError:
                pass
    return 0, 'Đã ghi kết quả ra thư mục chung.'


def chay(argv):
    """Quét ngầm, không cửa sổ, không hỏi gì. Trả về mã thoát cho Task Scheduler: 0 xong, 1 lỗi, 2 sai tham số."""
    DATA.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    log.propagate = False
    tay = RotatingFileHandler(DATA / 'quet-ngam.log', maxBytes=1_000_000, backupCount=1, encoding='utf-8')
    tay.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    log.addHandler(tay)
    try:
        ma, chu = _quet_ngam(argv)
    except Exception as e:
        log_error(e)
        ma, chu = 1, f'Lỗi {type(e).__name__}.'
    finally:
        log.removeHandler(tay)
    tay.handle(log.makeRecord(log.name, logging.ERROR if ma else logging.INFO, '', 0, chu, (), None))
    tay.close()
    if sys.stdout:  # bản .exe không có cửa sổ lệnh
        sys.stdout.reconfigure(encoding='utf-8')
        print(chu)
    return ma


# --- máy chính
def _dung(dieu_kien):
    if not dieu_kien:
        raise ValueError('sai định dạng')


def _chu(x, dai=1000):
    _dung(type(x) is str and len(x) <= dai)
    return x


def _so(x, toi_da=10**9):
    _dung(type(x) is int and 0 <= x <= toi_da)
    return x


def _ma(x):
    _dung(_MA.fullmatch(x))
    return x


def _phat_hien(loai, che, ma, noi, tin, vi_sao):
    _dung(loai in BY_KIND and ('*' in che or loai in ('name', 'address')))
    return {'kind': loai, 'masked': _chu(che), 'value_key': _ma(ma), 'place': _chu(noi), 'confidence': _so(tin, 100), 'why': _chu(vi_sao)}


def doc(p):
    """Sinh dòng đầu, rồi (đường dẫn, khóa, kết quả) của từng file. Nhiều máy ghi được vào thư mục chung nên kiểm tra từng trường."""
    con = TONG_DAI
    with gzip.open(p, 'rb') as f:
        def dong():
            nonlocal con
            d = f.readline(DONG_DAI + 1)
            con -= len(d)
            _dung(d.endswith(b'\n') and len(d) <= DONG_DAI and con > 0)
            return json.loads(d)

        dau = dong()
        _dung(dau['vdg'] == PHIEN_BAN)
        luc = datetime.fromisoformat(dau['luc'])
        goc = _chu(dau['goc'], 40_000)
        yield {'may': _chu(dau['may'], 100), 'root': goc, 'started': luc.replace(tzinfo=None).isoformat(timespec='seconds')}
        n = 0
        while 'het' not in (x := dong()):
            n += 1
            ph, dem = [_phat_hien(*y) for y in x['ph']], {k: _so(v) for k, v in x['dem'].items()}
            _dung(x['tt'] in ('ok', 'partial', 'skipped') and x['ly_do'] in ('', *REASONS) and dem.keys() <= BY_KIND.keys())
            _dung(all(dem.get(k, 0) >= sum(y['kind'] == k for y in ph) for k in {y['kind'] for y in ph}))
            yield _chu(x['ten'], 40_000), _ma(x['khoa']), {'status': x['tt'], 'reason': x['ly_do'], 'images': _so(x['anh']), 'counts': dem, 'findings': ph}
        _dung(x['het'] == n and not f.read(1))  # đọc tới cuối để gzip so CRC


def danh_sach(thu_muc):
    return sorted((p for p in Path(thu_muc).glob('*.vdg') if p.is_file()), key=lambda p: p.name.lower())


class Gop(Scan):
    """Gộp các file .vdg của một thư mục thành một lần quét. Mỗi mục trong tiến độ là một file kết quả."""
    vat = 'file kết quả'

    def __init__(self, store, key, thu_muc):
        self.thu_muc = thu_muc
        self._bat_dau(store, key, TU + mask_path(os.path.normpath(thu_muc)), 'may', Child(key))

    def _lam(self):
        viec, tong = danh_sach(self.thu_muc), 0
        self.total = len(viec)
        for p in viec:
            self.current, nguon, n = mask_name(p.name), None, 0
            try:
                cac_file = doc(p)
                dau = next(cac_file)
                nguon = self.store.them_nguon(self.id, **dau)
                goc = f'{dau["may"]}: {dau["root"].rstrip(chr(92))}\\'
                while not self.huy.is_set() and (lo := list(islice(cac_file, 200))):
                    self.store.add_many(self.id, [(goc + ten, khoa, ket) for ten, khoa, ket in lo], nguon)
                    n += len(lo)
                    self.found += sum(sum(ket['counts'].values()) for *_, ket in lo)
            except LOI_DOC as e:
                log_error(e)
                if nguon:
                    self.store.bo_nguon(nguon)
                self.store.them_nguon(self.id, self.current, '', '')
                n = 0
            if self.huy.is_set():  # máy đang gộp dở thì bỏ hẳn, để không ai tưởng là đã đủ
                if nguon:
                    self.store.bo_nguon(nguon)
                break
            tong += n
            self.done += 1
        self.store.set_total(self.id, tong)


TU = 'Nhiều máy, từ '
