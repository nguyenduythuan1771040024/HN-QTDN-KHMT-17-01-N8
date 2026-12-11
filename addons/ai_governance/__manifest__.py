{
    'name': 'Kiểm soát & Bảo mật AI (Governance)',
    'version': '1.0',
    'category': 'Security',
    'summary': 'Quy chuẩn bảo mật DLP, Zero-Trust, Audit Log bất biến, Backup trước sửa/xóa, Kiểm tra mật khẩu Admin & Kill Switch cho AI',
    'author': 'FIT-DNU',
    'depends': ['base'],
    'data': [
        'security/ir.access.csv',
        'views/ai_governance_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
