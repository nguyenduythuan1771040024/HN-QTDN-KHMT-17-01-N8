/** @odoo-module **/

import { Component, proxy, useProps, onMounted, onWillUnmount, markup } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

function renderAiBriefHtml(text) {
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

export class ExecutiveDashboard extends Component {
    static template = "erp_dashboard.ExecutiveDashboard";
    props = useProps();

    setup() {
        this.formatAiMarkdown = renderAiBriefHtml;
        this.action = useService("action");
        this.state = proxy({
            data: null,
            loading: false,
            syncDone: false,
            hoveredSeg: null,
            refreshingAi: false,
            lastUpdated: "",
            activeTab: "sales", // sales | ops | ai
            briefExpanded: false,
        });
        this._syncTimer = null;
        onMounted(() => this.loadData());
        onWillUnmount(() => {
            if (this._syncTimer) clearTimeout(this._syncTimer);
        });
    }

    setHoveredSeg(seg) {
        this.state.hoveredSeg = seg || null;
    }

    getDonutCenterValue() {
        if (this.state.hoveredSeg) return this.state.hoveredSeg.count;
        return this.state.data ? this.state.data.order_count : 0;
    }

    getDonutCenterLabel() {
        if (this.state.hoveredSeg) return this.state.hoveredSeg.label;
        return "Đơn hàng";
    }

    setTab(tab) {
        this.state.activeTab = tab;
    }

    toggleBrief() {
        this.state.briefExpanded = !this.state.briefExpanded;
    }

    async loadData() {
        this.state.loading = true;
        try {
            const res = await rpc("/erp_dashboard/kpis", {});
            this.state.data = res;
            const now = new Date();
            this.state.lastUpdated = now.toLocaleTimeString("vi-VN", {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
            });
            this.state.syncDone = true;
            if (this._syncTimer) clearTimeout(this._syncTimer);
            this._syncTimer = setTimeout(() => { this.state.syncDone = false; }, 1600);
        } finally {
            this.state.loading = false;
        }
    }

    async refreshAiBriefing() {
        this.state.refreshingAi = true;
        try {
            const res = await rpc("/erp_dashboard/refresh_ai_briefing", {});
            if (res && res.ok && this.state.data) {
                this.state.data.ai_summary = res.ai_summary;
            }
            await this.loadData();
        } finally {
            this.state.refreshingAi = false;
        }
    }

    formatMoney(val) {
        return new Intl.NumberFormat("vi-VN").format(Math.round(val || 0)) + " ₫";
    }

    formatCompactMoney(val) {
        const n = Number(val || 0);
        if (n >= 1e9) return (n / 1e9).toFixed(2).replace(/\.00$/, "") + " Tỷ ₫";
        if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + " Tr ₫";
        return new Intl.NumberFormat("vi-VN").format(Math.round(n)) + " ₫";
    }

    getInitials(name) {
        if (!name) return "?";
        const parts = String(name).trim().split(/\s+/);
        if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }

    getOrderStateMeta(st) {
        const map = {
            done: { label: "Hoàn thành", cls: "erp-pill-success" },
            shipping: { label: "Đang giao", cls: "erp-pill-warn" },
            confirmed: { label: "Đã xác nhận", cls: "erp-pill-info" },
            draft: { label: "Bản nháp", cls: "erp-pill-muted" },
            cancel: { label: "Đã hủy", cls: "erp-pill-danger" },
        };
        return map[st] || { label: st, cls: "erp-pill-muted" };
    }

    getTaskStateMeta(st) {
        const map = {
            done: { label: "Xong", cls: "erp-pill-success" },
            in_progress: { label: "Đang làm", cls: "erp-pill-info" },
            todo: { label: "Cần làm", cls: "erp-pill-warn" },
            cancel: { label: "Hủy", cls: "erp-pill-danger" },
        };
        return map[st] || { label: st, cls: "erp-pill-muted" };
    }

    getDonutSegments() {
        const d = this.state.data;
        if (!d || !d.order_states) return [];
        const s = d.order_states;
        const total = Math.max(1, (s.done || 0) + (s.shipping || 0) + (s.confirmed || 0) + (s.draft || 0) + (s.cancel || 0));
        const C = 2 * Math.PI * 52; // radius 52 -> circumference ~326.73
        const items = [
            { key: "done", label: "Hoàn thành", count: s.done || 0, color: "#047857" },
            { key: "shipping", label: "Đang giao", count: s.shipping || 0, color: "#c98a2e" },
            { key: "confirmed", label: "Đã xác nhận", count: s.confirmed || 0, color: "#1e40af" },
            { key: "draft", label: "Bản nháp", count: s.draft || 0, color: "#64748b" },
            { key: "cancel", label: "Đã hủy", count: s.cancel || 0, color: "#c05656" },
        ];
        let offset = 0;
        return items.map((it) => {
            const pct = (it.count / total) * 100;
            const len = (it.count / total) * C;
            const seg = {
                ...it,
                pct: Math.round(pct),
                dasharray: `${len.toFixed(2)} ${(C - len).toFixed(2)}`,
                dashoffset: (-offset).toFixed(2),
            };
            offset += len;
            return seg;
        });
    }

    getCollectionPct() {
        const d = this.state.data;
        if (!d) return 0;
        const total = (d.paid_revenue || 0) + (d.unpaid_revenue || 0);
        if (total <= 0) return 0;
        return Math.round(((d.paid_revenue || 0) / total) * 100);
    }

    getTaskPct(count) {
        const d = this.state.data;
        if (!d || !d.task_total) return 0;
        return Math.round(((count || 0) / d.task_total) * 100);
    }

    openList(model, name, views = [[false, "list"], [false, "form"]]) {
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

    openClientAction(tag, name) {
        this.action.doAction({
            type: "ir.actions.client",
            tag,
            name,
        });
    }
}

registry.category("actions").add("erp_dashboard.executive", ExecutiveDashboard);
