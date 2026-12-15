# -*- coding: utf-8 -*-
"""Post-init hook cho phân hệ nhan_su:
1. Chuẩn hóa định dạng ngày dd/MM/yyyy (%d/%m/%Y) trên toàn hệ thống Odoo.
2. Nạp tự động đủ 1.000 nhân viên thật (tên người Việt tự nhiên khớp giới tính,
   số CCCD 12 chữ số chuẩn Bộ Công An khớp tỉnh/thế kỷ/giới tính/năm sinh,
   SĐT/email thực tế, phân bổ phòng ban, chức vụ & chứng chỉ).
"""
from datetime import date
import logging
import random
import unicodedata

_logger = logging.getLogger(__name__)

# Bảng mã tỉnh/thành phố chính thức cho 3 chữ số đầu CCCD (Thông tư 07/2016/TT-BCA)
PROVINCES = [
    ('001', 'Hà Nội'),
    ('031', 'Hải Phòng'),
    ('048', 'Đà Nẵng'),
    ('079', 'TP. Hồ Chí Minh'),
    ('092', 'Cần Thơ'),
    ('036', 'Nam Định'),
    ('034', 'Thái Bình'),
    ('030', 'Hải Dương'),
    ('027', 'Bắc Ninh'),
    ('022', 'Quảng Ninh'),
    ('038', 'Thanh Hóa'),
    ('040', 'Nghệ An'),
    ('042', 'Hà Tĩnh'),
    ('046', 'Thừa Thiên Huế'),
    ('056', 'Khánh Hòa'),
    ('068', 'Lâm Đồng'),
    ('075', 'Đồng Nai'),
    ('026', 'Vĩnh Phúc'),
    ('025', 'Phú Thọ'),
    ('037', 'Ninh Bình'),
    ('033', 'Hưng Yên'),
    ('024', 'Bắc Giang'),
    ('019', 'Thái Nguyên'),
    ('049', 'Quảng Nam'),
    ('035', 'Hà Nam'),
    ('074', 'Bình Dương'),
    ('077', 'Bà Rịa - Vũng Tàu'),
    ('010', 'Lào Cai'),
    ('020', 'Lạng Sơn'),
    ('066', 'Đắk Lắk'),
]

SURNAMES = [
    'Nguyễn', 'Nguyễn', 'Nguyễn', 'Nguyễn',
    'Trần', 'Trần', 'Trần',
    'Lê', 'Lê', 'Lê',
    'Phạm', 'Phạm',
    'Hoàng', 'Hoàng',
    'Vũ', 'Vũ',
    'Đặng', 'Bùi', 'Đỗ', 'Hồ', 'Ngô', 'Dương', 'Lý',
    'Phan', 'Võ', 'Huỳnh', 'Đinh', 'Trịnh', 'Đoàn', 'Lương',
    'Mai', 'Tạ', 'Chu', 'Tô', 'Vương', 'Kiều', 'Bạch', 'Cao', 'Trương',
]

MALE_MIDDLES = [
    'Minh', 'Đức', 'Hoàng', 'Quốc', 'Tuấn', 'Gia', 'Công', 'Hải', 'Quang',
    'Xuân', 'Đình', 'Thanh', 'Trọng', 'Mạnh', 'Văn', 'Hữu', 'Tiến', 'Anh',
    'Ngọc', 'Việt', 'Nhật', 'Trung', 'Thế', 'Bảo', 'Khánh', 'Tấn', 'Phúc',
    'Duy', 'Thái', 'Thành', 'Sỹ', 'Huy', 'Xuân', 'Chí',
]

MALE_GIVENS = [
    'Quang', 'Anh', 'Nam', 'Bảo', 'Kiệt', 'Huy', 'Tuấn', 'Dũng', 'Khánh',
    'Long', 'Đăng', 'Hải', 'Trường', 'Phúc', 'Sơn', 'Nghĩa', 'Cường', 'Đạt',
    'Phong', 'Thịnh', 'Tùng', 'Hùng', 'Kiên', 'Trung', 'Hiếu', 'Vinh', 'Khoa',
    'Bình', 'Thắng', 'Lâm', 'Quân', 'Toàn', 'Phát', 'Lộc', 'Khang', 'Triết',
    'Tài', 'Hoàn', 'Hiệp', 'Vũ', 'Hưng', 'Dương', 'Việt', 'Nhân', 'Thiện',
]

