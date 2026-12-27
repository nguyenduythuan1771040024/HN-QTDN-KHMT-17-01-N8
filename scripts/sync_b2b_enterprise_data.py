# -*- coding: utf-8 -*-
"""
Idempotent B2B Enterprise Software Data Synchronization for DaiNam Tech ERP (erp_nhom8).
Run via:
    venv/bin/python odoo-bin.py shell -c odoo-wsl.conf -d erp_nhom8 --no-http < scripts/sync_b2b_enterprise_data.py

Safely preserves:
- All 1,000 nhan_vien records & CCCD IDs
- Customer portal usernames/password_hash/JWT tokens
- .mkt.env.local live channel credentials
"""
from datetime import datetime, timedelta

print("=== [1/8] Syncing 6 Unified B2B Product Categories ===")
Cat = env['khach_hang.product.category'].sudo()
cat_specs = [
    ('customer_management.category_erp', 'ERP',
     'Hệ thống hoạch định nguồn lực doanh nghiệp: ERP tổng thể, kho vận WMS và kế toán TT200'),
    ('customer_management.category_crm', 'CRM',
     'Giải pháp quản trị khách hàng 360°, bán hàng B2B và dự báo rời bỏ AI'),
    ('customer_management.category_marketing_ai', 'Marketing & AI',
     'Tự động hóa Facebook Ads, Marketing Hub 6 kênh, Chatbot CSKH và Trợ lý AI bảo mật DLP'),
    ('customer_management.category_website', 'HRM & Văn bản số',
     'Quản trị nhân sự 1.000+ hồ sơ, điều phối công việc KPI và quản lý văn bản hợp đồng số QLVB'),
    ('customer_management.category_ecommerce', 'E-Commerce & POS',
     'Cổng thương mại điện tử B2B, đặt hàng đại lý và hệ thống POS chuỗi liên thông kho ERP'),
    ('customer_management.category_mobile_app', 'Mobile & Cloud',
     'Ứng dụng điều hành ERP di động, Field-Sales và hạ tầng Private Cloud bảo mật'),
]
cat_map = {}
for xmlid, name, desc in cat_specs:
    rec = env.ref(xmlid, raise_if_not_found=False)
    if not rec:
        rec = Cat.search([('name', '=', name)], limit=1)
    if rec:
        rec.write({'name': name, 'description': desc})
    else:
        rec = Cat.create({'name': name, 'description': desc})
        mod, xname = xmlid.split('.')
        env['ir.model.data'].sudo().create({
            'module': mod, 'name': xname, 'model': 'khach_hang.product.category',
            'res_id': rec.id, 'noupdate': True,
        })
    cat_map[name] = rec
print("  Categories:", [c.name for c in Cat.search([])])

