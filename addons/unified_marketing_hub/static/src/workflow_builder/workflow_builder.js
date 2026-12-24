/** @odoo-module **/

import { Component, proxy, useProps, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class MktWorkflowBuilder extends Component {
    static template = "unified_marketing_hub.WorkflowBuilder";
    props = useProps();

    setup() {
        this.state = proxy({
            flows: [],
            loading: false,
            selectedFlowId: null,
            selectedVersionId: null,
            currentVersions: [],
            detail: null,
            selectedNodeId: null,
            editingNode: null,
            dryRunSteps: [],
            notice: "",
        });
        this.dragging = null;
        onMounted(() => this.loadFlows());
    }

    async loadFlows() {
        this.state.loading = true;
        try {
            const flows = await rpc("/mkt_hub/workflow/list", {});
            this.state.flows = flows || [];
            if (this.state.flows.length) {
                if (!this.state.selectedFlowId) {
                    await this.selectFlow(this.state.flows[0].id);
                } else {
                    const cur = this.state.flows.find((x) => x.id === this.state.selectedFlowId);
                    if (cur) {
                        this.state.currentVersions = cur.versions || [];
                    }
                }
            }
        } finally {
            this.state.loading = false;
        }
    }

    async selectFlow(flowId) {
        this.state.selectedFlowId = Number(flowId);
        const f = this.state.flows.find((x) => x.id === this.state.selectedFlowId);
        this.state.currentVersions = f ? f.versions : [];
        const verId = f && f.active_version_id ? f.active_version_id : (this.state.currentVersions[0]?.id || null);
        this.state.selectedVersionId = verId;
        this.state.dryRunSteps = [];
        await this.loadDetail();
    }

    async selectVersion(versionId) {
        this.state.selectedVersionId = Number(versionId);
        this.state.dryRunSteps = [];
        await this.loadDetail();
    }

    async loadDetail() {
        if (!this.state.selectedFlowId) return;
        const res = await rpc("/mkt_hub/workflow/get", {
            flow_id: this.state.selectedFlowId,
            version_id: this.state.selectedVersionId,
        });
        if (res && !res.error) {
            this.state.detail = res;
            if (res.nodes && res.nodes.length) {
                const chosen = res.nodes.find((n) => n.id === this.state.selectedNodeId) || res.nodes[0];
                this.pickNode(chosen);
            } else {
                this.state.selectedNodeId = null;
                this.state.editingNode = null;
            }
        }
    }

    isSameId(a, b) {
        if (a === false || a === null || a === undefined || a === "") return false;
        if (b === false || b === null || b === undefined || b === "") return false;
        return String(a) === String(b);
    }

    pickNode(node) {
        this.state.selectedNodeId = node.id;
        this.state.editingNode = {
            ...node,
            parent_node_id: node.parent_node_id || "",
            content_id: node.content_id || "",
        };
    }

    onNodeDown(ev, node) {
        this.pickNode(node);
        this.dragging = {
            node,
            startX: ev.clientX,
            startY: ev.clientY,
            origX: node.pos_x,
            origY: node.pos_y,
            moved: false,
        };
    }

    onStageMove(ev) {
        if (!this.dragging) return;
        const dx = ev.clientX - this.dragging.startX;
        const dy = ev.clientY - this.dragging.startY;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
            this.dragging.moved = true;
            this.dragging.node.pos_x = Math.max(20, this.dragging.origX + dx);
            this.dragging.node.pos_y = Math.max(20, this.dragging.origY + dy);
        }
    }

    async onStageUp() {
        if (!this.dragging) return;
        const d = this.dragging;
        this.dragging = null;
        if (d.moved && this.state.detail) {
            await rpc("/mkt_hub/workflow/save_node", {
                version_id: this.state.detail.version.id,
                node_data: {
                    id: d.node.id,
                    pos_x: d.node.pos_x,
                    pos_y: d.node.pos_y,
                    position_only: true,
                },
            });
        }
    }

    getEdges() {
        if (!this.state.detail || !this.state.detail.nodes) return [];
        const byId = {};
        for (const n of this.state.detail.nodes) byId[n.id] = n;
        const edges = [];
        for (const n of this.state.detail.nodes) {
            if (!n.parent_node_id || !byId[n.parent_node_id]) continue;
            const p = byId[n.parent_node_id];
            const x1 = p.pos_x + 245;
            const y1 = p.pos_y + 52;
            const x2 = n.pos_x;
            const y2 = n.pos_y + 52;
            const cx = (x1 + x2) / 2;
            edges.push({
                key: `${p.id}-${n.id}`,
                path: `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`,
                lx: cx,
                ly: (y1 + y2) / 2,
                label: this.getTriggerLabel(n.trigger_type),
            });
        }
        return edges;
    }

    async addNewNode() {
        if (!this.state.detail) return;
        const count = this.state.detail.nodes.length;
        const res = await rpc("/mkt_hub/workflow/save_node", {
            version_id: this.state.detail.version.id,
            node_data: {
                name: `Bước mới #${count + 1}`,
                parent_node_id: this.state.selectedNodeId || false,
                trigger_type: count === 0 ? "begin" : "opened",
                delay_value: count === 0 ? 0 : 24,
                delay_unit: "hours",
                action_type: "send_sms",
                pos_x: 80 + (count % 3) * 320,
                pos_y: 80 + Math.floor(count / 3) * 190,
            },
        });
        if (res.ok) {
            this.state.selectedNodeId = res.node_id;
            this.state.notice = "✅ Đã thêm Node mới vào phiên bản Draft.";
            await this.loadDetail();
        } else {
            this.state.notice = "⚠️ " + res.error;
        }
    }

    async saveSelectedNode() {
        if (!this.state.editingNode || !this.state.detail) return;
        const res = await rpc("/mkt_hub/workflow/save_node", {
            version_id: this.state.detail.version.id,
            node_data: this.state.editingNode,
        });
        this.state.notice = res.ok ? "✅ Đã lưu cấu hình Node." : "⚠️ " + res.error;
        if (res.ok) await this.loadDetail();
    }

    async deleteSelectedNode() {
        if (!this.state.selectedNodeId) return;
        const res = await rpc("/mkt_hub/workflow/delete_node", { node_id: this.state.selectedNodeId });
        this.state.notice = res.ok ? "🗑️ Đã xóa Node khỏi phiên bản Draft." : "⚠️ " + res.error;
        if (res.ok) {
            this.state.selectedNodeId = null;
            await this.loadDetail();
        }
    }

    async createNewVersion() {
        if (!this.state.selectedFlowId) return;
        const res = await rpc("/mkt_hub/workflow/new_version", { flow_id: this.state.selectedFlowId });
        if (res.ok) {
            this.state.notice = `✅ Đã nhân bản đồ thị sang Version v${res.version_number} (Draft) để chỉnh sửa an toàn mà không ảnh hưởng khách đang chạy!`;
            await this.loadFlows();
            this.state.selectedVersionId = res.version_id;
            await this.loadDetail();
        }
    }

    async toggleFlow(action) {
        const res = await rpc("/mkt_hub/workflow/toggle", {
            flow_id: this.state.selectedFlowId,
            version_id: this.state.selectedVersionId,
            action,
        });
        this.state.notice = res.ok
            ? (action === "activate" ? "🚀 Luồng đã được kích hoạt (phiên bản cũ chuyển sang Draining)." : "⏸ Đã tạm dừng luồng.")
            : "⚠️ " + res.error;
        await this.loadFlows();
        await this.loadDetail();
    }

    async runDryRun() {
        const res = await rpc("/mkt_hub/workflow/dry_run", {
            flow_id: this.state.selectedFlowId,
            version_id: this.state.selectedVersionId,
        });
        if (res.ok) {
            this.state.dryRunSteps = res.steps || [];
            this.state.notice = `✅ Dry-Run thành công qua ${this.state.dryRunSteps.length} Node — Idempotency & Exit Criteria đều hợp lệ.`;
        }
    }

    getTriggerLabel(t) {
        const m = {
            begin: "Khởi đầu",
            opened: "Khi mở Email",
            clicked: "Khi Click (Lọc Bot)",
            not_opened: "Không mở (Timeout)",
            replied: "Khi phản hồi",
            shared_card: "Chia sẻ Card",
            converted: "Đã mua hàng",
            timeout: "Sau Delay",
        };
        return m[t] || t;
    }

    getActionLabel(a) {
        const m = {
            send_email: "📧 Email",
            send_sms: "💬 SMS/ZNS",
            send_card: "🎴 Card",
            social_post: "📣 Social",
            update_lead_score: "⭐ Lead Score",
            create_task: "✅ Task KPI",
            create_care_activity: "🤝 Chăm sóc",
            convert_lead: "🔄 Convert KH",
            webhook: "🔗 Webhook",
        };
        return m[a] || a;
    }

    getActionBadge(a) {
        if (a === "send_email" || a === "send_card") return "mkt-badge mkt-badge-info";
        if (a === "send_sms" || a === "create_task") return "mkt-badge mkt-badge-ok";
        if (a === "update_lead_score" || a === "convert_lead") return "mkt-badge mkt-badge-warn";
        return "mkt-badge mkt-badge-muted";
    }
}

registry.category("actions").add("unified_marketing_hub.workflow_builder", MktWorkflowBuilder);
