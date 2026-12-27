"""Giao diện. Chỉ phục vụ cửa sổ hoặc trình duyệt đã mở bằng link riêng của lần chạy này, trên đúng máy này."""
import hmac
import os
import re
import secrets
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from . import report, risk
from .che import GIOI_HAN, PhienChe
from .config import MAX_DB_ROWS, REASONS
from .detectors import ALL, BY_KIND
from .masking import tim_lai
from .nhieu_may import TU, Gop, danh_sach
from .readers.csdl import LOI, MAY_CHU
from .scanner import Child, QuetDb, Scan, loi_thu_muc, log_error

HERE = Path(__file__).parent
HEADERS = {
    'content-security-policy': "default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; "
                               "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    'x-content-type-options': 'nosniff',
    'referrer-policy': 'same-origin',  # no-referrer làm trình duyệt gửi "Origin: null", không kiểm tra được nguồn của POST
    'cross-origin-opener-policy': 'same-origin',
    'cross-origin-resource-policy': 'same-origin',
    'cache-control': 'no-store',
}


def _bang(a, b):
    return hmac.compare_digest(a.encode(), b.encode())


class Guard:
    """Lớp ngoài cùng, mọi yêu cầu đều đi qua.

    Host đúng tuyệt đối chặn DNS rebinding. Sec-Fetch-Site, Origin và cookie SameSite=Strict chặn trang web khác.
    Mã bí mật trong cookie chặn chương trình và tài khoản Windows khác trên cùng máy.
    """

    def __init__(self, app, port, token):
        self.app, self.host, self.token, self.cookie = app, f'127.0.0.1:{port}', token, f'vdg{port}'

    def _tu_choi(self, r):
        if r.headers.get('host') != self.host:
            return 'Địa chỉ không hợp lệ.'
        if r.headers.get('sec-fetch-site', 'none') not in ('none', 'same-origin') or r.method not in ('GET', 'HEAD') and r.headers.get('origin') != f'http://{self.host}':
            return 'Yêu cầu đến từ trang web khác nên bị từ chối.'
        if not _bang(r.query_params.get('k', '') if r.url.path == '/open' else r.cookies.get(self.cookie, ''), self.token):
            return 'Link này đã hết hạn vì phần mềm đã tắt hoặc đã mở lại. Hãy mở lại VN Data Guard.'

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return

        async def gui(m):
            if m['type'] == 'http.response.start':
                MutableHeaders(scope=m).update(HEADERS)
            await send(m)

        r = Request(scope)
        loi = self._tu_choi(r)
        if loi:
            tra = PlainTextResponse(loi, 403)
        elif r.url.path == '/open':
            tra = RedirectResponse('/', 303)
            tra.set_cookie(self.cookie, self.token, httponly=True, samesite='strict')
        else:
            tra = self.app
        try:
            await tra(scope, receive, gui)
        except Exception as e:  # Starlette đã trả trang 500; không để uvicorn ghi nguyên thông báo lỗi ra log
            log_error(e)


def _so(x):
    return f'{x:,}'.replace(',', '.') if isinstance(x, int) else f'{x:g}'.replace('.', ',')


trang = Jinja2Templates(HERE / 'templates')
trang.env.filters.update(
    so=_so,
    ngay=lambda s: datetime.fromisoformat(s).strftime('%H:%M ngày %d/%m/%Y'),
    giua_cau=lambda k: report.ten_loai(BY_KIND[k]),
    ten_file=lambda p: p.rstrip('\\').rpartition('\\')[2],
    thu_muc=lambda p: p.rstrip('\\').rpartition('\\')[0])
trang.env.globals.update(LOAI={d.KIND: d.NAME for d in sorted(ALL, key=lambda d: -d.WEIGHT)}, VIET_TAT={d.KIND: d.SHORT for d in ALL}, MUC=risk.TEN_MUC, VAT=report.VAT, LY_DO=REASONS, CT=risk.CONG_THUC)


def _hien(request, ten, code=200, **kw):
    st = request.app.state
    return trang.TemplateResponse(request, ten, {'csrf': st.csrf, 'cua_so': st.cua_so, **kw}, status_code=code)


