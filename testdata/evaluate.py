"""Chấm precision/recall từng loại trên một bộ do generate.py tạo.

    python testdata/evaluate.py testdata/out/dev [--errors]

Một phát hiện chỉ được tính đúng khi trùng cả file, loại, giá trị và vị trí. Giá trị được
so bằng HMAC vì phần nhận diện không bao giờ trả về giá trị gốc.

Tên và địa chỉ chấm thành hai dòng: có nhãn hoặc tiêu đề cột (phải đạt 95%), và "~" là nằm giữa câu (chỉ báo số
thật). Phát hiện nhầm thuộc dòng nào thì theo độ tin cậy: từ 80 là công cụ khẳng định có nhãn.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from vndataguard.keys import fingerprint  # noqa: E402
from vndataguard.worker import analyze  # noqa: E402

KEY = b'chi dung de cham diem'.ljust(32)
LOAI = ['cccd', 'phone', 'email', 'bank', 'tax', 'name', 'address', 'name~', 'address~']


def noi(place):
    return re.sub(r'^(Trang \d+(?: \(ảnh\))?|Ảnh(?: \d+)?), dòng \d+$', r'\1', place)  # đáp án PDF và ảnh chỉ ghi đến trang


def evaluate(folder):
    """Trả về ({loại: Counter(tp, fp, fn)}, [lỗi], [sai trạng thái file])."""
    folder = Path(folder)
    files = json.loads((folder / 'answers.json').read_text(encoding='utf-8'))['files']
    diem, loi, trang_thai = {k: Counter() for k in LOAI}, [], []
    for rel, dung in files.items():
        kq = analyze(str(folder / 'files' / rel), rel, KEY)
        if (kq['status'], kq['reason']) != (dung['expect'], dung['reason']):
            trang_thai.append(f'{rel}: cần {dung["expect"]}/{dung["reason"]}, nhận {kq["status"]}/{kq["reason"]}')
        goc = {(x['kind'], fingerprint(KEY, x['value']), x['place']): x['value'] for x in dung['findings']}
        can = Counter((x['kind'], fingerprint(KEY, x['value']), x['place']) for x in dung['findings'])
        co = Counter((f['kind'], f['value_key'], noi(f['place'])) for f in kq['findings'])
        che = {(f['kind'], f['value_key'], noi(f['place'])): f'{f["masked"]} ({f["confidence"]}, {f["why"]})' for f in kq['findings']}
        dong = {(f['kind'], f['value_key'], noi(f['place'])): f['kind'] + '~' * (f['kind'] in ('name', 'address') and f['confidence'] < 80) for f in kq['findings']}
        dong |= {(x['kind'], fingerprint(KEY, x['value']), x['place']): x['kind'] + '~' * (not x.get('nhan', True)) for x in dung['findings']}
        for x, n in (co & can).items():
            diem[dong[x]]['tp'] += n
        for ten, thua, mo_ta in (('fp', co - can, che), ('fn', can - co, goc)):
            for x, n in thua.items():
                diem[dong[x]][ten] += n
                loi.append(f'{"NHẦM" if ten == "fp" else "SÓT "} {dong[x]:9}{rel} | {x[2]} | {mo_ta[x]}')
    return diem, loi, trang_thai


def ty_le(c):
    p = c['tp'] / (c['tp'] + c['fp']) if c['tp'] + c['fp'] else 1.0
    r = c['tp'] / (c['tp'] + c['fn']) if c['tp'] + c['fn'] else 1.0
    return p, r


def bang(diem):
    dong = [f'{"Loại":<10}{"Đúng":>7}{"Nhầm":>7}{"Sót":>7}{"Precision":>12}{"Recall":>10}']
    for k, c in [*diem.items(), ('tổng', sum(diem.values(), Counter()))]:
        p, r = ty_le(c)
        dong.append(f'{k:<10}{c["tp"]:>7}{c["fp"]:>7}{c["fn"]:>7}{p:>11.1%}{r:>10.1%}')
    return '\n'.join(dong)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('folder')
    ap.add_argument('--errors', action='store_true', help='liệt kê từng lỗi')
    a = ap.parse_args()
    diem, loi, trang_thai = evaluate(a.folder)
    print(bang(diem))
    print(f'\nTrạng thái file sai: {len(trang_thai)}', *trang_thai, sep='\n  ')
    if a.errors:
        print(f'\n{len(loi)} lỗi:', *loi, sep='\n  ')
    sys.exit(any(min(ty_le(c)) < 0.95 for k, c in diem.items() if '~' not in k) or bool(trang_thai))