FEMALE_MIDDLES = [
    'Thị Thu', 'Thị Mai', 'Ngọc', 'Thảo', 'Thị Lan', 'Thị Thanh', 'Thị Minh',
    'Thị Hồng', 'Thị Bích', 'Phương', 'Thị Kim', 'Khánh', 'Thị Quỳnh', 'Thị Ngọc',
    'Thị Phương', 'Minh', 'Bảo', 'Gia', 'Thùy', 'Thị Thùy', 'Thị Hải', 'Thanh',
    'Hoàng', 'Tuyết', 'Diệu', 'Thị Ánh', 'Thị Mỹ', 'Kiều', 'Nhật', 'An',
]

FEMALE_GIVENS = [
    'Hà', 'Phương', 'Linh', 'Vy', 'Hương', 'Tâm', 'Châu', 'Nhung', 'Ngọc',
    'Thảo', 'Oanh', 'Huyền', 'Anh', 'Trang', 'Chi', 'Yến', 'Nga', 'Hạnh',
    'Dung', 'Lan', 'My', 'Nhi', 'Quỳnh', 'Tú', 'Vân', 'Ánh', 'Diệp', 'Thư',
    'Trâm', 'Hân', 'Tiên', 'Uyên', 'Ngân', 'Trinh', 'Hiền', 'Hoa', 'Giang',
    'Ly', 'Quyên', 'Diễm', 'Duyên', 'Loan', 'Phượng', 'Thúy', 'Mai',
]

PHONE_PREFIXES = [
    '090', '091', '093', '094', '096', '097', '098',
    '086', '088', '089', '038', '037', '035', '070', '079',
]

CERT_NOTES = [
    'Đại học Bách khoa Hà Nội',
    'Đại học Công nghệ - ĐHQGHN',
    'Đại học Đại Nam - Khoa CNTT',
    'Đại học Kinh tế Quốc dân',
    'Đại học FPT Hà Nội',
    'Học viện Công nghệ Bưu chính Viễn thông',
    'Đại học Khoa học Tự nhiên TP.HCM',
    'Cấp năm 2024 - Còn hiệu lực',
    'Cấp năm 2025 - Loại Khá/Giỏi',
]


def _slugify(text):
    norm = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in norm.lower() if ch.isalnum())


def generate_cccd(province_code, birth_year, is_female, rng, used_cccds):
    """Sinh số CCCD 12 chữ số chuẩn Bộ Công An Việt Nam:
    [3 số mã tỉnh][1 số thế kỷ + giới tính][2 số năm sinh][6 số định danh duy nhất]
    """
    if birth_year < 2000:
        century_gender = '1' if is_female else '0'
    else:
        century_gender = '3' if is_female else '2'
    yy = f'{birth_year % 100:02d}'
    prefix = f'{province_code}{century_gender}{yy}'
    while True:
        suffix = f'{rng.randint(1000, 999999):06d}'
        cccd = prefix + suffix
        if cccd not in used_cccds:
            used_cccds.add(cccd)
            return cccd


def _configure_vietnamese_date_format(env):
    """Đảm bảo toàn hệ thống Odoo hiển thị ngày chuẩn Việt Nam dd/MM/yyyy (VD: 28/11/2005)."""
    Lang = env['res.lang'].sudo().with_context(active_test=False)
    for code in ('en_US', 'vi_VN'):
        lang = Lang.search([('code', '=', code)], limit=1)
        if lang and lang.date_format != '%d/%m/%Y':
            lang.write({'date_format': '%d/%m/%Y', 'time_format': '%H:%M:%S'})


