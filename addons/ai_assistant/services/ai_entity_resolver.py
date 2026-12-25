# -*- coding: utf-8 -*-
"""Bộ chuẩn hóa tiếng Việt, nhận diện thực thể đa phân hệ và chống trả lời mơ hồ (Entity Disambiguation)."""
import re
import unicodedata
from odoo import models, api


# Các từ chỉ loại đối tượng / danh từ chung — KHÔNG bao giờ coi là tên riêng thực thể
GENERIC_ENTITY_PHRASES = {
    'nhân viên', 'nhan vien', 'nhân sự', 'nhan su', 'người', 'nguoi', 'ai', 'bạn', 'ban',
    'anh', 'chị', 'chi', 'ông', 'ong', 'bà', 'ba', 'em', 'sếp', 'sep', 'quản lý', 'quan ly',
    'trưởng phòng', 'truong phong', 'giám đốc', 'giam doc', 'kỹ sư', 'ky su', 'chuyên viên', 'chuyen vien',
    'khách hàng', 'khach hang', 'khách', 'khach', 'kh', 'lead', 'tiềm năng', 'tiem nang', 'đối tác', 'doi tac',
    'công ty', 'cong ty', 'doanh nghiệp', 'doanh nghiep', 'đơn vị', 'don vi', 'phòng', 'phong',
    'phòng ban', 'phong ban', 'bộ phận', 'bo phan', 'nhóm', 'nhom', 'team',
    'đơn hàng', 'don hang', 'đơn', 'don', 'hóa đơn', 'hoa don', 'công nợ', 'cong no',
    'sản phẩm', 'san pham', 'dịch vụ', 'dich vu', 'gói', 'goi', 'hàng hóa', 'hang hoa', 'tồn kho', 'ton kho',
    'công việc', 'cong viec', 'task', 'dự án', 'du an', 'kpi', 'tiến độ', 'tien do',
    'văn bản', 'van ban', 'văn bản đến', 'van ban den', 'văn bản đi', 'van ban di',
    'công văn', 'cong van', 'hợp đồng', 'hop dong', 'quyết định', 'quyet dinh',
    'chiến dịch', 'chien dich', 'marketing', 'campaign', 'phễu', 'pheu', 'funnel',
    'dlq', 'consent', 'opt-out', 'dnc', 'utm', 'roi', 'bot', 'email', 'sms', 'zns', 'zalo',
    'social', 'card', 'automation', 'workflow', 'outbox', 'audit', 'backup', 'cache', 'ocr',
    'excel', 'csv', 'biểu đồ', 'bieu do', 'lỗi', 'loi', 'hàng đợi', 'hang doi',
    'hệ thống', 'he thong', 'erp', 'crm', 'qlns', 'qlvb', 'odoo', 'dự án này', 'du an nay',
    'quê quán', 'que quan', 'nhóm tuổi', 'nhom tuoi', 'tuổi', 'tuoi', 'doanh thu', 'doanh so', 'doanh số',
    'báo cáo', 'bao cao', 'thống kê', 'thong ke', 'danh sách', 'danh sach', 'tổng quan', 'tong quan',
    'bảo hành', 'bao hanh', 'thanh toán', 'thanh toan', 'chính sách', 'chinh sach', 'giờ làm việc', 'gio lam viec',
    'liên hệ', 'lien he', 'hỗ trợ', 'ho tro', 'hotline', 'triển khai', 'trien khai', 'đặt hàng', 'dat hang',
    'tất cả', 'tat ca', 'toàn bộ', 'toan bo', 'toàn công ty', 'toan cong ty', 'hiện tại', 'hien tai',
    'quá hạn', 'qua han', 'rủi ro', 'rui ro', 'rủi ro cao', 'rui ro cao', 'rủi ro thấp', 'rui ro thap',
    'churn', 'phản hồi', 'phan hoi', 'tiêu cực', 'tieu cuc', 'tích cực', 'tich cuc',
    'đang làm', 'dang lam', 'nghỉ việc', 'nghi viec', 'đang chạy', 'dang chay', 'chờ duyệt', 'cho duyet',
    'nam', 'nữ', 'nu', 'mới', 'moi', 'cũ', 'cu', 'cao', 'thấp', 'thap', 'trung bình', 'trung binh',
    'quê', 'que', 'tỉnh', 'tinh', 'tháng', 'thang', 'năm', 'tuần', 'tuan', 'ngày', 'ngay',
    'giới tính', 'gioi tinh', 'tồn kho thấp', 'ton kho thap', 'chưa thanh toán', 'chua thanh toan',
    'đã thanh toán', 'da thanh toan', 'đã xác nhận', 'da xac nhan', 'đang giao', 'dang giao',
    'hoàn thành', 'hoan thanh', 'đã hủy', 'da huy', 'nháp', 'nhap', 'chưa xử lý', 'chua xu ly',
    'nguy cơ', 'nguy co', 'phân bổ', 'phan bo', 'kênh', 'kenh', 'sắp hết hàng', 'sap het hang',
    'hôm nay', 'hom nay', 'tháng này', 'thang nay', 'năm nay', 'nam nay', 'gần đây', 'gan day',
    'mới nhất', 'moi nhat', 'tốt nhất', 'tot nhat', 'nhiều nhất', 'nhieu nhat', 'cao nhất', 'cao nhat',
    'thấp nhất', 'thap nhat', 'it nhat', 'ít nhất', 'xuất sắc', 'xuat sac', 'giỏi nhất', 'gioi nhat',
    'hà nội', 'ha noi', 'hồ chí minh', 'ho chi minh', 'tp hcm', 'tphcm', 'đà nẵng', 'da nang',
    'hải phòng', 'hai phong', 'cần thơ', 'can tho', 'nam định', 'nam dinh', 'nghệ an', 'nghe an',
    'thái bình', 'thai binh', 'hải dương', 'hai duong', 'bắc ninh', 'bac ninh', 'quảng ninh', 'quang ninh',
    'thanh hóa', 'thanh hoa', 'hà tĩnh', 'ha tinh', 'huế', 'hue', 'khánh hòa', 'khanh hoa',
    'lâm đồng', 'lam dong', 'đồng nai', 'dong nai', 'bình dương', 'binh duong', 'vĩnh phúc', 'vinh phuc',
    'phú thọ', 'phu tho', 'ninh bình', 'ninh binh', 'hưng yên', 'hung yen', 'bắc giang', 'bac giang',
    'thái nguyên', 'thai nguyen', 'quảng nam', 'quang nam', 'hà nam', 'ha nam', 'lào cai', 'lao cai',
    'lạng sơn', 'lang son', 'đắk lắk', 'dak lak', 'bà rịa', 'vũng tàu',
    'ai', 'gì', 'nào', 'đâu', 'bao nhiêu', 'mấy', 'sao', 'này', 'đó', 'kia', 'của', 'về', 'cho', 'từ', 'trong', 'ở',
}

