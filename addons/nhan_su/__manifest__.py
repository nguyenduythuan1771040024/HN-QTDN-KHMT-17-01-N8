# -*- coding: utf-8 -*-
{
    'name': "Quản Lý Nhân Sự (QLNS)",
    'summary': "Quản lý hồ sơ nhân viên, phòng ban, chức vụ, chứng chỉ và lịch sử công tác",
    'description': """
        Phân hệ Quản lý Nhân sự (Odoo 20):
        - Hồ sơ nhân viên, liên kết tài khoản Odoo
        - Quản lý đơn vị/phòng ban, chức vụ, bằng cấp chứng chỉ và quá trình công tác
        - Bộ dữ liệu nhân sự mẫu chân thực phục vụ liên thông CRM, Công việc & Văn bản
    """,
    'author': "FIT-DNU / Nhóm 8 KHMT 17-01",
    'website': "https://dainam.edu.vn",
    'category': 'Human Resources',
    'license': 'LGPL-3',
    'version': '20.0.1.1.0',
    'depends': ['base'],
    'data': [
        'security/ir.access.csv',
        'views/chuc_vu.xml',
        'views/don_vi.xml',
        'views/nhan_vien.xml',
        'views/lich_su_cong_tac.xml',
        'views/chung_chi_bang_cap.xml',
        'views/danh_sach_chung_chi_bang_cap.xml',
        'views/menu.xml',
        'data/demo_data.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