print("=== [2/8] Syncing 15 B2B Enterprise Software Solutions ===")
Prod = env['khach_hang.product'].sudo()
prod_specs = [
    ('customer_management.product_ecommerce_fashion', 'Cổng Thương Mại Điện Tử B2B Omnichannel', 'E-Commerce & POS', 24_000_000, 6, 2,
     'Cổng bán hàng doanh nghiệp và đại lý B2B tích hợp bảng giá sỉ, thanh toán VNPay/MoMo và đồng bộ tồn kho ERP thời gian thực.'),
    ('customer_management.product_restaurant_website', 'Cổng Khách Hàng & Đại Lý B2B Self-Service', 'E-Commerce & POS', 16_000_000, 9, 3,
     'Cổng tra cứu đơn hàng, công nợ, hóa đơn điện tử và hộp thư thông báo đa kênh bảo mật JWT kết nối thẳng Odoo 20.'),
    ('customer_management.product_real_estate_portal', 'DaiNam Enterprise ERP Suite 2026', 'ERP', 45_000_000, 1, 2,
     'Gói ERP tổng thể hợp nhất Marketing & Ads, CRM 360°, Kho vận, Công nợ, Nhân sự, Văn bản QLVB và Trợ lý AI DLP.'),
    ('customer_management.product_food_delivery_app', 'Ứng Dụng Mobile Điều Hành ERP (iOS & Android)', 'Mobile & Cloud', 35_000_000, 2, 3,
     'Ứng dụng di động dành cho Ban lãnh đạo phê duyệt đơn hàng, văn bản, xem KPI doanh thu và cảnh báo công nợ mọi lúc.'),
    ('customer_management.product_fitness_app', 'Ứng Dụng Mobile Đội Ngũ Kinh Doanh Field-Sales', 'Mobile & Cloud', 19_000_000, 7, 2,
     'App di động cho đội sales check-in khách hàng, tạo báo giá nhanh, tra cứu tồn kho và đồng bộ trực tiếp về CRM.'),
    ('customer_management.product_learning_platform', 'Unified Marketing Hub & Facebook Ads Automation', 'Marketing & AI', 26_000_000, 8, 2,
     'Quản lý Facebook Ads 3 tầng, Auto-Post Fanpage, 6 kênh chăm sóc (Email/SMS/ZNS/Telegram/Push/In-App), CAPI và tối ưu ROAS/MER.'),
    ('customer_management.product_crm_system', 'DaiNam CRM 360° & Dự Báo Rời Bỏ AI', 'CRM', 18_000_000, 10, 3,
     'Quản lý phễu khách hàng tiềm năng B2B, chấm điểm Lead tự động, dự báo Churn Risk AI và gợi ý bán chéo Next-Best-Product.'),
    ('customer_management.product_inventory_erp', 'ERP Quản Trị Kho Vận & Chuỗi Cung Ứng (WMS)', 'ERP', 22_000_000, 2, 3,
     'Quản lý xuất nhập tồn theo lô/mã vạch, định mức an toàn và AI dự báo số ngày hết hàng & đề xuất nhập kho 90 ngày.'),
    ('customer_management.product_hotel_booking', 'Chatbot CSKH AI & Tự Động Học Tri Thức (KB)', 'Marketing & AI', 15_000_000, 9, 2,
     'Trợ lý CSKH 24/7 trên cổng Web và Facebook Inbox, tự nhận diện khiếu nại và đề xuất bổ sung Kho Tri thức tự động.'),
    ('customer_management.product_social_network', 'Trợ Lý AI Doanh Nghiệp, Vision OCR & Bảo Mật DLP', 'Marketing & AI', 32_000_000, 5, 2,
     'Trợ lý AI tra cứu ERP đa phân hệ, trích xuất PDF/OCR giấy tờ, chặn Prompt Injection, che PII/CCCD và Audit Log bất biến.'),
    ('customer_management.product_pos_system', 'Giải Pháp POS Chuỗi Cửa Hàng Liên Thông Kho ERP', 'E-Commerce & POS', 14_000_000, 10, 4,
     'Phần mềm bán hàng đa chi nhánh hỗ trợ hóa đơn điện tử, mã vạch và đồng bộ trừ kho tức thời về hệ thống ERP trung tâm.'),
    ('customer_management.product_task_management', 'Nền Tảng Điều Phối Dự Án & Giao Việc KPI', 'HRM & Văn bản số', 12_000_000, 11, 3,
     'Kanban kéo-thả, tự sinh đầu việc từ đơn hàng & chiến dịch, AI gợi ý người phụ trách tối ưu và cảnh báo sớm trễ hạn.'),
    ('customer_management.product_blog_cms', 'Hệ Thống Quản Trị Văn Bản & Hợp Đồng Số (QLVB)', 'HRM & Văn bản số', 14_000_000, 12, 4,
     'Số hóa văn bản đến/đi, AI trích xuất PDF tạo công việc 1 chạm và tự động lưu vết quyết định phê duyệt ngân sách Marketing.'),
    ('customer_management.product_appointment_booking', 'Hệ Thống Quản Trị Nhân Sự HRM (1.000+ Hồ Sơ)', 'HRM & Văn bản số', 20_000_000, 9, 3,
     'Chuẩn hóa hồ sơ nhân sự CCCD 12 số, lịch sử công tác, chứng chỉ, phân quyền RBAC và liên kết trực tiếp bảng đánh giá KPI.'),
    ('customer_management.product_accounting_software', 'Phần Mềm Kế Toán & Hóa Đơn Điện Tử (TT200)', 'ERP', 28_000_000, 6, 2,
     'Kế toán doanh nghiệp chuẩn Thông tư 200/133, quản lý công nợ phải thu, báo cáo tài chính và tích hợp hóa đơn điện tử VAT.'),
]
for xmlid, name, cname, price, stock, thresh, desc in prod_specs:
    rec = env.ref(xmlid, raise_if_not_found=False)
    if rec:
        rec.write({
            'name': name,
            'category_id': cat_map[cname].id,
            'price': price,
            'stock_quantity': stock,
            'stock_alert_threshold': thresh,
            'description': desc,
        })
