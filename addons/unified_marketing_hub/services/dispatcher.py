# -*- coding: utf-8 -*-
"""
Outbox Dispatcher & Channel Adapters:
- Bốc job an toàn đồng thời bằng SQL `SELECT ... FOR UPDATE SKIP LOCKED`.
- Chuyển trạng thái `dispatching` kèm `lease_until` TRƯỚC khi gọi cổng gửi ngoài (chống gửi trùng khi DB rollback).
- Kiểm tra Staleness TTL (không xả ồ ạt tin trễ sau downtime), Quiet Hours & Exit Criteria thời gian thực.
- Exponential backoff + jitter, vượt ngưỡng retry đẩy vào Dead-Letter Queue (`mkt.dlq`).
"""
import json
import logging
import random
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from .compliance_guard import (
    adjust_for_quiet_hours,
    check_recipient_compliance,
    ensure_opt_out_footer,
    is_in_quiet_hours,
)
from .content_validator import is_safe_public_url

_logger = logging.getLogger(__name__)

LEASE_MINUTES = 5


def claim_queued_jobs(env, batch_size=50, now_utc=None):
    """
    Khóa & nhận batch job bằng `SELECT ... FOR UPDATE SKIP LOCKED` (Outbox Pattern).
    Flush ORM trước khi query SQL và invalidate cache sau khi UPDATE để đồng bộ tuyệt đối.
    """
    now = now_utc or datetime.utcnow()
    lease_until = now + timedelta(minutes=LEASE_MINUTES)
    Queue = env['mkt.dispatch.queue'].sudo()
    Queue.flush_model(['state', 'scheduled_at', 'lease_until'])
    cr = env.cr
    cr.execute(
        """
        SELECT id
          FROM mkt_dispatch_queue
         WHERE state = 'queued'
           AND (scheduled_at IS NULL OR scheduled_at <= %s)
         ORDER BY scheduled_at ASC NULLS FIRST, id ASC
         LIMIT %s
         FOR UPDATE SKIP LOCKED
        """,
        (now, int(batch_size)),
    )
    ids = [row[0] for row in cr.fetchall()]
    if not ids:
        return Queue.browse()

    cr.execute(
        """
        UPDATE mkt_dispatch_queue
           SET state = 'dispatching',
               lease_until = %s,
               write_date = %s
         WHERE id = ANY(%s)
        """,
        (lease_until, now, ids),
    )
    jobs = Queue.browse(ids)
    jobs.invalidate_recordset(['state', 'lease_until', 'write_date'])
    return jobs