def seed_realistic_employees(env, target_total=1000):
    """Nạp đủ `target_total` nhân viên thật (mặc định 1.000) một lần duy nhất bằng batch ORM."""
    NV = env['nhan_vien'].sudo()
    current_count = NV.search_count([])
    if current_count >= target_total:
        return 0

    existing_recs = NV.search([])
    existing_cccds = set(existing_recs.mapped('ma_dinh_danh'))
    existing_emails = set(e.lower() for e in existing_recs.mapped('email') if e)
    existing_phones = set(p for p in existing_recs.mapped('so_dien_thoai') if p)

    rng = random.Random(20261128)
    needed = target_total - current_count
    emp_vals = []

    for i in range(needed):
        is_female = (rng.random() < 0.46)
        surname = rng.choice(SURNAMES)
        if is_female:
            mid = rng.choice(FEMALE_MIDDLES)
            given = rng.choice(FEMALE_GIVENS)
        else:
            mid = rng.choice(MALE_MIDDLES)
            given = rng.choice(MALE_GIVENS)
        ho_ten_dem = f'{surname} {mid}'

        # Phân bố độ tuổi thực tế 21 - 54 (bao gồm Gen Z sinh 2000-2005 như 28/11/2005)
        birth_year = rng.choices(
            population=list(range(1972, 2006)),
            weights=[1 if y < 1982 else (3 if y < 1990 else (6 if y < 2000 else 5)) for y in range(1972, 2006)],
            k=1,
        )[0]
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        birth_date = date(birth_year, month, day)

        prov_code, prov_name = rng.choice(PROVINCES)
        cccd = generate_cccd(prov_code, birth_year, is_female, rng, existing_cccds)

        # Sinh SĐT di động Việt Nam không trùng
        while True:
            phone = rng.choice(PHONE_PREFIXES) + f'{rng.randint(1000000, 9999999)}'
            if phone not in existing_phones:
                existing_phones.add(phone)
                break

        # Sinh email tự nhiên theo họ tên (VD: linh.ntm99@dainamtech.vn)
        initials = ''.join(_slugify(p)[:1] for p in ho_ten_dem.split() if p)
        base_local = f'{_slugify(given)}.{initials}'
        email = f'{base_local}{birth_year % 100:02d}@dainamtech.vn'
        counter = 2
        while email in existing_emails:
            email = f'{base_local}{birth_year % 100:02d}{counter}@dainamtech.vn'
            counter += 1
        existing_emails.add(email)

        emp_vals.append({
            'ma_dinh_danh': cccd,
            'ho_ten_dem': ho_ten_dem,
            'ten': given,
            'gioi_tinh': 'nu' if is_female else 'nam',
            'ngay_sinh': birth_date,
            'que_quan': prov_name,
            'email': email,
            'so_dien_thoai': phone,
            'trang_thai_lam_viec': 'nghi_viec' if (i % 24 == 23) else 'dang_lam',
        })

    new_emps = NV.create(emp_vals)

    # Phân bổ Lịch sử công tác & Chứng chỉ cho nhân viên mới tạo
    don_vis = env['don_vi'].sudo().search([('ma_don_vi', '!=', 'BGD')])
    chuc_vus = {cv.ma_chuc_vu: cv.id for cv in env['chuc_vu'].sudo().search([])}
    chung_chis = env['chung_chi_bang_cap'].sudo().search([]).ids

    dept_role_map = {
        'PKD': chuc_vus.get('CVKD'),
        'PKT': chuc_vus.get('KSPM'),
        'PTK': chuc_vus.get('CVTK'),
        'PHC': chuc_vus.get('CVKT'),
        'PTC': chuc_vus.get('CVKT'),
    }
    fallback_cv = chuc_vus.get('KSPM') or next(iter(chuc_vus.values()), False)

    lsct_vals = []
    cc_vals = []
    if don_vis and fallback_cv:
        dv_list = list(don_vis)
        for idx, emp in enumerate(new_emps):
            dv = dv_list[idx % len(dv_list)]
            cv_id = dept_role_map.get(dv.ma_don_vi) or fallback_cv
            if idx % 35 == 0 and chuc_vus.get('PP'):
                cv_id = chuc_vus['PP']
            lsct_vals.append({
                'nhan_vien_id': emp.id,
                'don_vi_id': dv.id,
                'chuc_vu_id': cv_id,
                'loai_chuc_vu': 'Chính',
            })
            if chung_chis and idx % 3 != 0:
                cc_vals.append({
                    'nhan_vien_id': emp.id,
                    'chung_chi_bang_cap_id': rng.choice(chung_chis),
                    'ghi_chu': rng.choice(CERT_NOTES),
                })

    if lsct_vals:
        env['lich_su_cong_tac'].sudo().create(lsct_vals)
    if cc_vals:
        env['danh_sach_chung_chi_bang_cap'].sudo().create(cc_vals)

    _logger.info("Đã nạp hoàn tất %d nhân viên thật (tổng hệ thống: %d nhân viên).", len(new_emps), NV.search_count([]))
    return len(new_emps)


def post_init_hook(env):
    _configure_vietnamese_date_format(env)
    seed_realistic_employees(env, target_total=1000)