async def _form(request):
    form = await request.form(max_files=0, max_fields=10)
    if not _bang(str(form.get('csrf', '')), request.app.state.csrf):
        raise HTTPException(403, 'Trang đã cũ. Quay lại, tải lại trang rồi thử lại.')
    return form


def _co(x):
    if not x:
        raise HTTPException(404, 'Không tìm thấy.')
    return x


def _trang_truoc(request):
    """Trang mà người dùng vừa bấm nút, để làm xong thì về đúng chỗ. Chỉ lấy phần sau tên máy nên không dẫn ra ngoài được."""
    ve = urlsplit(request.headers.get('referer', ''))
    return f'{ve.path}?{ve.query}' if ve.path.startswith(('/scan/', '/che', '/db', '/may')) else '/'


def _so_nguyen(chu):
    """0 nếu không phải số, hoặc dài quá mức SQLite nhận."""
    chu = str(chu or '')
    return int(chu) if chu.isdecimal() and len(chu) < 16 else 0


def _dang_quet(request):
    s = request.app.state.scan
    return s if s and s.running else None


def home(request, loi='', path=''):
    st = request.app.state
    return _hien(request, 'home.html', 422 if loi else 200, scans=st.store.scans(), loi=loi, path=path, dang=_dang_quet(request), mat_khoa=st.mat_khoa)


async def _chon_thu_muc(request, form, goi_y):
    """(thư mục người dùng chọn hoặc nhập, câu báo lỗi). Thư mục rỗng và không lỗi: người dùng bấm Hủy."""
    cs = request.app.state.cua_so
    if cs:
        path = await run_in_threadpool(cs.chon_thu_muc, goi_y)
        if not path:
            return '', ''
    else:
        path = str(form.get('path', '')).strip().strip('"').strip()
    return path, await run_in_threadpool(loi_thu_muc, path)


def _lan_truoc(st, kind):
    return next((s['root'] for s in st.store.scans() if s['kind'] == kind), '')


async def start(request):
    form, st = await _form(request), request.app.state
    path, loi = await _chon_thu_muc(request, form, _lan_truoc(st, 'folder'))
    if not path and not loi:
        return Response(status_code=204)  # trang giữ nguyên
    if not _dang_quet(request):  # từ đây đến khi tạo Scan không có await, nên không thể có hai lần quét cùng lúc
        if loi:
            return home(request, loi, path)
        st.scan = Scan(st.store, st.key, path)
    return RedirectResponse(f'/scan/{st.scan.id}', 303)


def nhieu_may(request, loi='', path=''):
    return _hien(request, 'may.html', 422 if loi else 200, dang=_dang_quet(request), loi=loi, path=path)


async def gop_may(request):
    form, st = await _form(request), request.app.state
    path, loi = await _chon_thu_muc(request, form, _lan_truoc(st, 'may').removeprefix(TU))
    if not path and not loi:
        return Response(status_code=204)
    if not loi and not await run_in_threadpool(danh_sach, path):
        loi = 'Thư mục này không có file kết quả nào (đuôi .vdg). Kiểm tra lại thư mục, hoặc xem lịch quét trên các máy đã chạy chưa.'
    if not _dang_quet(request):
        if loi:
            return nhieu_may(request, loi, path)
        st.scan = Gop(st.store, st.key, path)
    return RedirectResponse(f'/scan/{st.scan.id}', 303)


def _trang_db(request, loi='', o_loi='', nhap=None):
    """Form kết nối. nhap: những gì người dùng vừa nhập, không có mật khẩu."""
    return _hien(request, 'db.html', 422 if loi else 200, dang=_dang_quet(request), may_chu=MAY_CHU, toi_da=MAX_DB_ROWS, loi=loi, o_loi=o_loi, nhap={'loai': 'mssql', **(nhap or {})})


def db(request):
    return _trang_db(request)


def _loi_ket_noi(c, win):
    """(lỗi, ô bị lỗi) khi chưa cần kết nối đã biết là sai."""
    if c['loai'] not in MAY_CHU:
        return 'Hãy chọn loại database.', ''
    if not re.fullmatch(r'(\(localdb\)|[\w.-]+)(\\[\w$#-]+)?' if c['loai'] == 'mssql' else r'[\w.:-]+', c['may']):
        return 'Tên máy chủ không hợp lệ. Chỉ nhập tên máy hoặc địa chỉ IP, ví dụ 192.168.1.20.' if c['may'] else 'Hãy nhập tên hoặc địa chỉ IP của máy chủ.', 'may'
    if c['cong'] and not 0 < _so_nguyen(c['cong']) < 65536:
        return 'Cổng là một số từ 1 đến 65535.', 'cong'
    if not c['ten']:
        return 'Hãy nhập tên database.', 'ten'
    if not c['tk'] and not win:
        return 'Hãy nhập tên đăng nhập.', 'tk'
    return '', ''


