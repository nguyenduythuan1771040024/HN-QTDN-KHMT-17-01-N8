/** @odoo-module **/

import { Component, proxy, useProps, onMounted, markup } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

function renderAiDigestHtml(text) {
    if (!text) return markup("");
    const esc = String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\r\n/g, "\n");
    const inline = (s) => s
        .replace(/`([^`\n]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");
    const out = [];
    let listType = null;
    let inQuote = false;
    const closeList = () => { if (listType) { out.push(`</${listType}>`); listType = null; } };
    const closeQuote = () => { if (inQuote) { out.push("</blockquote>"); inQuote = false; } };
    for (const rawLine of esc.split("\n")) {
        const line = rawLine.trim();
        if (!line) { closeList(); closeQuote(); continue; }
        if (/^&gt;\s?/.test(line)) {
            closeList();
            if (!inQuote) { out.push("<blockquote>"); inQuote = true; }
            out.push(`<p>${inline(line.replace(/^&gt;\s?/, ""))}</p>`);
            continue;
        }
        closeQuote();
        const hm = line.match(/^#{1,4}\s+(.+)$/);
        if (hm) { closeList(); out.push(`<h4>${inline(hm[1])}</h4>`); continue; }
        const um = line.match(/^[-*•✓]\s+(.+)$/);
        if (um) {
            if (listType !== "ul") { closeList(); out.push("<ul>"); listType = "ul"; }
            out.push(`<li>${inline(um[1])}</li>`);
            continue;
        }
        const om = line.match(/^\d+[.)]\s+(.+)$/);
        if (om) {
            if (listType !== "ol") { closeList(); out.push("<ol>"); listType = "ol"; }
            out.push(`<li>${inline(om[1])}</li>`);
            continue;
        }
        closeList();
        out.push(`<p>${inline(line)}</p>`);
    }
    closeQuote(); closeList();
    return markup(out.join(""));
}

export class MktCommandCenter extends Component {
    static template = "unified_marketing_hub.CommandCenter";
    props = useProps();

    setup() {
        this.formatAiMarkdown = renderAiDigestHtml;
        this.action = useService("action");
        this.state = proxy({
            data: null,
            loading: false,
            error: "",
            notice: "",
            attributionModel: "last_touch",
            dateRange: "all",
            activeViewTab: "overview", // overview | growth | ops
            toolsMenuOpen: false,
            syncMenuOpen: false,
            // Trace Waterfall Drawer
            traceDrawerOpen: false,
            traceLoading: false,
            traceTab: "timeline",
            traceDetail: null,
            // Pre-Flight Audit Drawer
            preflightDrawerOpen: false,
            preflightLoading: false,
            preflightReport: null,
            // B2B Blueprints Drawer
            blueprintDrawerOpen: false,
            creatingBlueprint: "",
            // Bulk DLQ & A/B Winner
            retryingDlq: false,
            pickingWinnerId: null,
            // Closed-Loop Optimizer & Meta Ads
            runningOptimizer: false,
            syncingMeta: false,
            decidingRecId: null,
            // AI Campaign Brief Copilot & Executive Digest
            aiBriefDrawerOpen: false,
            aiBriefRunning: false,
            aiBriefResult: null,
            aiBriefForm: {
                goal: "lead_gen",
                brief_text: "Chạy quảng cáo Facebook thu hút Lead doanh nghiệp B2B quan tâm phần mềm ERP, có Email hợp lệ",
                budget: 15000000,
                target_roas: 3.0,
                product_id: "",
            },
            digestLoading: false,
            executiveDigest: null,
            // Multi-Channel CQRS Simulator Drawer
            simDrawerOpen: false,
            simRunning: false,
            simResults: [],
            simForm: {
                customer_id: "",
                recipient_name: "",
                email: "",
                phone: "",
                telegram_chat_id: "",
                subject: "Đặc quyền nâng cấp DaiNam ERP 20 & Trợ lý AI — Ưu đãi 20% Quý này",
                body: "Trải nghiệm hệ sinh thái 11 phân hệ hợp nhất giúp giảm 40% chi phí vận hành và tự động hóa báo cáo CEO theo thời gian thực. Bấm xem chi tiết để nhận gói tư vấn 1-1 miễn phí.",
                priority: "high",
                simulate_mode: "normal",
                channels: ["in_app", "email", "telegram", "zalo_zns", "web_push", "webhook"],
            },
        });
        onMounted(() => this.loadData());
    }

