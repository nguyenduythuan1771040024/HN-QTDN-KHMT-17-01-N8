{
    'name': 'Trợ lý AI & OCR',
    'version': '2.0',
    'category': 'Tools',
    'summary': 'Chatbot AI & OCR tích hợp Odoo 20 (Tool Calling, Biểu đồ, Xuất Excel, OCR-to-Record)',
    'author': 'FIT-DNU',
    'depends': ['base', 'base_setup', 'web', 'nhan_su', 'quan_ly_van_ban', 'ai_governance'],
    'data': [
        'security/ir.access.csv',
        'views/ai_assistant_views.xml',
        'views/res_config_settings_view.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ai_assistant/static/src/components/chatbot/chatbot.scss',
            'ai_assistant/static/src/components/chatbot/chatbot.xml',
            'ai_assistant/static/src/components/chatbot/chatbot.js',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