# Các từ đệm cần cắt khỏi đầu/cuối ứng viên tên thực thể
LEADING_NOISE_WORDS = (
    'cho tôi hỏi', 'cho mình hỏi', 'cho hỏi', 'xin hỏi',
    'cho tôi xem', 'cho mình xem', 'cho xem', 'hãy cho biết', 'cho biết', 'hỏi về',
    'tìm kiếm', 'tra cứu', 'kiểm tra', 'liệt kê', 'thống kê', 'xem giúp', 'xem', 'tìm',
    'thông tin chi tiết', 'thông tin', 'hồ sơ', 'chi tiết', 'kết quả', 'hiệu suất', 'thành tích',
    'công việc', 'task', 'kpi', 'đơn hàng', 'hóa đơn', 'công nợ', 'hợp đồng', 'văn bản',
    'doanh thu', 'doanh số', 'phản hồi', 'rủi ro rời bỏ', 'rủi ro', 'churn',
    'tất cả', 'toàn bộ', 'những', 'các',
    'nhân viên có tên là', 'nhân viên có tên', 'nhân viên tên là', 'nhân viên tên', 'nhân viên',
    'khách hàng có tên là', 'khách hàng có tên', 'khách hàng tên là', 'khách hàng tên', 'khách hàng',
    'người có tên là', 'người có tên', 'người tên là', 'người tên', 'ai tên là', 'ai tên', 'ai có tên',
    'công ty tên', 'công ty', 'sản phẩm tên', 'sản phẩm', 'gói sản phẩm', 'gói',
    'của', 'về', 'cho', 'từ', 'tên là', 'tên', 'bạn', 'anh', 'chị', 'ông', 'bà', 'mr', 'ms',
)

TRAILING_NOISE_PATTERNS = (
    r'\b(?:nào|nao)\s+(?:làm|lam|bán|ban|chốt|chot|giỏi|gioi|tốt|tot|xuất sắc|xuat sac|có|co|hoàn thành|hoan thanh|phụ trách|phu trach|thuộc|thuoc|ở|o|đang|dang|mua|đặt|dat|là|la)\b.*$',
    r'\b(?:làm việc|lam viec|làm|lam|bán hàng|ban hang|bán|ban|chốt đơn|chot don|hoàn thành|hoan thanh|phụ trách|phu trach|mua|đặt|dat|có bao nhiêu|co bao nhieu|có mấy|co may|có những|co nhung|có|co|thuộc phòng|thuoc phong|thuộc đơn vị|thuoc don vi|thuộc|thuoc|ở phòng|o phong|ở đâu|o dau|là ai|la ai|như thế nào|nhu the nao|thế nào|the nao|ra sao|tốt nhất|tot nhat|giỏi nhất|gioi nhat|xuất sắc nhất|xuat sac nhat|cao nhất|cao nhat|nhiều nhất|nhieu nhat)\b.*$',
    r'\b(?:trong công ty|trong hệ thống|hiện tại|gần đây|tháng này|hôm nay|năm nay|không|khong|vậy|vay|nhé|nhe|nhỉ|nhi|đi|di|ạ|a)\b.*$',
)

VIETNAMESE_TONE_MARKS = {'\u0300', '\u0301', '\u0303', '\u0309', '\u0323'}


def strip_accents(text):
    """Bỏ toàn bộ dấu tiếng Việt (kể cả đ/Đ) và chuyển chữ thường."""
    if not text:
        return ''
    s = str(text).replace('đ', 'd').replace('Đ', 'D')
    norm = unicodedata.normalize('NFKD', s)
    return ''.join(ch for ch in norm if not unicodedata.combining(ch)).lower()


def strip_tones_only(text):
    """Chỉ bỏ 5 thanh điệu (sắc/huyền/hỏi/ngã/nặng), GIỮ nguyên phân biệt a/ă/â, e/ê, o/ô/ơ, u/ư, d/đ.
    Nhờ đó 'an' KHÔNG BAO GIỜ khớp nhầm 'ăn' (Đồ Ăn) hay 'ân' (Ân), nhưng 'ha' vẫn khớp 'Hà'."""
    if not text:
        return ''
    norm = unicodedata.normalize('NFKD', str(text).lower())
    filtered = ''.join(ch for ch in norm if ch not in VIETNAMESE_TONE_MARKS)
    return unicodedata.normalize('NFC', filtered)


def has_vietnamese_diacritics(text):
    return any(ord(ch) > 127 for ch in (text or ''))


def tokenize_vn(text, mode='exact'):
    """Tách token từ tiếng Việt theo ranh giới từ chuẩn.
    mode:
      - 'exact': giữ nguyên chữ thường có dấu (VD: 'ăn', 'an', 'quang', 'hà')
      - 'tone_free': bỏ thanh điệu nhưng giữ nguyên nguyên âm/phụ âm (ă, â, đ, ê, ô, ơ, ư)
      - 'ascii': bỏ toàn bộ dấu tiếng Việt
    """
    if not text:
        return []
    s = str(text).lower()
    if mode == 'tone_free':
        s = strip_tones_only(s)
    elif mode == 'ascii':
        s = strip_accents(s)
    return re.findall(r'[^\W_]+', s, flags=re.UNICODE)


def _contains_token_seq(hay_tokens, needle_tokens):
    n = len(needle_tokens)
    if n == 0 or n > len(hay_tokens):
        return False
    for i in range(len(hay_tokens) - n + 1):
        if hay_tokens[i:i + n] == needle_tokens:
            return True
    return False


