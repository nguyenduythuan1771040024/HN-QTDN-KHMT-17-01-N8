/** @odoo-module **/

import { Component, proxy, useProps, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

export class MktCommandCenter extends Component {
    static template = "unified_marketing_hub.CommandCenter";
    props = useProps();

    setup() {
        this.action = useService("action");
        this.state = proxy({
            data: null,
            loading: false,
            attributionModel: "last_touch",
        });
        onMounted(() => this.loadData());
    }

    async loadData() {
        this.state.loading = true;
        try {
            const res = await rpc("/mkt_hub/command_center", {
                attribution_model: this.state.attributionModel,
            });
            this.state.data = res;
        } finally {
            this.state.loading = false;
        }
    }

    async changeAttribution(modelKey) {
        this.state.attributionModel = modelKey;
        await this.loadData();
    }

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

    getChannelBarWidth(ch) {
        if (!ch) return 0;
        return Math.min(100, Math.max(ch.rate || 0, (ch.volume || 0) > 0 ? 8 : 0));
    }

    getStateBadge(st) {
        const m = {
            running: "mkt-badge mkt-badge-ok",
            approved: "mkt-badge mkt-badge-info",
            pending_approval: "mkt-badge mkt-badge-warn",
            paused: "mkt-badge mkt-badge-muted",
            done: "mkt-badge mkt-badge-muted",
            cancelled: "mkt-badge mkt-badge-danger",
        };
        return m[st] || "mkt-badge mkt-badge-muted";
    }

    getStateLabel(st) {
        const m = {
            draft: "Bản nháp",
            pending_approval: "Chờ duyệt NS",
            approved: "Đã duyệt",
            running: "Đang chạy",
            paused: "Tạm dừng",
            done: "Hoàn thành",
            cancelled: "Đã hủy",
        };
        return m[st] || st;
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
