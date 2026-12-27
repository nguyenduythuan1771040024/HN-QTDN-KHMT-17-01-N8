{
    'name': 'Marketing & Facebook Ads Hub',
    'version': '20.0.2.0.0',
    'author': 'HN-QTDN-KHMT-17-01-N8',
    'category': 'Marketing',
    'summary': 'Facebook Ads 3 tầng & Auto-Post (ưu tiên số 1) + 6 kênh chăm sóc tự động, Vòng lặp tối ưu AI & Cổng Facebook Giả lập :3002',
    'description': """
Unified Marketing & Facebook Ads Hub — DaiNam Tech ERP (Odoo 20.0 Community & OWL 3):
- Ưu tiên số 1: Facebook Ads Manager 3 tầng (Campaign -> Ad Set -> Sponsored Post), Tự động đăng bài hẹn giờ, AI soạn chuỗi bài, Auto-Boost & Quy tắc bảo vệ ngân sách, kết nối 2 chiều Cổng Facebook Giả lập (:3002).
- 6+2 kênh chăm sóc khách hàng: Email SMTP, SMS Brandname, Zalo ZNS, Telegram Bot, Web Push VAPID, In-App Inbox, Discord/Slack Webhook, Dynamic Card 1200x630 & QR UTM.
- Tuân thủ Luật 91/2025/QH15 & Nghị định 91/2020/NĐ-CP.
""",
    'depends': [
        'base',
        'web',
        'mail',
        'nhan_su',
        'quan_ly_van_ban',
        'customer_management',
        'task_management',
        'ai_governance',
        'ai_assistant',
        'chatbot_support',
    ],
    'data': [
        'security/mkt_security.xml',
        'security/ir.access.csv',
        'data/cron_data.xml',
        'views/mkt_campaign_views.xml',
        'views/mkt_segment_channel_views.xml',
        'views/mkt_content_card_views.xml',
        'views/mkt_automation_views.xml',
        'views/mkt_dispatch_compliance_views.xml',
        'views/mkt_social_views.xml',
        'views/mkt_growth_loop_views.xml',
        'views/mkt_fb_ads_views.xml',
        'views/erp_inherit_views.xml',
        'views/mkt_menus.xml',
        'data/demo_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'unified_marketing_hub/static/src/styles/marketing_hub.scss',
            'unified_marketing_hub/static/src/command_center/command_center.xml',
            'unified_marketing_hub/static/src/command_center/command_center.js',
            'unified_marketing_hub/static/src/fb_ads_manager/fb_ads_manager.xml',
            'unified_marketing_hub/static/src/fb_ads_manager/fb_ads_manager.js',
            'unified_marketing_hub/static/src/workflow_builder/workflow_builder.xml',
            'unified_marketing_hub/static/src/workflow_builder/workflow_builder.js',
            'unified_marketing_hub/static/src/studio/studio.xml',
            'unified_marketing_hub/static/src/studio/studio.js',
        ],
    },
    'installable': True,
    'application': True,
    'post_init_hook': 'post_init_hook',
    'license': 'LGPL-3',
}
