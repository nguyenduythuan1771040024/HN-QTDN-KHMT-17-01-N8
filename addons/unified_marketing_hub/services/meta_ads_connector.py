# -*- coding: utf-8 -*-
"""
2-Way Odoo <-> Meta / Facebook Ads Connector (Sandbox + Production Graph API):
- _sha256_meta: chuẩn hóa PII & băm SHA-256 theo đúng chuẩn Meta (0 PII thô rời khỏi ERP).
- sync_segment_to_meta_audience: dùng `segment.get_matched_records()`, lọc Consent/DNC theo từng kênh
  (Luật 91/2025/QH15), tái sử dụng `external_audience_id` và upload `hashed_rows` lên `/{aud_id}/users`.
- send_capi_event: bắn Conversions API (`Lead` / `QualifiedLead` / `Purchase`) idempotent bằng savepoint,
  chỉ lưu SHA-256 hash, tôn trọng `capi_qualified_only` & `action_source='website'` khi có `fbc`/`fbp`.
- pull_meta_insights: validate regex IDs, Authorization Bearer header (KHÔNG đặt token lên URL),
  URL-encode `time_range`, KHÔNG fallback bừa sang `camps[:1]`, cộng tổng spend xuyên mọi ad account.
"""
import hashlib
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from psycopg2 import IntegrityError
from odoo import fields
from .content_validator import is_safe_public_url, safe_urlopen
from .normalizer import normalize_email, normalize_phone_e164

_logger = logging.getLogger(__name__)
META_GRAPH_VERSION = 'v20.0'
AD_ACCOUNT_RE = re.compile(r'^act_\d+$')
NUMERIC_ID_RE = re.compile(r'^\d+$')


def _sha256_meta(value, kind='text'):
    s = str(value or '').strip().lower()
    if not s:
        return ''
    if kind == 'email':
        s = normalize_email(s)
    elif kind == 'phone':
        e164 = normalize_phone_e164(s)
        s = re.sub(r'\D', '', e164 or s)
    if not s:
        return ''
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def _get_active_ad_account(env, company_id=False, ad_account=None):
    if ad_account and ad_account.exists():
        return ad_account
    dom = [('active', '=', True)]
    if company_id:
        dom += ['|', ('company_id', '=', False), ('company_id', '=', int(company_id))]
    return env['mkt.meta.ad.account'].sudo().search(dom, order='id asc', limit=1)


def _channel_consent_ok(env, addr, channel_group):
    """Kiểm tra Consent & Suppression theo ĐÚNG từng kênh (tránh hard bounce/withdrawn 1 kênh chặn oan kênh kia)."""
    if not addr:
        return False
    Sup = env['mkt.suppression'].sudo()
    # Chặn nếu DNC toàn cục hoặc bị chặn đúng kênh
    if Sup.search_count([
        ('normalized_address', '=', addr),
        ('active', '=', True),
        '|', ('is_dnc', '=', True), ('channel_type', 'in', list(channel_group) + ['all']),
    ]):
        return False
    Consent = env['mkt.consent.log'].sudo()
    latest = Consent.search([
        ('normalized_address', '=', addr),
        ('channel_type', 'in', list(channel_group) + ['all']),
    ], order='consent_at desc, id desc', limit=1)
    return bool(latest and latest.action == 'granted')