print(f"  Synced {len(prod_specs)} B2B products.")

print("=== [3/8] Syncing B2B Leads (0 clothing/food/electronics) ===")
Lead = env['khach_hang.potential_customer'].sudo()
lead_specs = [
    ('customer_management.lead_01', 'erp', 'Quan tâm gói ERP Quản trị Kho vận (WMS) và Kế toán công nợ cho 3 tổng kho Bắc - Nam.'),
    ('customer_management.lead_02', 'crm', 'Cần triển khai DaiNam CRM 360° quản lý lịch hẹn và tự động nhắc tái khám qua Zalo ZNS.'),
    ('customer_management.lead_03', 'ecommerce', 'Tìm hiểu Cổng Thương mại điện tử B2B Omnichannel đồng bộ bảng giá đại lý và tồn kho ERP.'),
    ('customer_management.lead_04', 'hrm_office', 'Nhu cầu triển khai Quản trị Nhân sự HRM và số hóa Văn bản hợp đồng đại lý QLVB toàn quốc.'),
    ('customer_management.lead_05', 'ecommerce', 'Đề xuất triển khai Giải pháp POS chuỗi 12 showroom liên thông Kho ERP trung tâm.'),
    ('customer_management.lead_06', 'marketing_ai', 'Tham khảo gói Unified Marketing Hub chạy Facebook Ads tự động kết hợp Chatbot CSKH AI 24/7.'),
]
for xmlid, ptype, notes in lead_specs:
    rec = env.ref(xmlid, raise_if_not_found=False)
    if rec:
        rec.with_context(skip_mkt_automation=True).write({'product_type': ptype, 'notes': notes})

# Catch any stray legacy values in DB via SQL + ORM
env.cr.execute("""
    UPDATE khach_hang_potential_customer
    SET product_type = CASE product_type
        WHEN 'clothing' THEN 'ecommerce'
        WHEN 'food' THEN 'hrm_office'
        WHEN 'electronics' THEN 'marketing_ai'
        ELSE product_type
    END
    WHERE product_type IN ('clothing', 'food', 'electronics');
""")
print("  Fixed legacy lead rows:", env.cr.rowcount)

print("=== [4/8] Syncing Feedbacks, Tasks & Documents Branding (DaiNam Tech) ===")
Fb = env['khach_hang.feedback'].sudo()
for fb in Fb.search([]):
    if fb.answer and 'DaiNam Digital Solutions' in fb.answer:
        fb.with_context(skip_feedback_email=True).write({
            'answer': fb.answer.replace('DaiNam Digital Solutions', 'DaiNam Tech')
        })
fb1 = env.ref('customer_management.fb_01', raise_if_not_found=False)
if fb1:
    fb1.with_context(skip_feedback_email=True).write({
        'question': 'Cổng Thương mại điện tử B2B chạy rất mượt, đồng bộ kho ERP nhanh và đội kỹ thuật DaiNam Tech hỗ trợ nhiệt tình.',
        'answer': 'Cảm ơn quý công ty FashionHub đã tin tưởng đồng hành cùng DaiNam Tech!',
    })
