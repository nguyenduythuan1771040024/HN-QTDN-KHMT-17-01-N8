{
    'name': 'Unified Marketing Hub (Trung Tâm Marketing Hợp Nhất)',
    'version': '20.0.1.0.0',
    'author': 'HN-QTDN-KHMT-17-01-N8',
    'category': 'Marketing',
    'summary': 'Phân hệ Marketing hợp nhất 5 trong 1: Email, SMS/Zalo ZNS, Dynamic Marketing Card, Social & Visual Workflow Automation — liên thông toàn bộ ERP',
    'description': """
Unified Marketing Hub — Phân hệ chủ lực của hệ thống DaiNam Tech ERP (Odoo 20.0 Community & OWL 3):
- Hợp nhất 5 trụ cột Marketing: Email Marketing, SMS/Zalo ZNS, Dynamic Marketing Card (Pillow tiếng Việt + OpenGraph), Social Marketing & Omnichannel Inbox, Visual Workflow Automation.
- Đảm bảo Single Source of Truth với Bán hàng & CRM, Công việc KPI, Nhân sự, Văn bản đi, Trợ lý AI & OCR, Kiểm soát AI DLP, Chatbot CSKH, Tổng quan ERP và Cổng Web Khách hàng.
- Xử lý triệt để ngoại lệ kỹ thuật & pháp lý Việt Nam: Outbox SKIP LOCKED + DLQ, Idempotency UNIQUE, Flow Versioning, Bot Filter, State Priority, GSM-7/UCS-2, Luật 91/2025/QH15 & Nghị định 91/2020/NĐ-CP.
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
        'views/erp_inherit_views.xml',
        'views/mkt_menus.xml',
        'data/demo_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'unified_marketing_hub/static/src/styles/marketing_hub.scss',
            'unified_marketing_hub/static/src/command_center/command_center.xml',
            'unified_marketing_hub/static/src/command_center/command_center.js',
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