def match_phrase_tokens(haystack, needle):
    """So khớp cụm từ theo ranh giới từ tiếng Việt (KHÔNG cắt giữa từ như SQL ILIKE '%an%').
    Trả về điểm khớp:
      - 3: khớp nguyên chuỗi (không phân biệt hoa/thường, chuẩn hóa khoảng trắng)
      - 2: khớp chính xác chuỗi token có dấu (VD: 'An' khớp 'Nguyễn Văn An', KHÔNG khớp 'Anh'/'Quang'/'Đồ Ăn')
      - 1: khớp bỏ dấu an toàn (cho cụm >= 2 từ không dấu như 'nguyen minh quang', hoặc từ >= 3 ký tự giữ đúng nguyên âm gốc như 'thang'->'Thắng', 'huong'->'Hương')
      - 0: không khớp
    """
    if not haystack or not needle:
        return 0
    h_norm = ' '.join(str(haystack).strip().lower().split())
    n_norm = ' '.join(str(needle).strip().lower().split())
    if not h_norm or not n_norm:
        return 0
    if h_norm == n_norm:
        return 3

    n_exact = tokenize_vn(n_norm, mode='exact')
    if not n_exact:
        return 0
    h_exact = tokenize_vn(h_norm, mode='exact')
    if _contains_token_seq(h_exact, n_exact):
        return 2

    # Nếu người dùng gõ cụm >= 2 từ (kể cả không dấu hoặc gõ dấu bán phần như "Nguyễn Minh quang")
    if len(n_exact) >= 2:
        n_ascii = tokenize_vn(n_norm, mode='ascii')
        h_ascii = tokenize_vn(h_norm, mode='ascii')
        if _contains_token_seq(h_ascii, n_ascii):
            return 1

    # Nếu là 1 từ đơn không dấu:
    # - Từ >= 3 ký tự (VD: "quang", "thang", "duc"->"Đức", "dat"->"Đạt", "thu"->"Thư", "son"->"Sơn"): khớp ascii nguyên từ
    # - Từ 2 ký tự (VD: "an", "ha", "my"): CHỈ khớp tone-free giữ nguyên nguyên âm gốc (tránh "an" khớp "ăn" / "ân")
    if len(n_exact) == 1 and not has_vietnamese_diacritics(n_norm):
        tok = n_exact[0]
        if len(tok) >= 3:
            n_ascii = tokenize_vn(n_norm, mode='ascii')
            h_ascii = tokenize_vn(h_norm, mode='ascii')
            if _contains_token_seq(h_ascii, n_ascii):
                return 1
        elif len(tok) == 2 and tok != 'an':
            n_tf = tokenize_vn(n_norm, mode='tone_free')
            h_tf = tokenize_vn(h_norm, mode='tone_free')
            if _contains_token_seq(h_tf, n_tf):
                return 1
    return 0


def extract_exact_identifiers(text):
    """Trích xuất các mã định danh duy nhất (CCCD 12 số, Email, SĐT, Mã đơn, Mã chiến dịch, Số hiệu VB)."""
    t = text or ''
    ids = {}
    cccd = re.search(r'(?<!\d)(\d{12})(?!\d)', t)
    if cccd:
        ids['cccd'] = cccd.group(1)
    email = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', t)
    if email:
        ids['email'] = email.group(0).lower()
    phone = re.search(r'(?<!\d)((?:\+84|0)\d{9,10})(?!\d)', t)
    if phone and phone.group(1) != ids.get('cccd'):
        ids['phone'] = phone.group(1)
    order_code = re.search(r'\b((?:ORD|DH)[-/]?\d+)\b', t, flags=re.IGNORECASE)
    if order_code:
        ids['order_code'] = order_code.group(1).upper()
    camp_code = re.search(r'\b(MKT-[A-Z0-9_-]+)\b', t, flags=re.IGNORECASE)
    if camp_code:
        ids['campaign_code'] = camp_code.group(1).upper()
    doc_code = re.search(r'\b((?:VBD|VBDI|QĐ|QD|CV|HD)[-/][A-Z0-9_/-]+)\b', t, flags=re.IGNORECASE)
    if doc_code:
        ids['doc_code'] = doc_code.group(1).upper()
    return ids


def _clean_candidate(raw):
    if not raw:
        return ''
    s = re.sub(r'[?!.,;:"\'()\[\]{}]+', ' ', str(raw))
    s = ' '.join(s.strip().split())
    if not s:
        return ''

    # Cắt các mệnh đề hành động ở cuối
    for pat in TRAILING_NOISE_PATTERNS:
        s = re.sub(pat, '', s, flags=re.IGNORECASE).strip()

    # Cắt các tiền tố nhiễu lặp lại
    changed = True
    while changed and s:
        changed = False
        low = s.lower()
        for pref in LEADING_NOISE_WORDS:
            if low == pref:
                return ''
            if low.startswith(pref + ' '):
                s = s[len(pref):].strip()
                changed = True
                break

    s = ' '.join(s.strip().split())
    if not s:
        return ''
    low = s.lower()
    low_ascii = strip_accents(low)
    if low in GENERIC_ENTITY_PHRASES or low_ascii in GENERIC_ENTITY_PHRASES:
        return ''
    # Loại nếu toàn bộ token đều là từ chung/đếm số
    toks = tokenize_vn(low, mode='exact')
    if not toks or all(t.isdigit() or t in GENERIC_ENTITY_PHRASES or strip_accents(t) in GENERIC_ENTITY_PHRASES for t in toks):
        return ''
    if len(toks) > 6:
        return ''
    return s