fb3 = env.ref('customer_management.fb_03', raise_if_not_found=False)
if fb3:
    fb3.with_context(skip_feedback_email=True).write({
        'question': 'Tiến độ phản hồi báo giá gói Nhân sự HRM hơi chậm, chúng tôi cần chốt kế hoạch triển khai trước tuần sau.',
    })
fb4 = env.ref('customer_management.fb_04', raise_if_not_found=False)
if fb4:
    fb4.with_context(skip_feedback_email=True).write({
        'question': 'Đơn hàng Ứng dụng Mobile điều hành ERP trước đó bị hủy do chưa thống nhất được thời gian bàn giao.',
    })
fb5 = env.ref('customer_management.fb_05', raise_if_not_found=False)
if fb5:
    fb5.with_context(skip_feedback_email=True).write({
        'question': 'Khi nào bàn giao thêm mẫu kịch bản Facebook Ads tự động trong gói Unified Marketing Hub?',
        'answer': 'Tính năng đang trong giai đoạn kiểm thử UAT và dự kiến bàn giao vào thứ Sáu tuần này.',
    })
fb8 = env.ref('customer_management.fb_08', raise_if_not_found=False)
if fb8:
    fb8.with_context(skip_feedback_email=True).write({
        'question': 'Cần tư vấn nâng cấp thêm gói Chatbot CSKH AI kết nối hộp thư Facebook Fanpage của khách sạn.',
    })

Task = env['task.management.task'].sudo()
task_renames = {
    1: 'Triển khai Cổng Thương mại Điện tử B2B cho FashionHub',
    2: 'Triển khai Cổng Đại lý B2B Self-Service cho Chuỗi Nhà hàng Hương Việt',
    4: 'Triển khai DaiNam Enterprise ERP Suite 2026 cho Vina Land',
    5: 'Triển khai Unified Marketing Hub & Facebook Ads cho Edu Pro',
    6: 'Khắc phục lỗi thông báo iOS 18 trên App Field-Sales Fitness Pro',
    7: 'Tích hợp Chatbot CSKH AI cho Golden Coast Hotel',
    8: 'Hoàn thiện đặc tả API App Điều hành ERP (iOS & Android)',
    9: 'Cài đặt ERP Quản trị Kho vận (WMS) cho MiniMart Việt Nam',
    11: 'Triển khai Hệ thống Nhân sự HRM cho Beauty Queen Spa',
    12: 'Bàn giao Phần mềm Kế toán TT200 cho ACC Solutions',
    13: 'Triển khai DaiNam CRM 360° cho Tech Startup Việt Nam',
    14: 'Cài đặt Nền tảng Giao việc KPI cho Tech Startup',
    15: 'Triển khai Trợ lý AI & Bảo mật DLP cho Tech Startup',
}
for tid, tname in task_renames.items():
    t = Task.browse(tid).exists()
    if t:
        t.with_context(skip_mkt_automation=True).write({'name': tname})

Vbd = env['van_ban_den'].sudo()
vbd_updates = {
    5: 'Biên bản nghiệm thu Cổng Thương mại điện tử B2B FashionHub',
    4: 'Thư mời chào giá nâng cấp Enterprise ERP Suite Vina Land GĐ 2',
}
for vid, vname in vbd_updates.items():
    v = Vbd.browse(vid).exists()
    if v:
        v.write({'ten_van_ban': vname})

Vbdi = env['van_ban_di'].sudo()
vbdi_updates = {
    1: 'Hợp đồng triển khai Cổng Thương mại điện tử B2B Thời trang FashionHub',
    2: 'Hợp đồng cung cấp Cổng Đại lý B2B & Hệ thống POS Chuỗi Nhà hàng Hương Việt',
    4: 'Hợp đồng triển khai Unified Marketing Hub & Facebook Ads cho Edu Pro',
    5: 'Báo giá triển khai ERP Quản trị Kho vận (WMS) & POS cho Chuỗi MiniMart',
    6: 'Biên bản bàn giao Phần mềm Kế toán TT200 cho ACC Solutions',
    8: 'Dự thảo Báo giá nâng cấp Enterprise ERP Suite Vina Land Giai đoạn 2',
}
for vid, vname in vbdi_updates.items():
    v = Vbdi.browse(vid).exists()
    if v:
        v.write({'ten_van_ban': vname})

