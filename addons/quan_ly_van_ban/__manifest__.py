# -*- coding: utf-8 -*-
{
    'name': "Quản Lý Văn Bản (QLVB)",
    'summary': "Quản lý văn bản đến, văn bản đi, loại văn bản và lưu trữ hợp đồng ERP",
    'description': """
        Phân hệ Quản lý Văn bản hành chính & hợp đồng:
        - Quản lý Danh mục Loại văn bản
        - Quản lý Văn bản đến / Văn bản đi kèm số hiệu, ngày ban hành, người xử lý, tệp đính kèm
        - Quy trình duyệt văn bản và liên thông tự động hợp đồng từ Đơn hàng CRM
    """,
    'author': "FIT-DNU / Nhóm 8 KHMT 17-01",
    'website': "https://dainam.edu.vn",
    'category': 'Productivity',
    'license': 'LGPL-3',
    'version': '20.0.1.1.0',
    'depends': ['base', 'mail', 'nhan_su'],
    'data': [
        'security/ir.access.csv',
        'views/van_ban_den.xml',
        'views/van_ban_di.xml',
        'views/loai_van_ban.xml',
        'views/menu.xml',
        'data/demo_data.xml',
    ],
    'application': True,
    'installable': True,
}