class AiEntityResolver(models.AbstractModel):
    _name = 'ai.entity.resolver'
    _description = 'Nhận diện thực thể đa phân hệ & Kiểm soát mơ hồ (Entity Disambiguation)'

    @api.model
    def _get_employee_org_map(self, emp_ids):
        """Lấy phòng ban và chức vụ hiện tại (bản ghi Chính mới nhất) của danh sách nhân viên trong 1 truy vấn."""
        org_map = {}
        has_primary = set()
        if not emp_ids or 'lich_su_cong_tac' not in self.env:
            return org_map
        records = self.env['lich_su_cong_tac'].search([('nhan_vien_id', 'in', list(emp_ids))], order='id desc')
        for r in records:
            eid = r.nhan_vien_id.id
            if eid in has_primary:
                continue
            is_primary = (r.loai_chuc_vu == 'Chính')
            if eid not in org_map or is_primary:
                org_map[eid] = {
                    'don_vi': r.don_vi_id.ten_don_vi if r.don_vi_id else 'Chưa phân phòng',
                    'ma_don_vi': r.don_vi_id.ma_don_vi if r.don_vi_id else '',
                    'chuc_vu': r.chuc_vu_id.ten_chuc_vu if r.chuc_vu_id else 'Chưa rõ',
                }
                if is_primary:
                    has_primary.add(eid)
        return org_map

    @api.model
    def detect_department_filter(self, prompt_text):
        """Nhận diện nếu câu hỏi có chỉ rõ tên/mã phòng ban trong bảng don_vi."""
        if not prompt_text or 'don_vi' not in self.env:
            return False
        low = prompt_text.lower()
        low_ascii = strip_accents(low)
        departments = self.env['don_vi'].search([])
        # Kiểm tra theo tên đầy đủ, mã đơn vị hoặc cụm từ đặc trưng phòng ban
        dept_aliases = {
            'BGD': ('ban giám đốc', 'ban giam doc', 'bgd'),
            'PKD': ('phòng kinh doanh', 'phong kinh doanh', 'kinh doanh', 'pkd'),
            'PKT': ('phòng kỹ thuật', 'phong ky thuat', 'kỹ thuật phần mềm', 'ky thuat phan mem', 'phòng it', 'pkt'),
            'PTK': ('phòng triển khai', 'phong trien khai', 'triển khai', 'chăm sóc khách hàng', 'ptk'),
            'PHC': ('phòng hành chính', 'phong hanh chinh', 'hành chính nhân sự', 'hành chính - nhân sự', 'phc'),
            'PTC': ('phòng tài chính', 'phong tai chinh', 'tài chính kế toán', 'tài chính - kế toán', 'kế toán', 'ptc'),
        }
        for dv in departments:
            if dv.ten_don_vi and (dv.ten_don_vi.lower() in low or strip_accents(dv.ten_don_vi) in low_ascii):
                return dv
            if dv.ma_don_vi and re.search(rf'\b{re.escape(dv.ma_don_vi.lower())}\b', low):
                return dv
            for alias in dept_aliases.get((dv.ma_don_vi or '').upper(), ()):
                if alias in low or alias in low_ascii:
                    return dv
        return False

    @api.model
    def analyze_prompt(self, prompt_text):
        """Phân tích câu hỏi tự nhiên tiếng Việt để trích xuất:
        - exact_ids: mã định danh duy nhất nếu có
        - candidate_name: tên thực thể/người/công ty được nhắc tới (nếu có)
        - entity_hint: 'employee' | 'customer' | 'product' | 'document' | 'campaign' | None
        - intent: 'ranking' | 'tasks' | 'orders' | 'documents' | 'marketing' | 'products' | 'lookup'
        - department: record don_vi nếu câu hỏi chỉ rõ phòng ban
        - explicit_metric: 'tasks_done' | 'sales_revenue' | 'combined' | None
        - explicit_group_compare: True nếu người dùng chủ động yêu cầu so sánh tất cả người cùng tên trong 1 phạm vi cụ thể
        """
        raw = (prompt_text or '').strip()
        low = raw.lower()
        low_ascii = strip_accents(low)
        exact_ids = extract_exact_identifiers(raw)
        department = self.detect_department_filter(raw)

        # Nhận diện ý định (intent)
        ranking_kws = ('tốt nhất', 'tot nhat', 'giỏi nhất', 'gioi nhat', 'xuất sắc', 'xuat sac', 'hiệu suất', 'hieu suat', 'xếp hạng', 'xep hang', 'top ', 'nổi bật', 'noi bat', 'nhiều nhất', 'nhieu nhat', 'cao nhất', 'cao nhat', 'đứng đầu', 'dung dau')
        is_ranking = any(k in low or k in low_ascii for k in ranking_kws)
        if is_ranking:
            intent = 'ranking'
        elif any(k in low or k in low_ascii for k in ('công việc', 'cong viec', 'task', 'deadline', 'quá hạn', 'qua han', 'kpi', 'tiến độ', 'tien do')):
            intent = 'tasks'
        elif any(k in low or k in low_ascii for k in ('đơn hàng', 'don hang', 'hóa đơn', 'hoa don', 'công nợ', 'cong no', 'doanh thu', 'doanh số', 'doanh so', 'mua hàng', 'mua hang')):
            intent = 'orders'
        elif any(k in low or k in low_ascii for k in ('văn bản', 'van ban', 'công văn', 'cong van', 'hợp đồng', 'hop dong', 'qlvb')):
            intent = 'documents'
        elif any(k in low or k in low_ascii for k in ('marketing', 'chiến dịch', 'chien dich', 'utm', 'roi', 'phễu', 'pheu', 'funnel', 'dlq', 'consent', 'opt-out')):
            intent = 'marketing'
        elif any(k in low or k in low_ascii for k in ('sản phẩm', 'san pham', 'tồn kho', 'ton kho', 'giá bán', 'bảng giá', 'bang gia', 'gói giải pháp', 'goi giai phap')):
            intent = 'products'
        else:
            intent = 'lookup'

        # Nhận diện gợi ý loại thực thể (entity_hint)
        has_emp_hint = any(k in low or k in low_ascii for k in ('nhân viên', 'nhan vien', 'nhân sự', 'nhan su', 'qlns', 'cccd', 'chức vụ', 'chuc vu', 'phòng ban', 'phong ban'))
        has_cust_hint = any(k in low or k in low_ascii for k in ('khách hàng', 'khach hang', 'khách ', 'khach ', 'lead', 'tiềm năng', 'tiem nang', 'công ty', 'cong ty', 'doanh nghiệp', 'doanh nghiep', 'churn'))
        has_prod_hint = any(k in low or k in low_ascii for k in ('sản phẩm', 'san pham', 'gói ', 'goi ', 'tồn kho', 'ton kho', 'bảng giá', 'bang gia'))
        has_doc_hint = any(k in low or k in low_ascii for k in ('văn bản', 'van ban', 'công văn', 'cong van', 'hợp đồng', 'hop dong'))
        has_camp_hint = any(k in low or k in low_ascii for k in ('chiến dịch', 'chien dich', 'campaign', 'marketing'))

        hints = []
        if has_emp_hint:
            hints.append('employee')
        if has_cust_hint:
            hints.append('customer')
        if has_prod_hint:
            hints.append('product')
        if has_doc_hint:
            hints.append('document')
        if has_camp_hint:
            hints.append('campaign')
        entity_hint = hints[0] if len(hints) == 1 else None

        # Nhận diện tiêu chí xếp hạng rõ ràng
        explicit_metric = None
        if any(k in low or k in low_ascii for k in ('công việc', 'cong viec', 'task', 'kpi', 'tiến độ', 'tien do', 'đúng hạn', 'dung han')):
            explicit_metric = 'tasks_done'
        elif any(k in low or k in low_ascii for k in ('doanh thu', 'doanh số', 'doanh so', 'bán hàng', 'ban hang', 'chốt đơn', 'chot don', 'đơn hàng', 'don hang')):
            explicit_metric = 'sales_revenue'
        elif any(k in low or k in low_ascii for k in ('tổng hợp', 'tong hop', 'cả hai', 'ca hai')):
            explicit_metric = 'combined'

        explicit_group_compare = any(k in low or k in low_ascii for k in ('so sánh tất cả', 'so sanh tat ca', 'so sánh toàn bộ', 'so sanh toan bo', 'xếp hạng tất cả', 'xep hang tat ca', 'xếp hạng toàn bộ', 'xep hang toan bo'))

        # Trích xuất ứng viên tên thực thể nếu chưa có exact_ids
        candidate_name = ''
        if not exact_ids:
            candidate_name = self._extract_candidate_name(raw, department=department)

        return {
            'raw': raw,
            'exact_ids': exact_ids,
            'candidate_name': candidate_name,
            'entity_hint': entity_hint,
            'intent': intent,
            'is_ranking': is_ranking,
            'department': department,
            'explicit_metric': explicit_metric,
            'explicit_group_compare': explicit_group_compare,
        }

    def _extract_candidate_name(self, raw_text, department=False):
        """Trích xuất tên riêng/đối tượng cụ thể từ câu hỏi tiếng Việt (cả viết hoa lẫn viết thường)."""
        text = (raw_text or '').strip()
        if not text:
            return ''

        # Bỏ phần phòng ban đã nhận diện để không nhầm tên phòng thành tên người
        work = text
        if department and department.ten_don_vi:
            work = re.sub(re.escape(department.ten_don_vi), ' ', work, flags=re.IGNORECASE)
        work = re.sub(r'\b(?:thuộc\s+)?phòng\s+(?:kỹ thuật(?:\s+phần mềm)?|kinh doanh(?:\s*&\s*phát triển thị trường)?|triển khai(?:\s*&\s*chăm sóc khách hàng)?|hành chính(?:\s*-\s*nhân sự)?|tài chính(?:\s*-\s*kế toán)?)\b', ' ', work, flags=re.IGNORECASE)
        work = re.sub(r'\bban\s+giám\s+đốc\b', ' ', work, flags=re.IGNORECASE)
        work = ' '.join(work.split())

        # Bỏ các mệnh đề bộ lọc địa lý/tuổi/giá/trạng thái/giới tính để không nhầm thành tên riêng
        filter_clause_start = re.compile(
            r'^(?:ở|o|tại|tai|trên|tren|dưới|duoi|từ|tu|đến|den|trong|theo|bị|bi|đang|dang|đã|da|chưa|chua|chờ|cho|'
            r'có\s+tuổi|tuổi|giá\s+dưới|giá\s+trên|nam|nữ|nu|mới|moi|cũ|cu|quê|que|rủi\s+ro|rui\s+ro|'
            r'tồn\s+kho|ton\s+kho|doanh\s+thu|doanh\s+so|tháng|thang|năm|nguy\s+cơ|nguy\s+co|quá\s+hạn|qua\s+han)\b',
            flags=re.IGNORECASE,
        )

        patterns = [
            # Pattern 1: "... tên (là) <Name> ..."
            r'(?:có\s+tên(?:\s+là)?|tên(?:\s+là)?)\s+([^\?!.,;]+)',
            # Pattern 2: "<Name> nào làm/bán/tốt/giỏi/có/hoàn thành/phụ trách/mua/..."
            r'^(?:cho\s+(?:tôi|mình)\s+(?:hỏi|biết)\s+|hỏi\s+|xem\s+)?(.+?)\s+(?:nào|nao)\s+(?:làm|lam|bán|ban|chốt|chot|giỏi|gioi|tốt|tot|xuất sắc|xuat sac|có|co|hoàn thành|hoan thanh|phụ trách|phu trach|thuộc|thuoc|ở|o|đang|dang|mua|đặt|dat|là|la)\b',
            # Pattern 3: "... (thông tin|hồ sơ|biết|đánh giá|kpi|công việc|đơn hàng...) của/về/cho <Name>"
            r'(?:thông tin|hồ sơ|chi tiết|tra cứu|tìm kiếm|tìm|xem|kiểm tra|kết quả|hiệu suất|thành tích|đánh giá|báo cáo|biết|kpi|công việc|task|đơn hàng|hóa đơn|công nợ|hợp đồng|doanh thu|doanh số|phản hồi)\s+(?:của|về|cho)\s+([^\?!.,;]+)',
            # Pattern 4: "tìm/xem/tra cứu (nhân viên|khách hàng|công ty|hồ sơ|thông tin) <Name>"
            r'(?:tìm kiếm|tra cứu|tìm|xem|kiểm tra)\s+(?:nhân viên|khách hàng|công ty|hồ sơ|thông tin)\s+([^\?!.,;]+)',
            # Pattern 5: "đánh giá / kpi / ai là <Name>"
            r'(?:đánh giá|kpi)\s+(?:nhân viên|khách hàng)?\s*([^\?!.,;]+)',
            r'\bai\s+là\s+([^\?!.,;]+)',
            # Pattern 6: "<Name> làm việc/bán/chốt/có/hoàn thành/thuộc/phụ trách/mua/đặt/là ai..."
            r'^([^\?!.,;]{2,60}?)\s+(?:làm việc|lam viec|làm tốt|lam tot|bán được|ban duoc|chốt được|chot duoc|chốt bao|hoàn thành|hoan thanh|phụ trách|phu trach|có bao nhiêu|co bao nhieu|có mấy|co may|thuộc phòng|thuoc phong|ở phòng|o phong|là ai|la ai|mua gì|mua gi|đặt những|dat nhung)\b',
        ]

        for idx, pat in enumerate(patterns):
            m = re.search(pat, work, flags=re.IGNORECASE)
            if m:
                raw_match = (m.group(1) or '').strip()
                if idx in (2, 3, 4) and filter_clause_start.match(raw_match):
                    continue
                cand = _clean_candidate(raw_match)
                if cand:
                    return cand

        return ''

    @api.model
    def resolve_entity(self, query, entity_hint=None, department_id=None, max_preview=8):
        """Tìm kiếm và kiểm tra trùng lặp thực thể trên toàn bộ các bảng chính của ERP.
        Sử dụng khớp ranh giới từ tiếng Việt (match_phrase_tokens) — KHÔNG BAO GIỜ cắt giữa từ như ILIKE '%an%'.
        Trả về:
          - status: 'unique' | 'ambiguous' | 'not_found'
          - ambiguous: bool
          - reasons: list[str]
          - matches: dict theo từng loại thực thể (employees, customers, leads, products, documents, campaigns)
          - counts: dict tổng số khớp mỗi loại
          - summary_text: diễn giải Markdown chuẩn (đã che PII qua ai.security.guard)
        """
        guard = self.env['ai.security.guard']
        raw_q = (query or '').strip()
        if not raw_q:
            return {
                'status': 'not_found',
                'ambiguous': False,
                'query': '',
                'reasons': ['empty_query'],
                'counts': {},
                'matches': {},
                'exact_ids': {},
                'summary_text': 'Vui lòng cung cấp tên, mã định danh (CCCD), mã đơn hàng hoặc đối tượng cần tra cứu.',
            }

        exact_ids = extract_exact_identifiers(raw_q)
        matches = {
            'employees': [],
            'customers': [],
            'leads': [],
            'products': [],
            'documents': [],
            'campaigns': [],
        }
        counts = {k: 0 for k in matches}
        emp_exact_given_count = 0
        emp_middle_only_count = 0

        # 1. Tìm trong Nhân viên (nhan_vien)
        if 'nhan_vien' in self.env:
            NV = self.env['nhan_vien']
            allowed_emp_ids = None
            if department_id and 'lich_su_cong_tac' in self.env:
                ls = self.env['lich_su_cong_tac'].search([('don_vi_id', '=', int(department_id))])
                allowed_emp_ids = set(ls.mapped('nhan_vien_id').ids)

            emp_scored = []
            if exact_ids.get('cccd'):
                recs = NV.search([('ma_dinh_danh', '=', exact_ids['cccd'])])
                for r in recs:
                    if allowed_emp_ids is not None and r.id not in allowed_emp_ids:
                        continue
                    emp_scored.append((4, 'cccd', r))
            elif exact_ids.get('email'):
                recs = NV.search([('email', '=ilike', exact_ids['email'])])
                for r in recs:
                    if allowed_emp_ids is not None and r.id not in allowed_emp_ids:
                        continue
                    emp_scored.append((4, 'email', r))
            elif exact_ids.get('phone'):
                recs = NV.search([('so_dien_thoai', '=', exact_ids['phone'])])
                for r in recs:
                    if allowed_emp_ids is not None and r.id not in allowed_emp_ids:
                        continue
                    emp_scored.append((4, 'phone', r))
            else:
                # Dùng search_read nhẹ thay vì load full ORM recordset 1.000 nhân viên
                emp_dom = [('id', 'in', list(allowed_emp_ids))] if allowed_emp_ids is not None else []
                emp_rows = NV.search_read(
                    emp_dom,
                    ['id', 'ho_va_ten', 'ten', 'ma_dinh_danh', 'ngay_sinh', 'que_quan', 'email', 'so_dien_thoai', 'trang_thai_lam_viec'],
                )
                q_toks = tokenize_vn(raw_q, mode='exact')
                for r in emp_rows:
                    score_full = match_phrase_tokens(r.get('ho_va_ten'), raw_q)
                    if score_full > 0:
                        given_score = match_phrase_tokens(r.get('ten'), raw_q) if len(q_toks) == 1 else 0
                        if given_score >= 2:
                            emp_exact_given_count += 1
                            emp_scored.append((score_full + 1, 'given_name', r))
                        else:
                            if len(q_toks) == 1:
                                emp_middle_only_count += 1
                            emp_scored.append((score_full, 'full_name', r))

            emp_scored.sort(key=lambda item: (-item[0], item[2]['id'] if isinstance(item[2], dict) else item[2].id))
            counts['employees'] = len(emp_scored)
            top_ids = [r['id'] if isinstance(r, dict) else r.id for _, _, r in emp_scored[:max_preview]]
            org_map = self._get_employee_org_map(top_ids)
            for score, match_kind, r in emp_scored[:max_preview]:
                if isinstance(r, dict):
                    rid = r['id']
                    ns = r.get('ngay_sinh')
                    row_dict = {
                        'id': rid,
                        'ma_dinh_danh': r.get('ma_dinh_danh') or '',
                        'ho_va_ten': r.get('ho_va_ten') or '',
                        'ten': r.get('ten') or '',
                        'ngay_sinh': ns.strftime('%d/%m/%Y') if ns else '',
                        'que_quan': r.get('que_quan') or '',
                        'email': r.get('email') or '',
                        'so_dien_thoai': r.get('so_dien_thoai') or '',
                        'trang_thai': 'Đang làm' if r.get('trang_thai_lam_viec') == 'dang_lam' else 'Đã nghỉ việc',
                    }
                else:
                    rid = r.id
                    row_dict = {
                        'id': rid,
                        'ma_dinh_danh': r.ma_dinh_danh or '',
                        'ho_va_ten': r.ho_va_ten or '',
                        'ten': r.ten or '',
                        'ngay_sinh': r.ngay_sinh.strftime('%d/%m/%Y') if r.ngay_sinh else '',
                        'que_quan': r.que_quan or '',
                        'email': r.email or '',
                        'so_dien_thoai': r.so_dien_thoai or '',
                        'trang_thai': 'Đang làm' if r.trang_thai_lam_viec == 'dang_lam' else 'Đã nghỉ việc',
                    }
                org = org_map.get(rid, {})
                row_dict.update({
                    'don_vi': org.get('don_vi', 'Chưa phân phòng'),
                    'chuc_vu': org.get('chuc_vu', 'Chưa rõ'),
                    'match_kind': match_kind,
                    'match_score': score,
                })
                matches['employees'].append(guard.redact_record_dict(row_dict))

        # 2. Tìm trong Khách hàng (khach_hang.customer)
        if 'khach_hang.customer' in self.env:
            Cust = self.env['khach_hang.customer']
            cust_scored = []
            if exact_ids.get('email'):
                recs = Cust.search([('email', '=ilike', exact_ids['email'])])
                cust_scored = [(4, r) for r in recs]
            elif exact_ids.get('phone'):
                recs = Cust.search([('phone', '=', exact_ids['phone'])])
                cust_scored = [(4, r) for r in recs]
            elif not exact_ids.get('cccd'):
                for r in Cust.search([]):
                    sc = max(
                        match_phrase_tokens(r.name, raw_q),
                        match_phrase_tokens(r.username, raw_q),
                    )
                    if sc > 0:
                        cust_scored.append((sc, r))
            cust_scored.sort(key=lambda item: (-item[0], item[1].id))
            counts['customers'] = len(cust_scored)
            for sc, r in cust_scored[:max_preview]:
                matches['customers'].append(guard.redact_record_dict({
                    'id': r.id,
                    'name': r.name or '',
                    'email': r.email or '',
                    'phone': r.phone or '',
                    'order_count': r.order_count or 0,
                    'nhan_vien_phu_trach': r.nhan_vien_phu_trach_id.ho_va_ten if r.nhan_vien_phu_trach_id else 'Chưa gán',
                    'churn_risk': r.churn_risk_label or 'low',
                    'match_score': sc,
                }))

        # 3. Tìm trong Khách hàng tiềm năng / Lead (khach_hang.potential_customer)
        if 'khach_hang.potential_customer' in self.env and not exact_ids.get('cccd'):
            Lead = self.env['khach_hang.potential_customer']
            lead_scored = []
            for r in Lead.search([]):
                sc = match_phrase_tokens(r.name, raw_q)
                if sc == 0 and exact_ids.get('email') and r.contact_info and exact_ids['email'] in r.contact_info.lower():
                    sc = 4
                if sc > 0:
                    lead_scored.append((sc, r))
            lead_scored.sort(key=lambda item: (-item[0], item[1].id))
            counts['leads'] = len(lead_scored)
            for sc, r in lead_scored[:max_preview]:
                matches['leads'].append(guard.redact_record_dict({
                    'id': r.id,
                    'name': r.name or '',
                    'contact_info': r.contact_info or '',
                    'source': r.source or '',
                    'interest_level': r.interest_level or '',
                    'match_score': sc,
                }))

        # 4. Tìm trong Sản phẩm (khach_hang.product) nếu không phải mã cá nhân
        if 'khach_hang.product' in self.env and not (exact_ids.get('cccd') or exact_ids.get('email') or exact_ids.get('phone')):
            Prod = self.env['khach_hang.product']
            prod_scored = []
            for r in Prod.search([]):
                sc = match_phrase_tokens(r.name, raw_q)
                if sc > 0:
                    prod_scored.append((sc, r))
            prod_scored.sort(key=lambda item: (-item[0], item[1].id))
            counts['products'] = len(prod_scored)
            for sc, r in prod_scored[:max_preview]:
                matches['products'].append({
                    'id': r.id,
                    'name': r.name or '',
                    'category': r.category_id.name if r.category_id else '',
                    'price': r.price or 0.0,
                    'stock_quantity': r.stock_quantity or 0,
                    'match_score': sc,
                })

        # 5. Tìm trong Văn bản & Chiến dịch nếu có ngữ cảnh hoặc mã tương ứng
        if exact_ids.get('doc_code') or entity_hint == 'document':
            doc_scored = []
            for model_name in ('van_ban_den', 'van_ban_di'):
                if model_name not in self.env:
                    continue
                for r in self.env[model_name].search([]):
                    sc = max(
                        match_phrase_tokens(r.ten_van_ban, raw_q),
                        4 if (exact_ids.get('doc_code') and (r.so_hieu_van_ban or '').upper() == exact_ids['doc_code']) else match_phrase_tokens(r.so_hieu_van_ban, raw_q),
                    )
                    if sc > 0:
                        doc_scored.append((sc, model_name, r))
            doc_scored.sort(key=lambda item: (-item[0], item[2].id))
            counts['documents'] = len(doc_scored)
            for sc, mname, r in doc_scored[:max_preview]:
                matches['documents'].append({
                    'id': r.id,
                    'model': mname,
                    'so_hieu': r.so_hieu_van_ban or '',
                    'ten_van_ban': r.ten_van_ban or '',
                    'match_score': sc,
                })

        if exact_ids.get('campaign_code') or entity_hint == 'campaign':
            if 'mkt.campaign' in self.env:
                camp_scored = []
                for r in self.env['mkt.campaign'].search([]):
                    sc = 4 if (exact_ids.get('campaign_code') and (r.code or '').upper() == exact_ids['campaign_code']) else max(
                        match_phrase_tokens(r.name, raw_q),
                        match_phrase_tokens(r.code, raw_q),
                    )
                    if sc > 0:
                        camp_scored.append((sc, r))
                camp_scored.sort(key=lambda item: (-item[0], item[1].id))
                counts['campaigns'] = len(camp_scored)
                for sc, r in camp_scored[:max_preview]:
                    matches['campaigns'].append({
                        'id': r.id,
                        'code': r.code or '',
                        'name': r.name or '',
                        'state': r.state or '',
                        'match_score': sc,
                    })

        # Đánh giá độ mơ hồ (Disambiguation Decision)
        reasons = []
        active_buckets = [k for k, cnt in counts.items() if cnt > 0]
        # Nếu câu hỏi không chỉ rõ loại đối tượng, kiểm tra trùng chéo giữa nhân viên & khách hàng/lead/sản phẩm
        person_customer_overlap = counts['employees'] > 0 and (counts['customers'] > 0 or counts['leads'] > 0)
        cross_type_overlap = len(active_buckets) >= 2 and not entity_hint

        if not active_buckets:
            return {
                'status': 'not_found',
                'ambiguous': False,
                'query': raw_q,
                'reasons': ['no_match'],
                'counts': counts,
                'matches': matches,
                'exact_ids': exact_ids,
                'emp_exact_given_count': emp_exact_given_count,
                'emp_middle_only_count': emp_middle_only_count,
                'summary_text': f'Không tìm thấy đối tượng nào khớp chính xác với **"{raw_q}"** trong hệ thống ERP.',
            }

        # Nếu có entity_hint rõ ràng, chỉ xét bucket mục tiêu cho độ trùng trong cùng loại,
        # NHƯNG vẫn cảnh báo nếu vừa có người/công ty ở bảng khác (trừ khi đã khớp mã định danh duy nhất)
        hint_to_buckets = {
            'employee': ('employees',),
            'customer': ('customers', 'leads'),
            'product': ('products',),
            'document': ('documents',),
            'campaign': ('campaigns',),
        }
        target_buckets = hint_to_buckets.get(entity_hint, tuple(active_buckets))
        target_total = sum(counts.get(b, 0) for b in target_buckets)

        # Nếu người dùng đã chỉ rõ loại đối tượng (entity_hint) nhưng không có bản ghi nào thuộc loại đó -> not_found
        if entity_hint and target_total == 0:
            return {
                'status': 'not_found',
                'ambiguous': False,
                'query': raw_q,
                'entity_hint': entity_hint,
                'reasons': ['no_match_for_hint'],
                'counts': counts,
                'matches': matches,
                'exact_ids': exact_ids,
                'emp_exact_given_count': emp_exact_given_count,
                'emp_middle_only_count': emp_middle_only_count,
                'summary_text': f'Không tìm thấy đối tượng thuộc loại `{entity_hint}` khớp với **"{raw_q}"** trong hệ thống ERP.',
            }

        # Kiểm tra có 1 bản ghi khớp tuyệt đối (exact full string / exact unique ID) không
        has_exact_id = bool(exact_ids)
        unique_exact_full = False
        if target_total == 1 and not cross_type_overlap:
            unique_exact_full = True
        elif has_exact_id and target_total == 1:
            unique_exact_full = True
        elif entity_hint == 'employee' and counts['employees'] == 1:
            unique_exact_full = True
        elif entity_hint == 'customer' and (counts['customers'] + counts['leads']) == 1:
            unique_exact_full = True

        # Nếu user gõ 1 tên ngắn/chung chung (1 token như "An", "Minh", "Hải", "Hương")
        q_toks = tokenize_vn(raw_q, mode='exact')
        is_short_generic = (len(q_toks) == 1 and not has_exact_id)

        if person_customer_overlap and not entity_hint:
            reasons.append('cross_entity_employee_and_customer')
        elif cross_type_overlap:
            reasons.append('cross_entity_multiple_types')

        if target_total > 1:
            reasons.append('multiple_records_matched')

        # Trường hợp đặc biệt: tên ngắn chung chung chỉ khớp tên đệm (không khớp tên chính của ai)
        if is_short_generic and counts['employees'] >= 2 and emp_exact_given_count == 0 and emp_middle_only_count > 0:
            reasons.append('middle_name_only_collision')

        if unique_exact_full and not reasons:
            # Xác định bản ghi duy nhất
            resolved_type = None
            resolved_record = None
            for b in target_buckets:
                if matches[b]:
                    resolved_type = b
                    resolved_record = matches[b][0]
                    break
            return {
                'status': 'unique',
                'ambiguous': False,
                'query': raw_q,
                'reasons': [],
                'counts': counts,
                'matches': matches,
                'resolved_type': resolved_type,
                'resolved_record': resolved_record,
                'exact_ids': exact_ids,
                'emp_exact_given_count': emp_exact_given_count,
                'emp_middle_only_count': emp_middle_only_count,
                'summary_text': '',
            }

        # Còn lại => MƠ HỒ (AMBIGUOUS) -> BẮT BUỘC YÊU CẦU LÀM RÕ, KHÔNG ĐOÁN MÒ!
        clar_md = self.build_clarification_markdown(
            raw_q, counts, matches, reasons=reasons, entity_hint=entity_hint,
            emp_exact_given_count=emp_exact_given_count,
            emp_middle_only_count=emp_middle_only_count,
        )
        options = []
        for e in matches.get('employees', [])[:5]:
            options.append({
                'label': f"NV: {e['ho_va_ten']} ({e['don_vi']})",
                'prompt': f"Hồ sơ và hiệu suất của nhân viên {e['ho_va_ten']} ({e['ma_dinh_danh']})",
            })
        for c in matches.get('customers', [])[:4]:
            options.append({
                'label': f"KH: {c['name']}",
                'prompt': f"Thông tin và đơn hàng của khách hàng {c['name']}",
            })
        return {
            'status': 'ambiguous',
            'ambiguous': True,
            'must_clarify': True,
            'query': raw_q,
            'entity_hint': entity_hint,
            'reasons': reasons or ['ambiguous_reference'],
            'counts': counts,
            'matches': matches,
            'options': options,
            'exact_ids': exact_ids,
            'emp_exact_given_count': emp_exact_given_count,
            'emp_middle_only_count': emp_middle_only_count,
            'summary_text': clar_md,
            'clarification_markdown': clar_md,
        }

    @api.model
    def build_clarification_markdown(self, query, counts, matches, reasons=None, entity_hint=None,
                                     is_ranking=False, emp_exact_given_count=0, emp_middle_only_count=0):
        """Tạo thông điệp từ chối đoán mò và hướng dẫn người dùng làm rõ thực thể mơ hồ."""
        reasons = reasons or []
        parts = [f'### Cần làm rõ đối tượng **"{query}"** trước khi trả lời\n']

        # Giải thích rõ vì sao hệ thống KHÔNG tự ý trả lời kết luận
        summary_bits = []
        if counts.get('employees'):
            extra = ''
            if emp_exact_given_count and emp_middle_only_count:
                extra = f' ({emp_exact_given_count} người có tên chính, {emp_middle_only_count} người có tên đệm)'
            elif emp_middle_only_count and not emp_exact_given_count:
                extra = ' (chứa trong họ tên đệm)'
            summary_bits.append(f'**{counts["employees"]} nhân viên**{extra}')
        if counts.get('customers'):
            summary_bits.append(f'**{counts["customers"]} khách hàng**')
        if counts.get('leads'):
            summary_bits.append(f'**{counts["leads"]} khách hàng tiềm năng (Lead)**')
        if counts.get('products'):
            summary_bits.append(f'**{counts["products"]} sản phẩm**')
        if counts.get('documents'):
            summary_bits.append(f'**{counts["documents"]} văn bản**')
        if counts.get('campaigns'):
            summary_bits.append(f'**{counts["campaigns"]} chiến dịch Marketing**')

        parts.append(
            f'Từ khóa **"{query}"** quá chung chung và đang trùng khớp với '
            + ', '.join(summary_bits)
            + ' trong hệ thống ERP. Để tránh trả lời sai người hoặc nhầm giữa **Nhân viên** và **Khách hàng**, '
              'trợ lý **không tự ý chọn đại 1 kết quả**.'
        )

        if counts.get('employees') and matches.get('employees'):
            rows = '\n'.join([
                f"| {e['ho_va_ten']} | `{e['ma_dinh_danh']}` | {e['don_vi']} | {e['chuc_vu']} | {e['trang_thai']} |"
                for e in matches['employees'][:6]
            ])
            more_note = f' *(hiển thị 6/{counts["employees"]} nhân viên khớp)*' if counts['employees'] > 6 else ''
            parts.append(
                f'\n**Nhân viên khớp "{query}"{more_note}:**\n'
                f'| Họ và tên | CCCD (12 số) | Phòng ban | Chức vụ | Trạng thái |\n'
                f'|---|---|---|---|---|\n{rows}'
            )

        if counts.get('customers') and matches.get('customers'):
            rows = '\n'.join([
                f"| {c['name']} | {c['order_count']} đơn | {c['nhan_vien_phu_trach']} |"
                for c in matches['customers'][:5]
            ])
            parts.append(
                f'\n**Khách hàng khớp "{query}" ({counts["customers"]}):**\n'
                f'| Tên khách hàng | Số đơn hàng | NV phụ trách |\n'
                f'|---|---:|---|\n{rows}'
            )

        if counts.get('leads') and matches.get('leads'):
            rows = '\n'.join([
                f"| {l['name']} | {l['source'] or 'N/A'} | {l['interest_level'] or 'N/A'} |"
                for l in matches['leads'][:5]
            ])
            parts.append(
                f'\n**Khách hàng tiềm năng (Lead) khớp "{query}" ({counts["leads"]}):**\n'
                f'| Tên Lead | Nguồn | Mức quan tâm |\n'
                f'|---|---|---|\n{rows}'
            )

        if counts.get('products') and matches.get('products'):
            rows = '\n'.join([
                f"| {p['name']} | {p['category'] or 'N/A'} | {p['price']:,.0f} ₫ | {p['stock_quantity']} |"
                for p in matches['products'][:5]
            ])
            parts.append(
                f'\n**Sản phẩm khớp "{query}" ({counts["products"]}):**\n'
                f'| Tên sản phẩm | Danh mục | Giá bán | Tồn kho |\n'
                f'|---|---|---:|---:|\n{rows}'
            )

        # Gợi ý cách hỏi cụ thể
        sample_emp = matches.get('employees', [{}])[0] if matches.get('employees') else {}
        sample_cust = matches.get('customers', [{}])[0] if matches.get('customers') else {}
        tips = [
            '\n**Vui lòng chỉ rõ thêm thông tin để tôi tra cứu chính xác:**',
            '- **Loại đối tượng:** Bạn đang hỏi về **Nhân viên nội bộ** hay **Khách hàng / Lead**?',
        ]
        if sample_emp:
            tips.append(
                f'- **Định danh cụ thể (nếu hỏi 1 nhân viên):** Cung cấp **Họ và tên đầy đủ** hoặc **Mã CCCD 12 số** '
                f'(VD: *"Hiệu suất công việc của {sample_emp["ho_va_ten"]} ({sample_emp["ma_dinh_danh"]})"*) hoặc lọc theo **Phòng ban**.'
            )
        if is_ranking:
            tips.append(
                f'- **Tiêu chí & phạm vi đánh giá "tốt nhất":** Bạn muốn xếp hạng theo **Số công việc hoàn thành / đúng hạn (Task KPI)** '
                f'hay **Doanh số chốt đơn bán hàng (CRM)**? (VD: *"Xếp hạng nhân viên làm tốt nhất Phòng Kỹ thuật theo công việc hoàn thành"* '
                f'hoặc *"So sánh tất cả nhân viên tên {query} thuộc Phòng Kỹ thuật theo KPI công việc"*).'
            )
        if sample_cust:
            tips.append(
                f'- **Nếu hỏi về khách hàng:** Ghi rõ tên doanh nghiệp (VD: *"Đơn hàng của {sample_cust["name"]}"*).'
            )

        parts.append('\n'.join(tips))
        return '\n'.join(parts)