def send_via_adapter(job):
    """
    Gửi tin qua Channel Adapter tương ứng.
    - Chế độ `sandbox`: mô phỏng gửi thật (hỗ trợ cờ `simulate_failure` / `simulate_soft_bounce` / `simulate_hard_bounce` cho test).
    - Chế độ `production`: gửi qua Odoo SMTP (`mail.mail`) cho Email, hoặc HTTP Webhook/API cho SMS/ZNS/Social.
    Trả về dict: {'ok': bool, 'external_msg_id': str, 'error_code': str, 'error': str, 'bounce_type': 'hard'|'soft'|None}.
    """
    account = job.channel_account_id
    mode = account.mode if account else 'sandbox'

    # Hỗ trợ kịch bản kiểm thử lỗi/bounce có kiểm soát
    if job.env.context.get('mkt_simulate_error'):
        return {
            'ok': False,
            'error_code': str(job.env.context.get('mkt_simulate_error_code') or '429'),
            'error': str(job.env.context.get('mkt_simulate_error')),
            'bounce_type': job.env.context.get('mkt_simulate_bounce'),
        }

    if mode == 'sandbox':
        ext_id = f'SBX-{job.channel_type.upper()}-{uuid.uuid4().hex[:10]}'
        return {
            'ok': True,
            'external_msg_id': ext_id,
            'delivered_immediately': True,
        }

    # Production adapters
    if job.channel_type == 'email':
        try:
            mail_vals = {
                'subject': job.rendered_subject or (job.content_id.subject if job.content_id else 'Thông báo từ DaiNam Tech'),
                'body_html': job.rendered_body or '',
                'email_to': job.normalized_address,
                'email_from': (account.sender_identity if account and account.sender_identity else 'marketing@dainamtech.vn'),
            }
            mail = job.env['mail.mail'].sudo().create(mail_vals)
            mail.send()
            return {'ok': True, 'external_msg_id': f'SMTP-{mail.id}', 'delivered_immediately': False}
        except Exception as e:
            return {'ok': False, 'error_code': 'SMTP_ERR', 'error': str(e)[:300], 'bounce_type': 'soft'}

    if job.channel_type in ('sms', 'zalo_zns', 'facebook', 'instagram', 'linkedin', 'youtube', 'web_push'):
        endpoint = (account.api_endpoint or '').strip() if account else ''
        if not endpoint or not is_safe_public_url(endpoint):
            return {
                'ok': False,
                'error_code': 'INVALID_ENDPOINT',
                'error': 'Endpoint gateway production không hợp lệ hoặc bị chặn bởi lớp bảo vệ SSRF.',
                'bounce_type': None,
            }
        payload = {
            'to': job.normalized_address,
            'sender': account.sender_identity or '',
            'channel': job.channel_type,
            'subject': job.rendered_subject or '',
            'body': job.rendered_body or '',
            'campaign_code': job.campaign_id.code if job.campaign_id else '',
        }
        headers = {'Content-Type': 'application/json'}
        if account.api_key:
            headers['Authorization'] = f'Bearer {account.api_key}'
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode('utf-8'),
            headers=headers,
            method='POST',
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode('utf-8', errors='ignore')
                return {'ok': True, 'external_msg_id': f'API-{resp.status}-{uuid.uuid4().hex[:8]}', 'raw': raw[:200]}
        except urllib.error.HTTPError as he:
            return {'ok': False, 'error_code': str(he.code), 'error': f'HTTP {he.code}: {he.reason}', 'bounce_type': 'soft' if he.code == 429 else None}
        except Exception as e:
            return {'ok': False, 'error_code': 'NET_ERR', 'error': str(e)[:300], 'bounce_type': None}

    return {'ok': False, 'error_code': 'UNSUPPORTED', 'error': f'Kênh không hỗ trợ: {job.channel_type}'}