def sync_segment_to_meta_audience(env, ad_account, segment, audience_type='custom'):
    """Đồng bộ phân khúc CDP (kể cả Dynamic / Preset / Visual Filter) sang Meta Audience."""
    ad_acc = _get_active_ad_account(env, company_id=segment.company_id.id if segment.company_id else False, ad_account=ad_account)
    if not ad_acc:
        return env['mkt.meta.audience.sync'].sudo().browse()

    # P0-1 FIX: dùng đúng method thật của mkt.segment (`get_matched_records` trả về list[dict])
    matched_items = segment.get_matched_records()
    total_candidates = len(matched_items)
    hashed_rows = []
    removed_rows = []
    excluded_dnc = 0

    def _collect_row(em, ph, is_dnc=False):
        nonlocal excluded_dnc
        if not em and not ph:
            excluded_dnc += 1
            return None
        if audience_type in ('custom', 'lookalike_seed'):
            if is_dnc:
                excluded_dnc += 1
                removed_rows.append([_sha256_meta(em, 'email') if em else '', _sha256_meta(ph, 'phone') if ph else ''])
                return None
            em_ok = _channel_consent_ok(env, em, ('email',)) if em else False
            ph_ok = _channel_consent_ok(env, ph, ('sms', 'zalo_zns')) if ph else False
            if not em_ok and not ph_ok:
                excluded_dnc += 1
                removed_rows.append([_sha256_meta(em, 'email') if em else '', _sha256_meta(ph, 'phone') if ph else ''])
                return None
            # P1-2 FIX: rút consent 1 kênh -> gỡ hash kênh đó khỏi Custom Audience cũ
            if em and not em_ok and ph_ok:
                removed_rows.append([_sha256_meta(em, 'email'), ''])
            if ph and not ph_ok and em_ok:
                removed_rows.append(['', _sha256_meta(ph, 'phone')])
            em_use = em if em_ok else ''
            ph_use = ph if ph_ok else ''
        else:
            em_use, ph_use = em, ph
        return [_sha256_meta(em_use, 'email') if em_use else '', _sha256_meta(ph_use, 'phone') if ph_use else '']

    for item in matched_items:
        rec = item.get('record')
        em = normalize_email(item.get('email') or '')
        ph = normalize_phone_e164(item.get('phone') or '')
        is_dnc = bool(getattr(rec, 'mkt_dnc', False)) if item.get('model') == 'khach_hang.customer' and rec else False
        row = _collect_row(em, ph, is_dnc=is_dnc)
        if row and (row[0] or row[1]):
            hashed_rows.append(row)

    # Tái sử dụng external_audience_id cũ (chống tạo audience rác mới mỗi lần cron chạy)
    prev_sync = env['mkt.meta.audience.sync'].sudo().search([
        ('ad_account_id', '=', ad_acc.id),
        ('segment_id', '=', segment.id),
        ('audience_type', '=', audience_type),
        ('external_audience_id', '!=', False),
    ], order='id desc', limit=1)
    ext_aud_id = prev_sync.external_audience_id if prev_sync else f'meta_aud_{ad_acc.id}_{segment.id}_{audience_type}'
    state = 'sandbox_ok'
    note = (
        f'Sandbox: đã băm SHA-256 {len(hashed_rows)} hồ sơ ({audience_type}), '
        f'loại {excluded_dnc} hồ sơ thiếu Consent/DNC (sẽ gỡ {len(removed_rows)} hash opt-out khỏi Audience cũ).'
    )

    if ad_acc.mode == 'production':
        token = (ad_acc.sudo().access_token or '').strip()
        act_id = (ad_acc.ad_account_id or '').strip()
        if not token or not AD_ACCOUNT_RE.match(act_id):
            state = 'failed'
            note = 'Thiếu access_token hoặc ad_account_id không đúng định dạng act_<số>.'
        else:
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}',
            }
            try:
                # 1. Tạo audience nếu chưa có external_audience_id thật
                if not prev_sync or not NUMERIC_ID_RE.match(str(ext_aud_id)):
                    create_url = f'https://graph.facebook.com/{META_GRAPH_VERSION}/{act_id}/customaudiences'
                    if not is_safe_public_url(create_url):
                        raise ValueError('URL Graph API bị chặn bởi SSRF Guard.')
                    create_body = json.dumps({
                        'name': f'[DaiNam ERP] {segment.name} ({audience_type})',
                        'subtype': 'CUSTOM',
                        'customer_file_source': 'USER_PROVIDED_ONLY',
                    }).encode('utf-8')
                    req = urllib.request.Request(create_url, data=create_body, headers=headers, method='POST')
                    with safe_urlopen(req, timeout=15) as resp:
                        res_data = json.loads(resp.read().decode('utf-8', errors='ignore') or '{}')
                        if not res_data.get('id'):
                            raise ValueError('Meta API không trả về custom audience ID.')
                        ext_aud_id = str(res_data['id'])

                # 2. P0-2 FIX: Upload thực tế danh sách `hashed_rows` lên /{ext_aud_id}/users
                if hashed_rows and NUMERIC_ID_RE.match(str(ext_aud_id)):
                    users_url = f'https://graph.facebook.com/{META_GRAPH_VERSION}/{ext_aud_id}/users'
                    if not is_safe_public_url(users_url):
                        raise ValueError('URL upload users bị chặn bởi SSRF Guard.')
                    users_body = json.dumps({
                        'payload': {
                            'schema': ['EMAIL', 'PHONE'],
                            'data': hashed_rows,
                        },
                    }).encode('utf-8')
                    u_req = urllib.request.Request(users_url, data=users_body, headers=headers, method='POST')
                    with safe_urlopen(u_req, timeout=20) as u_resp:
                        u_resp.read()
                # 3. Gỡ khách đã opt-out / DNC khỏi Custom Audience cũ (DELETE /{ext_aud_id}/users) — lỗi DELETE không làm fail upload POST
                removed_api_cnt = 0
                del_warn = ''
                if removed_rows and NUMERIC_ID_RE.match(str(ext_aud_id)):
                    del_url = f'https://graph.facebook.com/{META_GRAPH_VERSION}/{ext_aud_id}/users'
                    if is_safe_public_url(del_url):
                        try:
                            del_body = json.dumps({
                                'payload': {
                                    'schema': ['EMAIL', 'PHONE'],
                                    'data': removed_rows,
                                },
                            }).encode('utf-8')
                            d_req = urllib.request.Request(del_url, data=del_body, headers=headers, method='DELETE')
                            with safe_urlopen(d_req, timeout=20) as d_resp:
                                d_resp.read()
                            removed_api_cnt = len(removed_rows)
                        except Exception as de:
                            del_warn = f' (cảnh báo gỡ opt-out: {str(de)[:120]})'
                state = 'synced'
                note = (
                    f'Production Graph API OK: upload {len(hashed_rows)} hash, '
                    f'gỡ {removed_api_cnt} hash opt-out/DNC trên audience {ext_aud_id}, tổng loại {excluded_dnc}.{del_warn}'
                )
            except Exception as e:
                state = 'failed'
                note = f'Lỗi Meta Graph API: {str(e)[:200]}'

    sync_rec = env['mkt.meta.audience.sync'].sudo().create({
        'ad_account_id': ad_acc.id,
        'segment_id': segment.id,
        'audience_type': audience_type,
        'external_audience_id': ext_aud_id,
        'total_candidates': total_candidates,
        'consented_hashed_count': len(hashed_rows),
        'excluded_dnc_count': excluded_dnc,
        'synced_at': fields.Datetime.now(),
        'state': state,
        'detail_note': note,
        'company_id': ad_acc.company_id.id if ad_acc.company_id else env.company.id,
    })
    ad_acc.sudo().write({'last_sync_at': fields.Datetime.now()})
    return sync_rec


