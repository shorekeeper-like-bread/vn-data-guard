// Mỗi lần bấm là một trang mới do server dựng: giữ nguyên chỗ đang cuộn của danh sách file và của bảng vị trí.
for (const ngan of document.querySelectorAll('[data-cuon]')) {
  const cu = sessionStorage.getItem(ngan.dataset.cuon);
  if (cu) ngan.scrollTop = cu;
  else ngan.querySelector('li [aria-current]')?.scrollIntoView({ block: 'nearest' });
  addEventListener('pagehide', () => sessionStorage.setItem(ngan.dataset.cuon, ngan.scrollTop));
}

// Bấm đúp chuột không gửi form hai lần.
let gui = -Infinity;
addEventListener('submit', (e) => {
  if (e.timeStamp - gui < 1000) e.preventDefault();
  else {
    gui = e.timeStamp;
    const nut = e.submitter;
    if (nut?.dataset.cho) {
      nut.nextElementSibling.textContent = nut.dataset.cho;
      nut.disabled = true;
    }
  }
});

// Nút chép: chữ báo kết quả nằm trong thẻ role="status" ngay sau nút.
const hen = new WeakMap();
let bao_cuoi = '';
addEventListener('click', async (e) => {
  const nut = e.target.closest('[data-chep]');
  if (!nut) return;
  const bao = nut.nextElementSibling;
  clearTimeout(hen.get(nut));
  bao.textContent = '';
  let chu = 'Đã chép';
  try {
    await navigator.clipboard.writeText(document.getElementById(nut.dataset.chep).textContent);
  } catch {
    chu = 'Không chép được. Hãy bôi đen đoạn chữ rồi nhấn Ctrl+C.';
  }
  if (chu === bao_cuoi) chu += '\u00A0'; // trình đọc màn hình bỏ qua câu giống hệt câu trước
  bao_cuoi = chu;
  requestAnimationFrame(() => (bao.textContent = chu));
  hen.set(nut, setTimeout(() => (bao.textContent = ''), 4000));
});

// Trang tiến độ. Tắt JavaScript thì thẻ <noscript> tự tải lại trang.
const khung = document.querySelector('[data-status]');
const o = (ten) => khung.querySelector(`[data-${ten}]`);
const so = (n) => n.toLocaleString('vi-VN');

async function hoi() {
  try {
    const tra = await fetch(khung.dataset.status);
    if (!tra.ok) throw new Error();
    const s = await tra.json();
    if (!s.running) return location.reload();
    if (s.total) {
      const thanh = khung.querySelector('progress');
      thanh.max = s.total;
      thanh.value = s.done;
      o('dem').textContent = `${so(s.done)} / ${so(s.total)} ${khung.dataset.vat}`;
    }
    o('thay').textContent = `${so(s.found)} phát hiện`;
    o('file').textContent = s.current;
    o('loi').hidden = true;
  } catch {
    o('loi').hidden = false;
  }
  setTimeout(hoi, 700);
}
if (khung) hoi();
