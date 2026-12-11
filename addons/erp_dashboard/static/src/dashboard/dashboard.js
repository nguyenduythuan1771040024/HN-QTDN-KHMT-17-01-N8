/** @odoo-module **/

import { Component, proxy, useProps, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class ExecutiveDashboard extends Component {
    static template = "erp_dashboard.ExecutiveDashboard";
    props = useProps();

    setup() {
        this.state = proxy({
            data: null,
            loading: false,
        });
        onMounted(() => this.loadData());
    }

    async loadData() {
        this.state.loading = true;
        try {
            this.state.data = await rpc("/erp_dashboard/kpis", {});
        } finally {
            this.state.loading = false;
        }
    }

    formatMoney(val) {
        return new Intl.NumberFormat("vi-VN").format(Math.round(val || 0)) + " ₫";
    }
}

registry.category("actions").add("erp_dashboard.executive", ExecutiveDashboard);