def _compute_emq_score(user_data):
    score = 2.0
    if user_data.get('em'):
        score += 2.6
    if user_data.get('ph'):
        score += 2.4
    if user_data.get('fbc'):
        score += 1.5
    if user_data.get('fbp'):
        score += 0.8
    if user_data.get('external_id'):
        score += 0.7
    return round(min(10.0, score), 1)


def send_capi_event(
    env,
    event_name,
    event_id,
    customer=None,
    lead=None,
    order=None,
    campaign=None,
    fbc='',
    fbp='',
    value=0.0,
    currency='VND',
    ad_account=None,
):
    """
    Bắn sự kiện chuyển đổi server-side sang Meta Conversions API (CAPI):
    - Idempotent theo event_id (dùng savepoint bắt IntegrityError chống race condition).
    - Chỉ lưu SHA-256 hash trong payload_redacted_json (0 PII thô).
    - Tôn trọng ad_account.capi_qualified_only & lọc DNC/suppression.
    """
    if event_name not in ('Lead', 'QualifiedLead', 'Purchase'):
        return env['mkt.meta.capi.log'].sudo().browse()
    eid = str(event_id or '').strip()[:120]
    if not eid:
        return env['mkt.meta.capi.log'].sudo().browse()

    CapiLog = env['mkt.meta.capi.log'].sudo()
    existing = CapiLog.search([('event_id', '=', eid)], limit=1)
    if existing:
        return existing

    comp_id = False
    if campaign and getattr(campaign, 'company_id', False):
        comp_id = campaign.company_id.id
    elif customer and getattr(customer, 'company_id', False):
        comp_id = customer.company_id.id
    ad_acc = _get_active_ad_account(env, company_id=comp_id, ad_account=ad_account)
    if not ad_acc:
        return CapiLog.browse()

    if ad_acc.capi_qualified_only and event_name == 'Lead':
        return CapiLog.browse()

    raw_email = ''
    raw_phone = ''
    raw_name = ''
    ext_id = ''
    if customer and customer.exists():
        raw_email = customer.email or ''
        raw_phone = customer.phone or ''
        raw_name = customer.name or ''
        ext_id = f'cust_{customer.id}'
    elif lead and lead.exists():
        raw_email = getattr(lead, 'email_normalized', '') or (lead.contact_info if '@' in (lead.contact_info or '') else '')
        raw_phone = getattr(lead, 'phone_e164', '') or (lead.contact_info if '@' not in (lead.contact_info or '') else '')
        raw_name = lead.name or ''
        ext_id = f'lead_{lead.id}'

    em_norm = normalize_email(raw_email)
    ph_norm = normalize_phone_e164(raw_phone)
    Sup = env['mkt.suppression'].sudo()
    is_suppressed_dnc = bool(
        (customer and customer.exists() and getattr(customer, 'mkt_dnc', False))
        or (
            (em_norm or ph_norm)
            and Sup.search_count([
                ('normalized_address', 'in', [a for a in (em_norm, ph_norm) if a]),
                ('active', '=', True),
                ('is_dnc', '=', True),
            ])
        )
    )

    user_data = {'country': [_sha256_meta('vn')]}
    if not is_suppressed_dnc:
        em_h = _sha256_meta(em_norm, 'email')
        ph_h = _sha256_meta(ph_norm, 'phone')
        if em_h:
            user_data['em'] = [em_h]
        if ph_h:
            user_data['ph'] = [ph_h]
        parts = [p for p in raw_name.strip().split() if p]
        if parts:
            user_data['fn'] = [_sha256_meta(parts[-1])]
            if len(parts) > 1:
                user_data['ln'] = [_sha256_meta(parts[0])]
        if ext_id:
            user_data['external_id'] = [_sha256_meta(ext_id)]
        if fbc:
            user_data['fbc'] = str(fbc)[:255]
        if fbp:
            user_data['fbp'] = str(fbp)[:255]

    action_source = 'website' if (fbc or fbp) else 'system_generated'
    emq = _compute_emq_score(user_data)
    event_payload = {
        'event_name': event_name,
        'event_time': int(datetime.utcnow().timestamp()),
        'event_id': eid,
        'action_source': action_source,
        'user_data': user_data,
        'custom_data': {
            'currency': currency or 'VND',
            'value': round(float(value or 0.0), 2),
            'campaign_code': campaign.code if (campaign and campaign.exists()) else '',
        },
    }

    state = 'sandbox_ok'
    resp_detail = f'Sandbox CAPI OK (action={action_source}, EMQ={emq}/10, 0 PII thô).'
    if ad_acc.mode == 'production':
        token = (ad_acc.sudo().access_token or '').strip()
        px_id = (ad_acc.pixel_id or '').strip()
        if not token or not NUMERIC_ID_RE.match(px_id):
            state = 'failed'
            resp_detail = 'Thiếu access_token hoặc pixel_id không hợp lệ.'
        else:
            url = f'https://graph.facebook.com/{META_GRAPH_VERSION}/{px_id}/events'
            if is_safe_public_url(url):
                try:
                    headers = {
                        'Content-Type': 'application/json',
                        'Authorization': f'Bearer {token}',
                    }
                    body = json.dumps({'data': [event_payload]}).encode('utf-8')
                    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
                    with safe_urlopen(req, timeout=15) as resp:
                        state = 'sent'
                        resp_detail = f'Meta CAPI HTTP {resp.status} (action={action_source}, EMQ={emq}/10).'
                except urllib.error.HTTPError as he:
                    state = 'failed'
                    resp_detail = f'HTTP {he.code}: {he.reason}'
                except Exception as e:
                    state = 'failed'
                    resp_detail = f'CAPI error: {str(e)[:200]}'
            else:
                state = 'failed'
                resp_detail = 'URL CAPI bị chặn bởi SSRF Guard.'

    try:
        with env.cr.savepoint():
            return CapiLog.create({
                'ad_account_id': ad_acc.id,
                'event_name': event_name,
                'event_id': eid,
                'campaign_id': campaign.id if (campaign and campaign.exists()) else False,
                'customer_id': customer.id if (customer and customer.exists()) else False,
                'lead_id': lead.id if (lead and lead.exists()) else False,
                'order_id': order.id if (order and order.exists()) else False,
                'value': float(value or 0.0),
                'currency': currency or 'VND',
                'emq_score': emq,
                'payload_redacted_json': json.dumps(event_payload, ensure_ascii=False),
                'state': state,
                'response_detail': resp_detail,
                'occurred_at': fields.Datetime.now(),
                'company_id': ad_acc.company_id.id if ad_acc.company_id else env.company.id,
            })
    except IntegrityError:
        return CapiLog.search([('event_id', '=', eid)], limit=1)