async def quet_db(request):
    form, st = await _form(request), request.app.state
    c = {k: str(form.get(k, '')).strip() for k in ('loai', 'may', 'cong', 'ten', 'tk')}
    win = c['loai'] == 'mssql' and bool(form.get('win'))
    nhap = c | {'win': win}
    loi, o_loi = _loi_ket_noi(c, win)
    if loi:
        return _trang_db(request, loi, o_loi, nhap)
    if not _dang_quet(request):
        c |= {'cong': _so_nguyen(c['cong']), 'tk': '' if win else c['tk'], 'mk': '' if win else str(form.get('mk', ''))}
        con = Child(st.key)
        ket = await run_in_threadpool(con.run, c, None, '', threading.Event())
        if _dang_quet(request):  # vừa có lần quét khác bắt đầu trong lúc chờ kết nối
            con.close()
        elif ket.get('bang'):
            st.scan = QuetDb(st.store, st.key, c, ket['bang'], con)
        else:
            con.close()
            ma = ket.get('loi', 'khac')
            if 'bang' in ket:
                return _trang_db(request, 'Đã kết nối nhưng tài khoản này không thấy bảng nào. Kiểm tra lại tên database, hoặc nhờ quản trị cấp quyền đọc.', 'ten', nhap)
            return _trang_db(request, LOI[ma], {'dang_nhap': '' if win else 'tk', 'khong_co': 'ten', 'khong_toi': 'may'}.get(ma, ''), nhap)
    return RedirectResponse(f'/scan/{st.scan.id}', 303)


def status(request):
    s = _dang_quet(request)
    if not s or s.id != request.path_params['id']:
        return JSONResponse({'running': False})
    return JSONResponse({'running': True, 'done': s.done, 'total': s.total, 'found': s.found, 'current': s.current, 'cancelling': s.huy.is_set()})


async def cancel(request):
    await _form(request)
    s = _dang_quet(request)
    if s and s.id == request.path_params['id']:
        s.cancel()
    return RedirectResponse(f'/scan/{request.path_params["id"]}', 303)


