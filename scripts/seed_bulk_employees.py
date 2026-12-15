#!/usr/bin/env python3
"""Tùy chọn sinh thêm nhân viên tên người Việt chân thực (ví dụ lên 100 hoặc 1.000 nhân viên)
cho kiểm thử tải mà không làm chậm lần cài mới mặc định.

Cách dùng trong thư mục gốc dự án:
    venv/bin/python scripts/seed_bulk_employees.py --target 100
    venv/bin/python scripts/seed_bulk_employees.py --target 1000
"""
import argparse
from datetime import date
import random
import subprocess
import sys
import unicodedata


SURNAMES = [
    'Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Huỳnh', 'Phan', 'Vũ', 'Võ',
    'Đặng', 'Bùi', 'Đỗ', 'Hồ', 'Ngô', 'Dương', 'Lý', 'Đinh', 'Trịnh',
    'Đoàn', 'Lương', 'Mai', 'Tạ', 'Chu', 'Tô', 'Vương', 'Nguyễn', 'Trần', 'Lê',
]
MALE_MIDDLES = [
    'Minh', 'Đức', 'Hoàng', 'Quốc', 'Tuấn', 'Gia', 'Công', 'Hải', 'Quang',
    'Xuân', 'Đình', 'Thanh', 'Trọng', 'Mạnh', 'Văn', 'Hữu', 'Tiến', 'Anh', 'Ngọc',
]
MALE_GIVENS = [
    'Quang', 'Anh', 'Nam', 'Bảo', 'Kiệt', 'Huy', 'Tuấn', 'Dũng', 'Khánh', 'Long',
    'Đăng', 'Hải', 'Trường', 'Phúc', 'Sơn', 'Nghĩa', 'Cường', 'Đạt', 'Phong',
    'Thịnh', 'Tùng', 'Hùng', 'Kiên', 'Trung', 'Hiếu', 'Vinh', 'Khoa', 'Bình',
]
FEMALE_MIDDLES = [
    'Thị Thu', 'Thị Mai', 'Ngọc', 'Thảo', 'Thị Lan', 'Thị Thanh', 'Thị Minh',
    'Thị Hồng', 'Thị Bích', 'Phương', 'Thị Kim', 'Khánh', 'Thị Quỳnh', 'Thị Ngọc',
    'Thị Phương', 'Minh', 'Bảo', 'Gia', 'Thùy',
]
FEMALE_GIVENS = [
    'Hà', 'Phương', 'Linh', 'Vy', 'Hương', 'Tâm', 'Châu', 'Nhung', 'Ngọc', 'Thảo',
    'Oanh', 'Huyền', 'Anh', 'Trang', 'Chi', 'Yến', 'Nga', 'Hạnh', 'Dung', 'Lan',
    'My', 'Nhi', 'Quỳnh', 'Tú', 'Vân', 'Ánh', 'Diệp', 'Thư',
]
PROVINCES = [
    'Hà Nội', 'TP. Hồ Chí Minh', 'Đà Nẵng', 'Hải Phòng', 'Cần Thơ', 'Nam Định',
    'Thái Bình', 'Hải Dương', 'Bắc Ninh', 'Quảng Ninh', 'Thanh Hóa', 'Nghệ An',
    'Hà Tĩnh', 'Thừa Thiên Huế', 'Khánh Hòa', 'Lâm Đồng', 'Đồng Nai', 'Vĩnh Phúc',
    'Phú Thọ', 'Ninh Bình', 'Hưng Yên', 'Bắc Giang', 'Thái Nguyên', 'Quảng Nam',
]
PHONE_PREFIXES = ['090', '091', '093', '096', '097', '098', '086', '038', '037']


def slugify(text):
    norm = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in norm.lower() if ch.isalnum())


def build_employees(start_idx, target):
    rng = random.Random(20261216)
    rows = []
    for idx in range(start_idx, target + 1):
        ma = f'NV{idx:04d}'
        surname = rng.choice(SURNAMES)
        is_female = (idx % 2 == 0)
        if is_female:
            mid = rng.choice(FEMALE_MIDDLES)
            given = rng.choice(FEMALE_GIVENS)
        else:
            mid = rng.choice(MALE_MIDDLES)
            given = rng.choice(MALE_GIVENS)
        ho_ten_dem = f'{surname} {mid}'
        year = rng.randint(1984, 2003)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        que = rng.choice(PROVINCES)
        phone = rng.choice(PHONE_PREFIXES) + f'{rng.randint(1000000, 9999999)}'
        initials = ''.join(slugify(part)[:1] for part in ho_ten_dem.split())
        email = f'{slugify(given)}.{initials}{idx}@dainamtech.vn'
        rows.append({
            'ma_dinh_danh': ma,
            'ho_ten_dem': ho_ten_dem,
            'ten': given,
            'ngay_sinh': date(year, month, day).isoformat(),
            'que_quan': que,
            'email': email,
            'so_dien_thoai': phone,
            'trang_thai_lam_viec': 'nghi_viec' if idx % 25 == 0 else 'dang_lam',
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='odoo-wsl.conf')
    parser.add_argument('--db', default='erp_nhom8')
    parser.add_argument('--target', type=int, default=100, help='Tổng số nhân viên mục tiêu (mặc định 100, tối đa 1000)')
    args = parser.parse_args()

    target = max(30, min(args.target, 1000))
    rows = build_employees(31, target)
    code = f"""
import json
rows = {rows!r}
NV = env['nhan_vien']
existing = set(NV.search([]).mapped('ma_dinh_danh'))
to_create = [r for r in rows if r['ma_dinh_danh'] not in existing]
if to_create:
    NV.create(to_create)
    env.cr.commit()
print(f"Đã có tổng cộng {{NV.search_count([])}} nhân viên (vừa tạo thêm {{len(to_create)}}).")
"""
    proc = subprocess.run(
        [sys.executable, 'odoo-bin.py', 'shell', '-c', args.config, '-d', args.db, '--no-http'],
        input=code,
        text=True,
        check=True,
    )
    return proc.returncode


if __name__ == '__main__':
    raise SystemExit(main())