    async loadData() {
        this.state.loading = true;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/command_center", {
                attribution_model: this.state.attributionModel,
                date_range: this.state.dateRange,
            });
            this.state.data = res;
            if (res && res.demo_recipients && res.demo_recipients.length && !this.state.simForm.customer_id) {
                this.onPickSimCustomer(res.demo_recipients[0].id);
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Không thể tải dữ liệu Trung tâm Marketing. Vui lòng thử lại.";
        } finally {
            this.state.loading = false;
        }
    }

    async changeAttribution(modelKey) {
        this.state.attributionModel = modelKey;
        await this.loadData();
    }

    async changeDateRange(rangeKey) {
        this.state.dateRange = rangeKey;
        await this.loadData();
    }

    setViewTab(tab) {
        this.state.activeViewTab = tab;
        this.state.toolsMenuOpen = false;
        this.state.syncMenuOpen = false;
    }

    runToolAction(fn) {
        this.state.toolsMenuOpen = false;
        this.state.syncMenuOpen = false;
        if (typeof fn === "function") fn();
    }

    async resetCircuit(accountId) {
        try {
            const res = await rpc("/mkt_hub/channels/reset_circuit", { account_id: accountId });
            if (res && res.ok) {
                this.state.notice = "Đã khôi phục cầu dao về trạng thái ổn định (CLOSED).";
                await this.loadData();
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Không thể khôi phục cầu dao.";
        }
    }

    // ==================== TRACE WATERFALL DRAWER ====================
    async openTraceDrawer(dispatchId) {
        this.state.traceDrawerOpen = true;
        this.state.traceLoading = true;
        this.state.traceTab = "timeline";
        this.state.traceDetail = null;
        try {
            const res = await rpc("/mkt_hub/dispatch/trace", { dispatch_id: dispatchId });
            if (res && res.ok) {
                this.state.traceDetail = res.dispatch;
            }
        } finally {
            this.state.traceLoading = false;
        }
    }

    closeTraceDrawer() {
        this.state.traceDrawerOpen = false;
    }

    getTraceStepPct(ms) {
        const d = this.state.traceDetail;
        if (!d || !d.traces || !d.traces.length) return 10;
        const maxMs = Math.max(1, ...d.traces.map((t) => Number(t.duration_ms || 0)));
        return Math.max(8, Math.round((Number(ms || 0) / maxMs) * 100));
    }

    // ==================== MULTI-CHANNEL SIMULATOR DRAWER ====================
    openSimDrawer() {
        this.state.simDrawerOpen = true;
        this.state.simResults = [];
    }

    closeSimDrawer() {
        this.state.simDrawerOpen = false;
    }

    // ==================== PRE-FLIGHT AUDIT DRAWER ====================
    async openPreflightDrawer(campaignId) {
        this.state.preflightDrawerOpen = true;
        this.state.preflightLoading = true;
        this.state.preflightReport = null;
        try {
            const res = await rpc("/mkt_hub/campaign/preflight", { campaign_id: campaignId });
            if (res && res.ok) {
                this.state.preflightReport = res.report;
            } else {
                this.state.error = (res && res.error) || "Không thể chạy kiểm tra Pre-Flight.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi chạy kiểm tra Pre-Flight.";
        } finally {
            this.state.preflightLoading = false;
        }
    }

    closePreflightDrawer() {
        this.state.preflightDrawerOpen = false;
    }

    openPreflightCampaign() {
        if (!this.state.preflightReport) return;
        const id = this.state.preflightReport.campaign_id;
        const nm = this.state.preflightReport.campaign_name;
        this.closePreflightDrawer();
        this.openRecord("mkt.campaign", id, nm);
    }

    // ==================== B2B IT BLUEPRINTS DRAWER ====================
    openBlueprintDrawer() {
        this.state.blueprintDrawerOpen = true;
    }

    closeBlueprintDrawer() {
        this.state.blueprintDrawerOpen = false;
    }

    async createFromBlueprint(bpKey) {
        this.state.creatingBlueprint = bpKey;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/campaign/create_blueprint", { blueprint_key: bpKey });
            if (res && res.ok) {
                this.state.blueprintDrawerOpen = false;
                this.state.notice = `Đã khởi tạo nhanh chiến dịch "${res.name}" (${res.code}) kèm 3 mẫu nội dung, Thẻ VIP & Công việc KPI.`;
                await this.loadData();
                this.openRecord("mkt.campaign", res.campaign_id, res.name);
            } else {
                this.state.error = (res && res.error) || "Không thể khởi tạo chiến dịch mẫu.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi khởi tạo chiến dịch mẫu.";
        } finally {
            this.state.creatingBlueprint = "";
        }
    }

    // ==================== A/B WINNER & BULK DLQ RETRY ====================
    async pickAbWinner(campaignId, variant) {
        this.state.pickingWinnerId = campaignId;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/campaign/pick_winner", {
                campaign_id: campaignId,
                winner_variant: variant,
            });
            if (res && res.ok) {
                this.state.notice = `Đã chốt Biến thể ${res.winner_variant} thắng cuộc và đẩy ${res.holdout_enqueued} tin cho nhóm Holdout còn lại.`;
                await this.loadData();
            } else {
                this.state.error = (res && res.error) || "Không thể chốt bản A/B thắng cuộc.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi chốt bản A/B thắng cuộc.";
        } finally {
            this.state.pickingWinnerId = null;
        }
    }

    async bulkRetryDlq() {
        this.state.retryingDlq = true;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/dlq/bulk_retry", { run_now: true });
            if (res && res.ok) {
                this.state.notice = `Đã đưa lại ${res.retried} tin lỗi vào hàng đợi và xử lý ${res.processed} bản ghi.`;
                await this.loadData();
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Không thể thử lại hàng loạt tin lỗi.";
        } finally {
            this.state.retryingDlq = false;
        }
    }

    openCampaignCalendar() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Lịch Chiến dịch Marketing",
            res_model: "mkt.campaign",
            views: [[false, "calendar"], [false, "kanban"], [false, "list"], [false, "form"]],
            target: "current",
        });
    }

    onPickSimCustomer(custId) {
        const list = (this.state.data && this.state.data.demo_recipients) || [];
        const c = list.find((x) => String(x.id) === String(custId));
        this.state.simForm.customer_id = custId ? String(custId) : "";
        if (c) {
            this.state.simForm.recipient_name = c.name || "";
            this.state.simForm.email = c.email || "";
            this.state.simForm.phone = c.phone || "";
            this.state.simForm.telegram_chat_id = c.telegram_chat_id || "";
        }
    }

    toggleSimChannel(chKey) {
        const cur = this.state.simForm.channels || [];
        if (cur.includes(chKey)) {
            this.state.simForm.channels = cur.filter((k) => k !== chKey);
        } else {
            this.state.simForm.channels = [...cur, chKey];
        }
    }

    isSimChannelSelected(chKey) {
        return (this.state.simForm.channels || []).includes(chKey);
    }

    isSameId(a, b) {
        if (a === false || a === null || a === undefined || a === "") return false;
        if (b === false || b === null || b === undefined || b === "") return false;
        return String(a) === String(b);
    }

    async runMultiChannelSimulator() {
        if (!this.state.simForm.channels.length) {
            this.state.error = "Vui lòng chọn ít nhất 1 kênh để gửi thử.";
            return;
        }
        this.state.simRunning = true;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/simulator/send", {
                channels: this.state.simForm.channels,
                customer_id: this.state.simForm.customer_id ? Number(this.state.simForm.customer_id) : null,
                recipient_name: this.state.simForm.recipient_name,
                email: this.state.simForm.email,
                phone: this.state.simForm.phone,
                telegram_chat_id: this.state.simForm.telegram_chat_id,
                subject: this.state.simForm.subject,
                body: this.state.simForm.body,
                priority: this.state.simForm.priority,
                simulate_mode: this.state.simForm.simulate_mode,
            });
            if (res && res.ok) {
                this.state.simResults = res.results || [];
                await this.loadData();
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Gửi thử đa kênh thất bại.";
        } finally {
            this.state.simRunning = false;
        }
    }

    // ==================== FORMATTERS & NAVIGATION ====================
    formatCompactMoney(val) {
        const n = Number(val || 0);
        if (n >= 1e9) return (n / 1e9).toFixed(2).replace(/\.00$/, "") + " Tỷ ₫";
        if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + " Tr ₫";
        return new Intl.NumberFormat("vi-VN").format(Math.round(n)) + " ₫";
    }

    getFunnelPct(count) {
        const d = this.state.data;
        if (!d || !d.funnel || !d.funnel.length) return 0;
        const maxVal = Math.max(1, ...d.funnel.map((s) => s.count || 0));
        return Math.max(count > 0 ? 6 : 0, Math.round(((count || 0) / maxVal) * 100));
    }

    cleanStageLabel(stage) {
        return String(stage || "").replace(/^\d+\.\s*/, "");
    }

    getChannelBarWidth(ch) {
        if (!ch) return 0;
        return Math.min(100, Math.max(ch.rate || 0, (ch.volume || 0) > 0 ? 8 : 0));
    }

    getChannelLabel(chKey) {
        const m = {
            email: "Email SMTP",
            telegram: "Telegram Bot",
            zalo_zns: "Zalo ZNS",
            web_push: "Web Push",
            in_app: "In-App Inbox",
            webhook: "Discord / Slack",
            sms: "SMS Brandname",
            social: "Mạng xã hội",
        };
        return m[chKey] || chKey;
    }

    getStateBadge(st) {
        const m = {
            running: "mkt-badge mkt-badge-ok",
            delivered: "mkt-badge mkt-badge-ok",
            opened: "mkt-badge mkt-badge-ok",
            clicked: "mkt-badge mkt-badge-ok",
            replied: "mkt-badge mkt-badge-ok",
            fallback_success: "mkt-badge mkt-badge-info",
            sent: "mkt-badge mkt-badge-info",
            approved: "mkt-badge mkt-badge-info",
            queued: "mkt-badge mkt-badge-muted",
            pending_approval: "mkt-badge mkt-badge-warn",
            skipped_compliance: "mkt-badge mkt-badge-warn",
            stale_pending_review: "mkt-badge mkt-badge-warn",
            expired: "mkt-badge mkt-badge-warn",
            paused: "mkt-badge mkt-badge-muted",
            done: "mkt-badge mkt-badge-muted",
            dlq: "mkt-badge mkt-badge-danger",
            failed: "mkt-badge mkt-badge-danger",
            bounced_hard: "mkt-badge mkt-badge-danger",
            cancelled: "mkt-badge mkt-badge-danger",
        };
        return m[st] || "mkt-badge mkt-badge-muted";
    }

    getStateLabel(st) {
        const m = {
            draft: "Bản nháp",
            pending_approval: "Chờ duyệt ngân sách",
            approved: "Đã duyệt",
            running: "Đang chạy",
            paused: "Tạm dừng",
            done: "Hoàn thành",
            cancelled: "Đã hủy",
            queued: "Đang chờ gửi",
            dispatching: "Đang gửi",
            sent: "Đã gửi",
            delivered: "Đã nhận",
            fallback_success: "Thành công (Dự phòng)",
            opened: "Đã mở",
            clicked: "Đã nhấn link",
            replied: "Đã phản hồi",
            bounced_soft: "Lỗi tạm thời",
            bounced_hard: "Địa chỉ sai",
            opt_out: "Đã hủy nhận",
            failed: "Chờ thử lại",
            skipped_compliance: "Chặn pháp lý",
            stale_pending_review: "Trễ hạn gửi",
            expired: "Hết hạn hiệu lực",
            dlq: "Cần xử lý lỗi",
        };
        return m[st] || st;
    }

    getCircuitBadge(st) {
        if (st === "open") return "mkt-badge mkt-badge-danger";
        if (st === "half_open") return "mkt-badge mkt-badge-warn";
        return "mkt-badge mkt-badge-ok";
    }

    getCircuitLabel(st) {
        if (st === "open") return "Ngắt mạch";
        if (st === "half_open") return "Thăm dò";
        return "Ổn định";
    }

    async runOptimizerNow() {
        this.state.runningOptimizer = true;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/optimizer/run", {});
            if (res && res.ok) {
                const r = res.result || {};
                this.state.notice = `Đã chạy Vòng lặp Tối ưu 6 bước (${r.analyzed || 0} chiến dịch, ${r.recommendations || 0} đề xuất).`;
                await this.loadData();
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Không thể chạy Vòng lặp Tối ưu.";
        } finally {
            this.state.runningOptimizer = false;
        }
    }

    async decideRecommendation(recId, decision) {
        this.state.decidingRecId = recId;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/optimizer/decide", { rec_id: recId, decision });
            if (res && res.ok) {
                this.state.notice = decision === "approve"
                    ? `Đã duyệt & áp dụng: ${res.note || "Thành công"}`
                    : "Đã bỏ qua đề xuất tối ưu.";
                await this.loadData();
            } else {
                this.state.error = (res && res.error) || "Không thể xử lý đề xuất.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi khi xử lý đề xuất.";
        } finally {
            this.state.decidingRecId = null;
        }
    }

    async syncMetaAds(syncAction) {
        this.state.syncingMeta = true;
        this.state.error = "";
        try {
            const res = await rpc("/mkt_hub/meta/sync", { sync_action: syncAction });
            if (res && res.ok) {
                this.state.notice = syncAction === "audiences"
                    ? `Đã đồng bộ ${res.synced || 0} Audience (SHA-256 + lọc Consent/DNC) sang Meta Ads.`
                    : `Đã kéo ${res.synced || 0} dòng Meta Ads Insights & cập nhật chi phí chiến dịch.`;
                await this.loadData();
            } else {
                this.state.error = (res && res.error) || "Chưa thể đồng bộ Meta Ads.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi đồng bộ Meta Ads.";
        } finally {
            this.state.syncingMeta = false;
        }
    }

    getRecPriorityBadge(prio) {
        if (prio === "high") return "mkt-badge mkt-badge-danger";
        if (prio === "medium") return "mkt-badge mkt-badge-warn";
        return "mkt-badge mkt-badge-info";
    }

    getRecPriorityLabel(prio) {
        if (prio === "high") return "Ưu tiên Cao";
        if (prio === "medium") return "Trung bình";
        return "Thấp";
    }

    // ==================== AI CAMPAIGN BRIEF COPILOT & DIGEST ====================
    openAiBriefDrawer() {
        this.state.aiBriefDrawerOpen = true;
        this.state.aiBriefResult = null;
        this.state.error = "";
    }

    closeAiBriefDrawer() {
        this.state.aiBriefDrawerOpen = false;
    }

    updateAiBriefField(field, value) {
        this.state.aiBriefForm[field] = value;
    }

    async submitAiBrief() {
        if (!(this.state.aiBriefForm.brief_text || "").trim()) {
            this.state.error = "Vui lòng nhập mô tả mục tiêu chiến dịch.";
            return;
        }
        this.state.aiBriefRunning = true;
        this.state.error = "";
        this.state.aiBriefResult = null;
        try {
            const pid = this.state.aiBriefForm.product_id ? [parseInt(this.state.aiBriefForm.product_id, 10)] : [];
            const res = await rpc("/mkt_hub/ai/create_campaign_brief", {
                brief_text: this.state.aiBriefForm.brief_text,
                goal: this.state.aiBriefForm.goal,
                budget: parseFloat(this.state.aiBriefForm.budget) || 10000000,
                target_roas: parseFloat(this.state.aiBriefForm.target_roas) || 3.0,
                product_ids: pid,
                channels: ["email", "in_app"],
            });
            if (res && res.ok) {
                this.state.aiBriefResult = res;
                this.state.notice = `AI Copilot đã tạo chiến dịch nháp ${res.code} (chờ duyệt).`;
                await this.loadData();
            } else {
                this.state.error = (res && res.error) || "Không thể tạo chiến dịch từ AI Brief.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi khi gọi AI Brief Copilot.";
        } finally {
            this.state.aiBriefRunning = false;
        }
    }

    openAiDraftCampaign() {
        if (!this.state.aiBriefResult) return;
        const cid = this.state.aiBriefResult.campaign_id;
        const cname = this.state.aiBriefResult.name;
        this.closeAiBriefDrawer();
        this.openRecord("mkt.campaign", cid, cname);
    }

    async loadExecutiveDigest() {
        this.state.digestLoading = true;
        this.state.error = "";
        try {
            const daysMap = { "7d": 7, "30d": 30, "90d": 90, "all": 30 };
            const wDays = daysMap[this.state.dateRange] || 30;
            const res = await rpc("/mkt_hub/ai/executive_digest", { window_days: wDays });
            if (res && res.ok) {
                this.state.executiveDigest = res.digest;
            } else {
                this.state.error = (res && res.error) || "Không thể tạo bản tóm tắt AI.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Lỗi khi tạo bản tóm tắt AI điều hành.";
        } finally {
            this.state.digestLoading = false;
        }
    }

    openNewCampaign() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Tạo Chiến dịch Marketing mới",
            res_model: "mkt.campaign",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openModel(model, name, views = [[false, "list"], [false, "form"]]) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views,
            target: "current",
        });
    }

    openRecord(model, resId, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openClient(tag, name) {
        this.action.doAction({
            type: "ir.actions.client",
            tag,
            name,
        });
    }
}

registry.category("actions").add("unified_marketing_hub.command_center", MktCommandCenter);