def pull_meta_insights(env, ad_account, days=7):
    """Kéo chi phí & hiệu suất Ads Insights về mkt.ads.insight.daily và cộng tổng qua mọi tài khoản vào media_spend."""
    ad_acc = _get_active_ad_account(env, ad_account=ad_account)
    if not ad_acc:
        return 0

    Insight = env['mkt.ads.insight.daily'].sudo()
    Camp = env['mkt.campaign'].sudo()
    camps = Camp.search([
        ('state', 'in', ('running', 'done')),
        '|', ('company_id', '=', False), ('company_id', '=', ad_acc.company_id.id),
    ])
    if not camps:
        return 0

    today = fields.Date.context_today(ad_acc)
    upserted = 0

    if ad_acc.mode == 'production':
        token = (ad_acc.sudo().access_token or '').strip()
        act_id = (ad_acc.ad_account_id or '').strip()
        if not token or not AD_ACCOUNT_RE.match(act_id):
            _logger.warning('[Meta Insights Production] Invalid ad_account_id or missing token for %s', ad_acc.name)
            return 0
        since = (today - timedelta(days=max(1, int(days) - 1))).isoformat()
        until = today.isoformat()
        time_range_q = urllib.parse.quote(json.dumps({'since': since, 'until': until}), safe='')
        url = (
            f'https://graph.facebook.com/{META_GRAPH_VERSION}/{act_id}/insights'
            f'?fields=campaign_id,campaign_name,spend,impressions,clicks,date_start'
            f'&level=campaign&time_increment=1&time_range={time_range_q}'
        )
        if is_safe_public_url(url):
            try:
                req = urllib.request.Request(url, headers={'Authorization': f'Bearer {token}'}, method='GET')
                with safe_urlopen(req, timeout=15) as resp:
                    payload = json.loads(resp.read().decode('utf-8', errors='ignore') or '{}')
                    for row in payload.get('data') or []:
                        cname = (row.get('campaign_name') or '').strip()
                        # P0-4 FIX: KHÔNG fallback bừa sang camps[:1] nếu không khớp mã chiến dịch
                        matched = camps.filtered(lambda c: c.code and c.code in cname)[:1]
                        if not matched:
                            _logger.info('[Meta Insights] Skipped unmatched external campaign "%s".', cname)
                            continue
                        camp = matched
                        d_str = row.get('date_start') or today.isoformat()
                        vals = {
                            'ad_account_id': ad_acc.id,
                            'campaign_id': camp.id,
                            'date': d_str,
                            'external_campaign_id': str(row.get('campaign_id') or ''),
                            'spend': float(row.get('spend') or 0.0),
                            'impressions': int(row.get('impressions') or 0),
                            'clicks': int(row.get('clicks') or 0),
                            'company_id': ad_acc.company_id.id if ad_acc.company_id else env.company.id,
                        }
                        ex = Insight.search([('date', '=', d_str), ('ad_account_id', '=', ad_acc.id), ('campaign_id', '=', camp.id)], limit=1)
                        if ex:
                            ex.write(vals)
                        else:
                            Insight.create(vals)
                        upserted += 1
            except Exception as e:
                _logger.warning('[Meta Insights Production] %s', e)
    else:
        for camp in camps:
            target_total = float(camp.media_spend or (camp.budget * 0.4) or 4_200_000.0)
            daily_base = round(target_total / max(1, int(days)), -3)
            for d_off in range(int(days)):
                dt = today - timedelta(days=d_off)
                factor = 0.85 + ((camp.id + d_off) % 4) * 0.1
                spend = round(daily_base * factor, -2)
                imps = max(400, int(spend / 48.0))
                ctr_pct = 0.014 if (camp.id % 3 != 0) else 0.0055
                clicks = max(5, int(imps * ctr_pct))
                leads_rep = max(0, int(clicks * 0.09))
                vals = {
                    'ad_account_id': ad_acc.id,
                    'campaign_id': camp.id,
                    'date': dt,
                    'external_campaign_id': f'meta_cmp_{camp.code or camp.id}',
                    'spend': spend,
                    'impressions': imps,
                    'clicks': clicks,
                    'leads_reported': leads_rep,
                    'company_id': ad_acc.company_id.id if ad_acc.company_id else env.company.id,
                }
                ex = Insight.search([('date', '=', dt), ('ad_account_id', '=', ad_acc.id), ('campaign_id', '=', camp.id)], limit=1)
                if ex:
                    ex.write(vals)
                else:
                    Insight.create(vals)
                upserted += 1

    # P1-9 FIX: cộng tổng spend across MỌI tài khoản Ads của chiến dịch (không ghi đè account khác)
    for camp in camps:
        rows = Insight.search([('campaign_id', '=', camp.id)])
        if rows:
            camp.write({'media_spend': round(sum(rows.mapped('spend')), 2)})

    ad_acc.sudo().write({'last_sync_at': fields.Datetime.now()})
    return upserted