print("=== [5/8] Ensuring HR Department 'Phòng Marketing & Tăng trưởng Số' & Recomputing Current Dept/Role ===")
DonVi = env['don_vi'].sudo()
pmkt = env.ref('nhan_su.dv_pmkt', raise_if_not_found=False)
if not pmkt:
    pmkt = DonVi.search([('ma_don_vi', '=', 'PMKT')], limit=1)
if not pmkt:
    pmkt = DonVi.create({'ma_don_vi': 'PMKT', 'ten_don_vi': 'Phòng Marketing & Tăng trưởng Số'})
    env['ir.model.data'].sudo().create({
        'module': 'nhan_su', 'name': 'dv_pmkt', 'model': 'don_vi',
        'res_id': pmkt.id, 'noupdate': True,
    })

# Assign a few core marketing staff into Phòng Marketing & Tăng trưởng Số if none yet
Lsct = env['lich_su_cong_tac'].sudo()
if Lsct.search_count([('don_vi_id', '=', pmkt.id)]) == 0:
    nv_mkt = env['nhan_vien'].sudo().search([('id', 'in', [7, 8, 9, 10, 11])])
    cv_tp = env['chuc_vu'].sudo().search([('ma_chuc_vu', '=', 'TP')], limit=1)
    cv_kd = env['chuc_vu'].sudo().search([('ma_chuc_vu', '=', 'CVKD')], limit=1)
    for idx, nv in enumerate(nv_mkt):
        existing_main = Lsct.search([('nhan_vien_id', '=', nv.id), ('loai_chuc_vu', '=', 'Chính')], limit=1)
        if existing_main:
            existing_main.write({'don_vi_id': pmkt.id, 'chuc_vu_id': cv_tp.id if idx == 0 else cv_kd.id})
        else:
            Lsct.create({
                'nhan_vien_id': nv.id, 'don_vi_id': pmkt.id,
                'chuc_vu_id': cv_tp.id if idx == 0 else cv_kd.id,
                'loai_chuc_vu': 'Chính',
            })

# Force recompute stored current dept/role on all employees
all_nvs = env['nhan_vien'].sudo().search([])
if 'don_vi_hien_tai_id' in all_nvs._fields:
    all_nvs._compute_cong_tac_hien_tai()
print(f"  Recomputed current dept/role for {len(all_nvs)} employees.")

print("=== [6/8] Fixing Campaign #4 Budget & Syncing Chatbot KB ===")
camp_guard = env.ref('unified_marketing_hub.mkt_campaign_budget_guard', raise_if_not_found=False)
if camp_guard:
    camp_guard.write({
        'budget': 35_000_000.0,
        'state': 'pending_approval',
        'description': 'Chiến dịch minh họa cơ chế Budget Guardrail — tự động khóa chờ Quản lý phê duyệt 2 lớp trước khi phát hành.',
    })

kb1 = env.ref('chatbot_support.kb_faq_1', raise_if_not_found=False)
if kb1:
    kb1.write({
        'content': (
            '<p>Công ty Giải pháp Phần mềm DaiNam Tech làm việc từ <strong>Thứ 2 đến Thứ 6: 08:00 – 18:00</strong> '
            'và <strong>Thứ 7: 08:00 – 12:00</strong> (nghỉ trưa 12:00 – 13:30).</p>'
            '<p>Tổng đài hỗ trợ kỹ thuật khẩn cấp hoạt động <strong>08:00 – 21:00 tất cả các ngày trong tuần</strong> '
            'qua hotline 1900 636 828.</p>'
        ),
    })