def process_dispatch_batch(env, batch_size=50, now_utc=None):
    """Xử lý 1 batch job Outbox kèm toàn bộ chốt chặn Staleness TTL, Quiet Hours, Compliance, Exit Criteria và DLQ."""
    now = now_utc or datetime.utcnow()
    jobs = claim_queued_jobs(env, batch_size=batch_size, now_utc=now)
    processed = 0

    for job in jobs:
        processed += 1
        # 1. Kiểm tra Staleness TTL (chống xả ồ ạt sau downtime kéo dài)
        ttl_hours = job.staleness_ttl_hours or 6
        if job.scheduled_at and (now - job.scheduled_at) > timedelta(hours=ttl_hours):
            job.write({
                'state': 'stale_pending_review',
                'lease_until': False,
                'last_error': f'Job trễ quá {ttl_hours} giờ (Staleness TTL) — tạm giữ chờ quản trị viên duyệt lại.',
            })
            continue

        # 2. Kiểm tra Quiet Hours giờ Việt Nam cho SMS/ZNS quảng cáo
        if job.channel_type in ('sms', 'zalo_zns') and is_in_quiet_hours(now):
            next_slot, _ = adjust_for_quiet_hours(now)
            job.write({
                'state': 'queued',
                'scheduled_at': next_slot,
                'lease_until': False,
                'last_error': 'Ngoài khung giờ 07:00–22:00 (NĐ 91/2020/NĐ-CP) — tự động dời sang 07:00 sáng hôm sau.',
            })
            continue

        # 3. Kiểm tra lại đối tượng còn tồn tại & Exit Criteria (đã mua hàng / khiếu nại mở / opt-out)
        exit_reason = job._check_runtime_exit_criteria()
        if exit_reason:
            job.write({
                'state': 'skipped_compliance',
                'lease_until': False,
                'last_error': exit_reason,
            })
            if job.trace_id and job.trace_id.state in ('scheduled', 'running'):
                job.trace_id.write({'state': 'cancelled', 'result_note': exit_reason})
            continue

        # 4. Kiểm tra tuân thủ pháp lý VN tại thời điểm thực thi (Suppression, DNC, Consent, Freq Cap 3/24h)
        require_consent = bool(job.campaign_id.require_consent) if job.campaign_id else True
        allowed, code, detail = check_recipient_compliance(
            env,
            job.normalized_address,
            job.channel_type,
            require_consent=require_consent,
            now_utc=now,
        )
        if not allowed:
            job.write({
                'state': 'skipped_compliance',
                'lease_until': False,
                'last_error': f'[{code}] {detail}',
            })
            if job.trace_id and job.trace_id.state in ('scheduled', 'running'):
                job.trace_id.write({'state': 'skipped', 'result_note': detail})
            continue

        # 5. Kiểm tra ví SMS/ZNS trước khi gửi
        account = job.channel_account_id
        if account and job.channel_type in ('sms', 'zalo_zns') and job.estimated_cost > 0:
            if account.wallet_balance < job.estimated_cost:
                job._handle_failure('INSUFFICIENT_WALLET', f'Số dư ví {account.name} không đủ ({account.wallet_balance:,.0f} ₫ < {job.estimated_cost:,.0f} ₫).', now)
                continue

        # 6. Chèn bắt buộc hướng dẫn từ chối (NĐ 91/2020/NĐ-CP)
        final_body = ensure_opt_out_footer(job.channel_type, job.rendered_body, job.unsubscribe_url or '')
        if final_body != job.rendered_body:
            job.rendered_body = final_body

        # 7. Gửi qua Adapter
        res = send_via_adapter(job)
        if res.get('ok'):
            actual_cost = job.estimated_cost or 0.0
            if account and actual_cost > 0 and job.channel_type in ('sms', 'zalo_zns'):
                account.sudo().write({'wallet_balance': max(0.0, account.wallet_balance - actual_cost)})

            new_state = 'delivered' if res.get('delivered_immediately') else 'sent'
            job.write({
                'state': new_state,
                'external_msg_id': res.get('external_msg_id') or '',
                'sent_at': now,
                'delivered_at': now if new_state == 'delivered' else False,
                'actual_cost': actual_cost,
                'lease_until': False,
                'last_error': False,
            })
            # Ghi sự kiện Tracking
            env['mkt.tracking.event'].sudo().create({
                'dispatch_id': job.id,
                'campaign_id': job.campaign_id.id if job.campaign_id else False,
                'customer_id': job.customer_id.id if job.customer_id else False,
                'lead_id': job.lead_id.id if job.lead_id else False,
                'event_type': 'delivered' if new_state == 'delivered' else 'sent',
                'occurred_at': now,
                'metadata_json': json.dumps({'external_msg_id': res.get('external_msg_id') or ''}),
            })
            if job.trace_id:
                job.trace_id.write({'state': 'done', 'executed_at': now, 'result_note': f'Gửi thành công ({res.get("external_msg_id")})'})
        else:
            bounce = res.get('bounce_type')
            if bounce == 'hard':
                job.write({
                    'state': 'bounced_hard',
                    'lease_until': False,
                    'last_error': res.get('error') or 'Hard bounce',
                })
                env['mkt.suppression'].sudo().register_suppression(
                    job.normalized_address, job.channel_type, 'hard_bounce', note=res.get('error') or ''
                )
            else:
                job._handle_failure(res.get('error_code') or 'ERR', res.get('error') or 'Unknown gateway error', now, is_soft_bounce=(bounce == 'soft'))

    return processed


def compute_backoff_seconds(retry_count):
    base = 30 * (2 ** max(0, int(retry_count) - 1))
    jitter = random.randint(1, 15)
    return min(base + jitter, 3600)
