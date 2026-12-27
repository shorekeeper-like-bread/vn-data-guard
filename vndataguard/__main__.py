"""python -m vndataguard: chạy server ở 127.0.0.1 rồi mở trình duyệt. Bản .exe (khoi_dong.py) gọi main() kèm cửa sổ riêng."""
import json
import logging
import msvcrt
import secrets
import socket
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler

import uvicorn

from . import keys, nhieu_may
from .config import DATA, PORT
from .store import Store
from .web import create_app


def _mo_cong():
    for cong in (PORT, 0):  # 0: Windows chọn cổng trống khi cổng mặc định đã bị chiếm
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)  # chương trình khác không chiếm chung cổng này được
        try:
            s.bind(('127.0.0.1', cong))
            s.listen()
            return s
        except OSError:
            s.close()
    raise OSError('Không mở được cổng nào ở 127.0.0.1')


def main(cua_so=None):
    """cua_so: module cửa sổ riêng, None thì dùng trình duyệt. Trả về câu báo lỗi nếu không chạy được."""
    if any(a.startswith(('--quet', '--xuat')) for a in sys.argv[1:]):
        sys.exit(nhieu_may.chay(sys.argv[1:]))
    if sys.stdout:  # bản .exe không có cửa sổ lệnh
        sys.stdout.reconfigure(encoding='utf-8')
    mo_trang = webbrowser.open if '--no-browser' not in sys.argv else lambda link: None
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        khoa = open(DATA / 'lock', 'a')
    except OSError:
        return f'Không ghi được vào thư mục {DATA}.' if cua_so else 'Không ghi được vào thư mục data. Hãy chép công cụ vào thư mục bạn có quyền ghi, ví dụ Documents.'
    chay = DATA / 'run.dat'  # [link, cửa sổ] của công cụ đang chạy, chỉ tài khoản Windows này giải mã được
    for _ in range(20):
        try:
            msvcrt.locking(khoa.fileno(), msvcrt.LK_NBLCK, 1)
            break
        except OSError:  # công cụ đang chạy sẵn: hiện lại cửa sổ hoặc trang web của nó
            if chay.exists():
                link, hwnd = json.loads(keys.unprotect(chay.read_bytes()))
                if not (cua_so and hwnd):
                    mo_trang(link)
                    print('Công cụ đang chạy sẵn. Đã mở lại trang web.')
                    return
                if cua_so.len_truoc(hwnd):
                    return
            time.sleep(0.5)  # đang mở dở, hoặc cửa sổ vừa đóng và công cụ sắp tắt hẳn
    else:
        return 'Công cụ đang chạy ở cửa sổ khác nhưng chưa sẵn sàng. Đóng cửa sổ đó rồi thử lại.'
    chay.unlink(missing_ok=True)

    log = logging.getLogger('vndataguard')
    log.setLevel(logging.INFO)
    log.propagate = False
    tay = RotatingFileHandler(DATA / 'vndataguard.log', maxBytes=1_000_000, backupCount=1, encoding='utf-8')
    tay.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    log.addHandler(tay)

    key, mat_khoa = keys.load(DATA)
    sock, token = _mo_cong(), secrets.token_urlsafe(32)
    port = sock.getsockname()[1]
    link = f'http://127.0.0.1:{port}/open?k={token}'

    def da_mo(hwnd):
        chay.write_bytes(keys.protect(json.dumps([link, hwnd]).encode()))

    app = create_app(Store(DATA / 'vndataguard.db'), key, port, token, mat_khoa)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level='critical', access_log=False, server_header=False, proxy_headers=False, ws='none', lifespan='off'))
    if cua_so:
        luong = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        luong.start()
        cua_so.chay(link, app.app.state, da_mo)
        server.should_exit = True
        luong.join(5)
        return
    da_mo(0)
    print(f'VN Data Guard đang chạy trên máy này.\n\nNếu trình duyệt không tự mở, chép link này vào trình duyệt:\n{link}\n\nGiữ cửa sổ này mở trong lúc dùng. Đóng cửa sổ để tắt công cụ.', flush=True)
    mo_trang(link)
    server.run(sockets=[sock])


if __name__ == '__main__':
    sys.exit(main())