kb5 = env.ref('chatbot_support.kb_faq_5', raise_if_not_found=False)
if kb5:
    kb5.write({
        'name': 'Thông tin liên hệ DaiNam Tech',
        'content': (
            '<h3>Thông tin liên hệ chính thức</h3><ul>'
            '<li><strong>Đơn vị:</strong> Công ty Cổ phần Giải pháp Phần mềm DaiNam Tech</li>'
            '<li><strong>Địa chỉ:</strong> Tầng 6, Tòa nhà Sông Đà, Đường Phạm Hùng, Phường Mỹ Đình 1, Quận Nam Từ Liêm, TP. Hà Nội</li>'
            '<li><strong>Hotline:</strong> 1900 636 828 (08:00 – 21:00 hàng ngày)</li>'
            '<li><strong>Điện thoại văn phòng:</strong> 024 7306 8288</li>'
            '<li><strong>Email CSKH:</strong> cskh@dainamtech.vn | <strong>Kinh doanh:</strong> kinhdoanh@dainamtech.vn</li></ul>'
        ),
    })

# Sync all 15 B2B products into Chatbot Knowledge Base
all_prods = Prod.search([])
if hasattr(all_prods, '_sync_chatbot_kb_products'):
    all_prods._sync_chatbot_kb_products()
kb_prod1 = env.ref('chatbot_support.kb_product_1', raise_if_not_found=False)
if kb_prod1:
    kb_prod1.write({
        'name': 'Tổng quan 6 nhóm Giải pháp Phần mềm B2B DaiNam Tech',
        'keywords': 'erp, crm, marketing, facebook ads, ai, dlp, hrm, qlvb, ecommerce, pos, mobile, cloud, báo giá, giải pháp',
        'content': (
            '<h3>Hệ sinh thái 6 nhóm giải pháp B2B của DaiNam Tech</h3><ul>'
            '<li><strong>ERP:</strong> DaiNam Enterprise ERP Suite 2026 (45tr), Kho vận WMS (22tr), Kế toán TT200 (28tr).</li>'
            '<li><strong>CRM:</strong> DaiNam CRM 360° &amp; Dự báo rời bỏ AI (18tr).</li>'
            '<li><strong>Marketing &amp; AI:</strong> Unified Marketing Hub &amp; Facebook Ads Automation (26tr), Trợ lý AI &amp; DLP (32tr), Chatbot CSKH AI (15tr).</li>'
            '<li><strong>HRM &amp; Văn bản số:</strong> Quản trị Nhân sự HRM 1.000+ (20tr), Giao việc KPI (12tr), Văn bản QLVB (14tr).</li>'
            '<li><strong>E-Commerce &amp; POS:</strong> Cổng TMĐT B2B (24tr), Cổng Đại lý (16tr), POS Chuỗi (14tr).</li>'
            '<li><strong>Mobile &amp; Cloud:</strong> App Điều hành ERP (35tr), App Field-Sales (19tr).</li></ul>'
        ),
    })

print("=== [7/8] Seeding 3-Tier Facebook Ads, Auto-Post & Guardrail Rules ===")
from odoo.addons.unified_marketing_hub.hooks import _seed_facebook_ads_3tier
_seed_facebook_ads_3tier(env)

# Hide unused English base Odoo root menus into Technical/Debug group (safe for upgrades)
no_one = env.ref('base.group_no_one', raise_if_not_found=False)
if no_one:
    for xmlid in ('mail.menu_root_discuss', 'website.menu_website_configuration', 'utm.menu_link_tracker_root', 'base.menu_tests'):
        m = env.ref(xmlid, raise_if_not_found=False)
        if m:
            m.sudo().write({'group_ids': [(6, 0, [no_one.id])]})
    print("  Hidden clutter root menus (Discuss, Website, Link Tracker, Tests) to Debug mode.")

print("=== [8/8] Syncing Churn Risk & Attributed Revenues ===")
env['khach_hang.customer'].sudo()._cron_compute_churn_risk()
env['mkt.campaign'].sudo().sync_stored_attributed_revenues()
env.cr.commit()
print("SYNC_B2B_ENTERPRISE_DATA_COMPLETE_OK")
