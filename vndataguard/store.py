"""SQLite. Chỉ nhận giá trị đã che và HMAC; không có chỗ nào để ghi giá trị gốc."""
import sqlite3
import threading
from datetime import datetime

from . import risk
from .detectors import BY_KIND

SCHEMA = '''
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS scan(
    id INTEGER PRIMARY KEY, root TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
    status TEXT NOT NULL,           -- running, done, cancelled, interrupted
    total INTEGER NOT NULL DEFAULT 0,   -- số file tìm thấy khi liệt kê, để biết còn bao nhiêu file chưa quét
    kind TEXT NOT NULL DEFAULT 'folder');  -- folder; db: mỗi "file" là một bảng của database; may: gộp kết quả của nhiều máy
CREATE TABLE IF NOT EXISTS nguon(       -- chỉ có ở lần gộp: mỗi dòng là kết quả của một máy
    id INTEGER PRIMARY KEY, scan_id INTEGER NOT NULL REFERENCES scan ON DELETE CASCADE,
    may TEXT NOT NULL, root TEXT NOT NULL, started TEXT NOT NULL);  -- started rỗng: không đọc được, may là tên file kết quả
CREATE TABLE IF NOT EXISTS file(
    id INTEGER PRIMARY KEY, scan_id INTEGER NOT NULL REFERENCES scan ON DELETE CASCADE,
    path TEXT NOT NULL,             -- đã che
    path_key TEXT NOT NULL,         -- HMAC của đường dẫn, để nhớ "nhận nhầm" qua các lần quét
    status TEXT NOT NULL,           -- ok, partial, skipped
    reason TEXT NOT NULL, images INTEGER NOT NULL, score INTEGER NOT NULL DEFAULT 0, level TEXT NOT NULL DEFAULT '',
    nguon_id INTEGER REFERENCES nguon ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS file_kind(   -- tổng hợp theo file và loại; n và khac đã trừ "nhận nhầm"
    file_id INTEGER NOT NULL REFERENCES file ON DELETE CASCADE, kind TEXT NOT NULL,
    total INTEGER NOT NULL, n INTEGER NOT NULL DEFAULT 0, khac INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(file_id, kind)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS finding(
    id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES file ON DELETE CASCADE,
    kind TEXT NOT NULL, masked TEXT NOT NULL, value_key TEXT NOT NULL, place TEXT NOT NULL, confidence INTEGER NOT NULL, why TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ignored(     -- path_key rỗng: áp dụng cho mọi file
    kind TEXT NOT NULL, value_key TEXT NOT NULL, path_key TEXT NOT NULL, PRIMARY KEY(kind, value_key, path_key)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS file_scan ON file(scan_id, score DESC);
CREATE INDEX IF NOT EXISTS finding_file ON finding(file_id, kind);
CREATE INDEX IF NOT EXISTS finding_value ON finding(value_key, kind);
'''
BO = "EXISTS(SELECT 1 FROM ignored i WHERE i.value_key = x.value_key AND i.kind = x.kind AND i.path_key IN (f.path_key, ''))"


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.khoa = threading.RLock()  # một kết nối dùng chung cho luồng quét và các luồng web
        self.db.executescript(SCHEMA)
        for bang, cot in (('scan', "kind TEXT NOT NULL DEFAULT 'folder'"), ('file', 'nguon_id INTEGER REFERENCES nguon ON DELETE CASCADE')):
            if cot.split()[0] not in {c['name'] for c in self.db.execute(f'PRAGMA table_info({bang})')}:  # database do bản cũ tạo
                self.db.execute(f'ALTER TABLE {bang} ADD COLUMN {cot}')
        self._ghi("UPDATE scan SET status = 'interrupted' WHERE status = 'running'")

    def _doc(self, sql, *tham_so):
        with self.khoa:
            return self.db.execute(sql, tham_so).fetchall()

    def _ghi(self, sql, *tham_so):
        with self.khoa, self.db:
            return self.db.execute(sql, tham_so).lastrowid

    # --- ghi khi quét
    def start(self, root, kind='folder'):
        return self._ghi("INSERT INTO scan(root, started, status, kind) VALUES(?, ?, 'running', ?)", root, datetime.now().isoformat(timespec='seconds'), kind)

    def set_total(self, scan_id, n):
        self._ghi('UPDATE scan SET total = ? WHERE id = ?', n, scan_id)

    def finish(self, scan_id, status):
        self._ghi('UPDATE scan SET status = ?, finished = ? WHERE id = ?', status, datetime.now().isoformat(timespec='seconds'), scan_id)

    def add(self, scan_id, path, path_key, ket):
        """ket: kết quả của worker.analyze."""
        self.add_many(scan_id, [(path, path_key, ket)])

    def add_many(self, scan_id, cac_file, nguon=None):
        with self.khoa, self.db:
            for path, path_key, ket in cac_file:
                fid = self.db.execute('INSERT INTO file(scan_id, path, path_key, status, reason, images, nguon_id) VALUES(?, ?, ?, ?, ?, ?, ?)',
                                      (scan_id, path, path_key, ket['status'], ket['reason'], ket.get('images', 0), nguon)).lastrowid
                self.db.executemany('INSERT INTO finding(file_id, kind, masked, value_key, place, confidence, why) VALUES(?, ?, ?, ?, ?, ?, ?)',
                                    [(fid, f['kind'], f['masked'], f['value_key'], f['place'], f['confidence'], f['why']) for f in ket.get('findings', ())])
                self.db.executemany('INSERT INTO file_kind(file_id, kind, total) VALUES(?, ?, ?)', [(fid, k, n) for k, n in ket.get('counts', {}).items()])
                self._tinh_lai(fid)

    def them_nguon(self, scan_id, may, root, started):
        return self._ghi('INSERT INTO nguon(scan_id, may, root, started) VALUES(?, ?, ?, ?)', scan_id, may, root, started)

    def bo_nguon(self, nguon):
        """Bỏ một máy cùng mọi kết quả của nó."""
        self._ghi('DELETE FROM file WHERE nguon_id = ?', nguon)  # database do bản cũ tạo cũng xóa đủ
        self._ghi('DELETE FROM nguon WHERE id = ?', nguon)

    def _tinh_lai(self, fid):
        """Đếm lại sau khi trừ "nhận nhầm" rồi chấm điểm file."""
        self.db.execute(f'''UPDATE file_kind SET
            n = total - (SELECT COUNT(*) FROM finding x JOIN file f ON f.id = x.file_id WHERE x.file_id = file_kind.file_id AND x.kind = file_kind.kind AND {BO}),
            khac = (SELECT COUNT(DISTINCT x.value_key) FROM finding x JOIN file f ON f.id = x.file_id WHERE x.file_id = file_kind.file_id AND x.kind = file_kind.kind AND NOT {BO})
            WHERE file_id = ?''', (fid,))
        self.db.execute('UPDATE file_kind SET n = 0 WHERE file_id = ? AND khac = 0', (fid,))  # các vị trí vượt giới hạn lưu cũng thuộc giá trị đã loại
        diem = risk.score(self.counts(fid))
        self.db.execute('UPDATE file SET score = ?, level = ? WHERE id = ?', (diem, risk.level(diem), fid))

    # --- nhận nhầm
    def mark(self, finding_id, bo, moi_file=False):
        """bo=True: loại giá trị này khỏi điểm và báo cáo; False: khôi phục. Trả về id file, None nếu không có phát hiện."""
        with self.khoa, self.db:
            x = self.db.execute('SELECT x.kind, x.value_key, x.file_id, f.path_key FROM finding x JOIN file f ON f.id = x.file_id WHERE x.id = ?', (finding_id,)).fetchone()
            if not x:
                return None
            if bo:
                self.db.execute('INSERT OR IGNORE INTO ignored VALUES(?, ?, ?)', (x['kind'], x['value_key'], '' if moi_file else x['path_key']))
            else:
                self.db.execute("DELETE FROM ignored WHERE kind = ? AND value_key = ? AND path_key IN (?, '')", (x['kind'], x['value_key'], x['path_key']))
            for (fid,) in self.db.execute('SELECT DISTINCT file_id FROM finding WHERE value_key = ? AND kind = ?', (x['value_key'], x['kind'])).fetchall():
                self._tinh_lai(fid)
            return x['file_id']

    # --- đọc cho giao diện và báo cáo
    def scans(self):
        return self._doc("SELECT s.*, (SELECT COUNT(*) FROM file WHERE scan_id = s.id) AS files, (SELECT COUNT(*) FROM file WHERE scan_id = s.id AND level = 'cao') AS cao FROM scan s ORDER BY id DESC LIMIT 20")

    def scan(self, scan_id):
        return next(iter(self._doc('SELECT * FROM scan WHERE id = ?', scan_id)), None)

    def nguon(self, scan_id):
        """Các máy của một lần gộp, máy không đọc được kết quả lên trước, rồi đến máy có nhiều file rủi ro cao."""
        return self._doc('''SELECT g.*, COUNT(f.id) AS files, COALESCE(SUM(f.level = 'cao'), 0) AS cao, COALESCE(SUM(f.score > 0), 0) AS co, COALESCE(SUM(f.status <> 'ok'), 0) AS chua
            FROM nguon g LEFT JOIN file f ON f.nguon_id = g.id WHERE g.scan_id = ? GROUP BY g.id ORDER BY g.started <> '', cao DESC, co DESC, g.may''', scan_id)

    def by_kind(self, scan_id):
        """{loại: (số phát hiện, số file)}"""
        return {k: (n, f) for k, n, f in self._doc('SELECT kind, SUM(n), COUNT(*) FROM file_kind JOIN file ON file.id = file_id WHERE scan_id = ? AND n > 0 GROUP BY kind', scan_id)}

    def by_level(self, scan_id):
        return dict(tuple(r) for r in self._doc('SELECT level, COUNT(*) FROM file WHERE scan_id = ? GROUP BY level', scan_id))

    def by_status(self, scan_id):
        """[(trạng thái, lý do, số file)]"""
        return [tuple(r) for r in self._doc('SELECT status, reason, COUNT(*) FROM file WHERE scan_id = ? GROUP BY status, reason ORDER BY COUNT(*) DESC', scan_id)]

    def images(self, scan_id):
        return self._doc('SELECT COUNT(*), COALESCE(SUM(images), 0) FROM file WHERE scan_id = ? AND images > 0', scan_id)[0]

    def risky(self, scan_id, kind='', level='', limit=50, offset=0):
        """(các file có phát hiện, xếp từ rủi ro cao nhất, bằng điểm thì file nhiều giá trị hơn lên trước; tổng số file khớp bộ lọc)

        level='bo': các file mà mọi phát hiện đã bị đánh dấu nhận nhầm, để người dùng còn tìm lại và khôi phục được.
        """
        dk = '''FROM file f WHERE scan_id = ? AND CASE ? WHEN '' THEN score > 0 WHEN 'bo' THEN score = 0 ELSE level = ? END
            AND EXISTS(SELECT 1 FROM file_kind k WHERE k.file_id = f.id AND ? IN ('', k.kind) AND (k.n > 0 OR score = 0))'''
        ts = (scan_id, level, level, kind)
        return self._doc(f'SELECT * {dk} ORDER BY score DESC, (SELECT SUM(khac) FROM file_kind k WHERE k.file_id = f.id) DESC, path LIMIT ? OFFSET ?', *ts, limit, offset), self._doc(f'SELECT COUNT(*) {dk}', *ts)[0][0]

    def unread(self, scan_id, limit=50, offset=0, bo_qua=''):
        """(file không đọc được hoặc chỉ đọc được một phần, tổng số). bo_qua: một lý do không cần liệt kê."""
        dk = "FROM file WHERE scan_id = ? AND status <> 'ok' AND reason <> ?"
        return self._doc(f'SELECT * {dk} ORDER BY reason, path LIMIT ? OFFSET ?', scan_id, bo_qua, limit, offset), self._doc(f'SELECT COUNT(*) {dk}', scan_id, bo_qua)[0][0]

    def overview(self, scan_id):
        """Các con số tổng, dùng chung cho dashboard và báo cáo."""
        tt, loai, muc = self.by_status(scan_id), self.by_kind(scan_id), self.by_level(scan_id)
        dem = {s: sum(n for t, _, n in tt if t == s) for s in ('ok', 'partial', 'skipped')}
        ly_do = {}
        for _, r, n in tt:
            if r:
                ly_do[r] = ly_do.get(r, 0) + n
        anh_file, anh = self.images(scan_id)
        return {'files': sum(dem.values()), **dem, 'reasons': sorted(ly_do.items(), key=lambda x: -x[1]), 'kinds': loai, 'levels': muc,
                'found': sum(n for n, _ in loai.values()), 'risky': sum(n for m, n in muc.items() if m), 'images': anh, 'image_files': anh_file,
                'hidden': self.risky(scan_id, level='bo', limit=0)[1]}

    def for_report(self, scan_id):
        """Các con số chỉ báo cáo PDF cần."""
        tu = 'FROM file_kind JOIN file ON file.id = file_id WHERE scan_id = ?'
        ten, vua = self._doc(f'''SELECT COUNT(DISTINCT CASE WHEN x.place IN ('Tên file', 'Tên thư mục', 'Tên bảng') THEN f.id END), COUNT(CASE WHEN x.confidence < 80 THEN 1 END)
            FROM finding x JOIN file f ON f.id = x.file_id WHERE f.scan_id = ? AND NOT {BO}''', scan_id)[0]
        return {'matrix': {(k, m): n for k, m, n in self._doc(f'SELECT kind, level, COUNT(*) {tu} AND n > 0 GROUP BY kind, level', scan_id)},
                'marked': self._doc(f'SELECT COALESCE(SUM(total - n), 0) {tu}', scan_id)[0][0],
                'mixed': len(self._doc(f'SELECT file_id {tu} AND n > 0 GROUP BY file_id HAVING COUNT(*) >= 3', scan_id)),
                'in_name': ten, 'medium': vua,
                'unsupported': [r[0] for r in self._doc("SELECT path FROM file WHERE scan_id = ? AND reason = 'unsupported'", scan_id)]}

    def file(self, file_id):
        return next(iter(self._doc('SELECT * FROM file WHERE id = ?', file_id)), None)

    def kinds(self, file_id):
        return sorted(self._doc('SELECT * FROM file_kind WHERE file_id = ?', file_id), key=lambda k: -BY_KIND[k['kind']].WEIGHT)

    def counts(self, file_id):
        """{loại: số giá trị khác nhau còn được tính}"""
        return {k['kind']: k['khac'] for k in self.kinds(file_id) if k['khac']}

    def findings(self, file, kind='', limit=200, offset=0):
        """(các phát hiện của file; tổng số khớp bộ lọc). Cột bo: 0 còn tính, 1 nhận nhầm trong file này, 2 nhận nhầm ở mọi file."""
        bo = "COALESCE((SELECT MAX(1 + (i.path_key = '')) FROM ignored i WHERE i.value_key = x.value_key AND i.kind = x.kind AND i.path_key IN (?, '')), 0)"
        dk = "FROM finding x WHERE file_id = ? AND (? = '' OR kind = ?)"
        return (self._doc(f'SELECT x.*, {bo} AS bo {dk} ORDER BY id LIMIT ? OFFSET ?', file['path_key'], file['id'], kind, kind, limit, offset),
                self._doc(f'SELECT COUNT(*) {dk}', file['id'], kind, kind)[0][0])
