{
    'name': 'Bảng Điều Hành Tổng Thể ERP',
    'version': '1.0',
    'author': 'HN-QTDN-KHMT-17-01-N8',
    'category': 'Productivity',
    'summary': 'Executive Dashboard tổng hợp KPI xuyên suốt QLNS, QLVB, CRM/Kho/Công nợ & AI Governance',
    'depends': ['base', 'web', 'nhan_su', 'quan_ly_van_ban', 'customer_management', 'task_management', 'ai_governance', 'ai_assistant'],
    'data': [
        'views/erp_dashboard_views.xml',
        'views/menu_cleanup_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'erp_dashboard/static/lib/three/three.min.js',
            'erp_dashboard/static/src/theme/erp_polish.scss',
            'erp_dashboard/static/src/theme/date_format_patch.js',
            'erp_dashboard/static/src/theme/hero_wave_three.js',
            'erp_dashboard/static/src/theme/style_c_ux.js',
            'erp_dashboard/static/src/dashboard/dashboard.scss',
            'erp_dashboard/static/src/dashboard/dashboard.xml',
            'erp_dashboard/static/src/dashboard/dashboard.js',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
