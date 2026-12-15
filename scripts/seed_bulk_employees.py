#!/usr/bin/env python3
"""Mở rộng hoặc đồng bộ danh sách nhân viên thật (CCCD 12 chữ số chuẩn Bộ Công An,
tên người Việt tự nhiên khớp giới tính, định dạng ngày dd/MM/yyyy).

Mặc định khi cài module `nhan_su`, post_init_hook đã nạp sẵn 1.000 nhân viên.
Script này dùng khi cần nâng cấp database cũ lên 1.000 nhân viên hoặc kiểm thử tải cao hơn.

Cách dùng trong thư mục gốc dự án:
    venv/bin/python scripts/seed_bulk_employees.py --target 1000
    venv/bin/python scripts/seed_bulk_employees.py --target 2000
"""
import argparse
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='odoo-wsl.conf')
    parser.add_argument('--db', default='erp_nhom8')
    parser.add_argument(
        '--target',
        type=int,
        default=1000,
        help='Tổng số nhân viên mục tiêu (mặc định 1000, tối đa 5000)',
    )
    args = parser.parse_args()

    target = max(30, min(args.target, 5000))
    code = f"""
from odoo.addons.nhan_su.hooks import _configure_vietnamese_date_format, seed_realistic_employees
_configure_vietnamese_date_format(env)
created = seed_realistic_employees(env, target_total={target})
env.cr.commit()
print(f"Tổng số nhân viên hiện tại: {{env['nhan_vien'].search_count([])}} (vừa tạo thêm {{created}}).")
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
