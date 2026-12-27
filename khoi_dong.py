"""Điểm vào của bản .exe: mở VN Data Guard trong cửa sổ riêng."""
import multiprocessing
import sys

if __name__ == '__main__':
    multiprocessing.freeze_support()  # tiến trình con đọc file cũng chạy từ chính file .exe này
    from vndataguard import cua_so
    from vndataguard.__main__ import main

    try:
        loi = main(cua_so)
    except Exception as e:  # không có cửa sổ lệnh để in lỗi; chỉ nêu tên lỗi vì thông báo gốc có thể chứa đường dẫn
        loi = f'Phần mềm gặp lỗi và phải dừng ({type(e).__name__}).'
    if loi:
        cua_so.bao(loi, 0x10)
        sys.exit(1)