def result(request):
    st, i = request.app.state.store, request.path_params['id']
    s, dang = _co(st.scan(i)), _dang_quet(request)
    if dang and dang.id == i:
        return _hien(request, 'progress.html', scan=s, dang=dang, vat=dang.vat)
    q = request.query_params
    kind = q.get('kind') if q.get('kind') in BY_KIND else ''  # giá trị lạ trên địa chỉ thì bỏ qua
    level = q.get('level') if q.get('level') in (*risk.TEN_MUC, 'bo', 'chua-doc') else ''
    page, p = max(_so_nguyen(q.get('page')), 1), max(_so_nguyen(q.get('p')), 1)
    files, tong = st.unread(i, 50, 50 * (page - 1)) if level == 'chua-doc' else st.risky(i, kind, level, 50, 50 * (page - 1))
    f = _co(st.file(_so_nguyen(q['file']))) if q.get('file') else None
    if f and f['scan_id'] != i:
        raise HTTPException(404, 'Không tìm thấy.')

    def noi(**doi):
        """Địa chỉ của chính màn hình này sau khi đổi vài lựa chọn; lựa chọn rỗng thì bỏ."""
        chon = {'level': level, 'kind': kind, 'page': page, 'file': f and f['id'], 'p': p, **doi}
        return f'/scan/{i}?' + urlencode({k: v for k, v in chon.items() if v and (v != 1 or k == 'file')})

    o, luu = st.overview(i), request.app.state.bao_cao
    hang = sorted(((k, *o['kinds'].get(k, (0, 0))) for k in BY_KIND), key=lambda x: -x[1])
    return _hien(request, 'result.html', scan=s, vat=report.VAT[s['kind']], o=o, may=st.nguon(i), hang=hang, files=files, tong=tong, kinds={x['id']: st.kinds(x['id']) for x in files}, kind=kind, level=level, page=page, pages=-(-tong // 50),
                 noi=noi, da_luu=luu[1] if luu and luu[0] == i else '', f=f, dong_moi=_so_nguyen(q.get('dong')), **(_chi_tiet(st, f, kind, p) if f else {}))


def _chi_tiet(st, f, kind, p):
    """Những gì ngăn bên phải cần để hiện một file."""
    ds, tong = st.findings(f, kind, 100, 100 * (p - 1))
    dong, nhan = risk.explain(st.counts(f['id']))
    loai = st.kinds(f['id'])
    return {'ds': ds, 'p': p, 'so_p': -(-tong // 100), 'luu': st.findings(f, limit=0)[1], 'dem': sum(k['total'] for k in loai), 'loai': loai, 'dong': dong, 'nhan': nhan, 'cong': sum(d[-1] for d in dong)}


def _da_quet_xong(request):
    """(lần quét, tên file báo cáo)"""
    i, dang = request.path_params['id'], _dang_quet(request)
    s = _co(request.app.state.store.scan(i))
    if dang and dang.id == i:
        raise HTTPException(400, 'Lần quét này chưa xong nên chưa có báo cáo.')
    return s, f'bao-cao-ra-soat-{s["started"][:10]}-lan-{i}.pdf'


def pdf(request):
    s, ten = _da_quet_xong(request)
    return Response(report.build(request.app.state.store, s), media_type='application/pdf', headers={'content-disposition': f'attachment; filename="{ten}"'})


def _luu(st, s, ten):
    p = st.cua_so.noi_luu(ten)
    if p:
        Path(p).write_bytes(report.build(st.store, s))
    return p


async def luu_bao_cao(request):
    await _form(request)
    st = request.app.state
    _co(st.cua_so)
    try:
        p = await run_in_threadpool(_luu, st, *_da_quet_xong(request))
    except OSError:
        raise HTTPException(400, 'Không lưu được báo cáo. File cùng tên đang mở ở chương trình khác, hoặc bạn không có quyền ghi vào thư mục đó.')
    if not p:
        return Response(status_code=204)
    st.bao_cao = request.path_params['id'], p
    return RedirectResponse(_trang_truoc(request), 303)


async def mo_bao_cao(request):
    """Chỉ mở đúng file mà công cụ vừa lưu, không nhận đường dẫn từ trang web."""
    await _form(request)
    try:
        await run_in_threadpool(os.startfile, _co(request.app.state.bao_cao)[1])
    except OSError:
        raise HTTPException(400, 'Không mở được báo cáo. File đã bị chuyển đi, hoặc máy chưa có chương trình đọc PDF.')
    return Response(status_code=204)


def _mo_explorer(*file):
    p = tim_lai(*file)
    if not p:
        raise HTTPException(400, 'Không tìm thấy file ở chỗ cũ. File đã bị đổi tên hoặc chuyển đi.')
    subprocess.Popen(f'"{os.environ["SystemRoot"]}\\explorer.exe" /select,"{p}"')  # tên file trên Windows không chứa được dấu nháy kép


async def mo_thu_muc(request):
    await _form(request)
    st = request.app.state.store
    f = _co(st.file(request.path_params['id']))
    s = st.scan(f['scan_id'])
    _co(s['kind'] == 'folder')
    await run_in_threadpool(_mo_explorer, s['root'], f['path'], f['path_key'], request.app.state.key)
    return Response(status_code=204)


async def mark(request):
    form, st = await _form(request), request.app.state
    for nut, tham_so in {'file': (True,), 'all': (True, True), 'undo': (False,)}.items():
        dong = _so_nguyen(form.get(nut))
        if dong:
            fid = _co(await run_in_threadpool(st.store.mark, dong, *tham_so))
            st.bao_cao = None  # báo cáo vừa lưu không còn khớp với kết quả nữa
            chon = dict(parse_qsl(urlsplit(request.headers.get('referer', '')).query)) | {'file': fid, 'dong': dong}  # giữ bộ lọc, về đúng dòng vừa bấm
            return RedirectResponse(f'/scan/{st.store.file(fid)["scan_id"]}?{urlencode(chon)}', 303)
    raise HTTPException(400, 'Thiếu thông tin.')


def _trang_che(request, code=200, **kw):
    st = request.app.state
    with st.khoa_che:  # đọc kết quả có thể cấp mã mới
        p = st.che
        manh, bang = p.ket_qua()
        tra, la = p.khoi_phuc(p.tra_loi)
        return _hien(request, 'che.html', code, **{'goc': p.goc, 'manh': manh, 'bang': bang, 'tra_loi': p.tra_loi, 'tra': tra, 'la': la,
                                                   'de_nguyen': {ma: p.chu[ma] for ma in p.bo.values()}, 'loi': {}, **kw})


def che(request):
    return _trang_che(request)


def _lam_che(request, form):
    st = request.app.state
    viec = request.path_params['viec']
    chu = str(form.get('chu', '')).replace('\r\n', '\n')  # form luôn gửi \r\n, dù người dùng dán \n
    if len(chu) > GIOI_HAN:
        loi = f'Đoạn này dài {_so(len(chu))} ký tự, tối đa là {_so(GIOI_HAN)}. Hãy chia ra và che từng phần: cùng một người vẫn giữ nguyên mã.'
        return _trang_che(request, 422, loi={viec: loi}, **({'moi': chu} if viec == 'doan' else {}))
    with st.khoa_che:
        if viec == 'xoa':
            st.che = PhienChe()
        elif viec == 'doan':
            st.che.dat(chu)
        elif viec == 'tra-loi':
            st.che.tra_loi = chu
        elif viec == 'bo':
            st.che.bo_che(chu)
        elif viec == 'lai':
            st.che.che_lai(chu)
        khong_thay = viec == 'them' and not st.che.them_chu(chu)
    if khong_thay:
        return _trang_che(request, 422, loi={'them': 'Không thấy chữ này trong đoạn đang che.'}, them=chu[:200])
    return RedirectResponse('/che' + {'doan': '#da-che', 'them': '#da-che', 'tra-loi': '#tra-loi', 'bo': '#doi-chieu', 'lai': '#doi-chieu'}.get(viec, ''), 303)


async def lam_che(request):
    form = await _form(request)
    if request.path_params['viec'] not in ('doan', 'them', 'bo', 'lai', 'tra-loi', 'xoa'):
        raise HTTPException(404, 'Không tìm thấy.')
    return await run_in_threadpool(_lam_che, request, form)


def loi_http(request, e):
    return _hien(request, 'error.html', e.status_code, loi=e.detail if e.status_code in (400, 403, 404) else 'Không thực hiện được yêu cầu này.', ve=_trang_truoc(request))


def create_app(store, key, port, token, mat_khoa=False):
    app = Starlette(routes=[
        Route('/', home),
        Route('/scan', start, methods=['POST']),
        Route('/scan/{id:int}', result),
        Route('/scan/{id:int}/status', status),
        Route('/scan/{id:int}/cancel', cancel, methods=['POST']),
        Route('/scan/{id:int}/report.pdf', pdf),
        Route('/scan/{id:int}/luu', luu_bao_cao, methods=['POST']),
        Route('/bao-cao/mo', mo_bao_cao, methods=['POST']),
        Route('/file/{id:int}/mo', mo_thu_muc, methods=['POST']),
        Route('/mark', mark, methods=['POST']),
        Route('/db', db),
        Route('/db', quet_db, methods=['POST']),
        Route('/may', nhieu_may),
        Route('/may', gop_may, methods=['POST']),
        Route('/che', che),
        Route('/che/{viec}', lam_che, methods=['POST']),
        Mount('/static', StaticFiles(directory=HERE / 'static')),
        Mount('/fonts', StaticFiles(directory=HERE / 'fonts')),
    ], exception_handlers={HTTPException: loi_http})
    app.state.store, app.state.key, app.state.scan, app.state.mat_khoa = store, key, None, mat_khoa
    app.state.csrf, app.state.cua_so, app.state.bao_cao = secrets.token_urlsafe(32), None, None  # CuaSo.chay tự gắn cua_so khi mở được cửa sổ riêng
    app.state.che, app.state.khoa_che = PhienChe(), threading.Lock()
    return Guard(app, port, token)
