/** @odoo-module **/

import { Component, proxy, useProps, onMounted, onWillUnmount } from "@odoo/owl";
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
            actionCfg: {
                score_delta: 15,
                interest_level: "high",
                task_name: "",
                deadline_days: 3,
                priority: "2",
                care_note: "",
                webhook_url: "",
            },
            zoom: 1,
            dryRunSteps: [],
            dryRunOk: true,
            notice: "",
            noticeType: "info",
        });
        this.dragging = null;
        this._boundWindowUp = () => this.onStageUp();
        onMounted(() => {
            window.addEventListener("mouseup", this._boundWindowUp);
            this.loadFlows();
        });
        onWillUnmount(() => {
            window.removeEventListener("mouseup", this._boundWindowUp);
        });
    }

    setNotice(msg, type = "info") {
        this.state.notice = msg;
        this.state.noticeType = type;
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
                    if (cur) this.state.currentVersions = cur.versions || [];
                }
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Không thể tải danh sách kịch bản tự động.", "error");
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
        let parsed = {};
        try {
            parsed = JSON.parse(node.action_config_json || "{}");
        } catch (_e) {
            parsed = {};
        }
        this.state.actionCfg = {
            score_delta: parsed.score_delta !== undefined ? parsed.score_delta : (parsed.delta !== undefined ? parsed.delta : 15),
            interest_level: parsed.interest_level || "high",
            task_name: parsed.task_title || parsed.task_name || "",
            deadline_days: parsed.deadline_days !== undefined ? parsed.deadline_days : 3,
            priority: String(parsed.priority || "2"),
            care_note: parsed.note || "",
            webhook_url: parsed.url || "",
        };
    }

    buildActionConfigJson() {
        const at = this.state.editingNode ? this.state.editingNode.action_type : "";
        const c = this.state.actionCfg;
        if (at === "update_lead_score") {
            return JSON.stringify({ score_delta: Number(c.score_delta || 0), interest_level: c.interest_level || "high" });
        }
        if (at === "create_task") {
            return JSON.stringify({
                task_title: c.task_name || "",
                deadline_days: Number(c.deadline_days || 3),
                priority: String(c.priority || "2"),
            });
        }
        if (at === "create_care_activity") {
            return JSON.stringify({ note: c.care_note || "" });
        }
        if (at === "webhook") {
            return JSON.stringify({ url: (c.webhook_url || "").trim() });
        }
        return "{}";
    }

    zoomIn() {
        this.state.zoom = Math.min(1.4, Number((this.state.zoom + 0.1).toFixed(2)));
    }

    zoomOut() {
        this.state.zoom = Math.max(0.6, Number((this.state.zoom - 0.1).toFixed(2)));
    }

    zoomReset() {
        this.state.zoom = 1;
    }

    getZoomPct() {
        return Math.round((this.state.zoom || 1) * 100);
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
        const scale = this.state.zoom || 1;
        const dx = (ev.clientX - this.dragging.startX) / scale;
        const dy = (ev.clientY - this.dragging.startY) / scale;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
            this.dragging.moved = true;
            const nx = Math.max(20, Math.round(this.dragging.origX + dx));
            const ny = Math.max(20, Math.round(this.dragging.origY + dy));
            this.dragging.node.pos_x = nx;
            this.dragging.node.pos_y = ny;
            // Đồng bộ ngay vào editingNode tránh bị giật về tọa độ cũ khi bấm Lưu
            if (this.state.editingNode && this.state.editingNode.id === this.dragging.node.id) {
                this.state.editingNode.pos_x = nx;
                this.state.editingNode.pos_y = ny;
            }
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
            const x1 = p.pos_x + 252;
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
                action_type: "send_telegram",
                pos_x: 70 + (count % 3) * 330,
                pos_y: 70 + Math.floor(count / 3) * 195,
            },
        });
        if (res && res.ok) {
            this.state.selectedNodeId = res.node_id;
            this.setNotice("Đã thêm bước mới vào phiên bản bản nháp.", "success");
            await this.loadDetail();
        } else {
            this.setNotice((res && res.error) || "Không thể thêm bước mới.", "error");
        }
    }

    async saveSelectedNode() {
        if (!this.state.editingNode || !this.state.detail) return;
        const payload = {
            ...this.state.editingNode,
            action_config_json: this.buildActionConfigJson(),
        };
        const res = await rpc("/mkt_hub/workflow/save_node", {
            version_id: this.state.detail.version.id,
            node_data: payload,
        });
        if (res && res.ok) {
            this.setNotice("Đã lưu cấu hình bước thành công.", "success");
            await this.loadDetail();
        } else {
            this.setNotice((res && res.error) || "Không thể lưu bước này.", "error");
        }
    }

    async deleteSelectedNode() {
        if (!this.state.selectedNodeId) return;
        const res = await rpc("/mkt_hub/workflow/delete_node", { node_id: this.state.selectedNodeId });
        if (res && res.ok) {
            this.state.selectedNodeId = null;
            this.setNotice("Đã xóa bước khỏi bản nháp.", "info");
            await this.loadDetail();
        } else {
            this.setNotice((res && res.error) || "Không thể xóa bước này.", "error");
        }
    }

    async createNewVersion() {
        if (!this.state.selectedFlowId) return;
        const res = await rpc("/mkt_hub/workflow/new_version", { flow_id: this.state.selectedFlowId });
        if (res && res.ok) {
            this.setNotice(`Đã tạo phiên bản bản nháp v${res.version_number} — bạn có thể chỉnh sửa tự do mà không ảnh hưởng khách đang chạy.`, "success");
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
        if (res && res.ok) {
            this.setNotice(
                action === "activate"
                    ? "Đã kích hoạt kịch bản — phiên bản cũ sẽ tự động hoàn tất cho các khách đang đi giữa chừng."
                    : "Đã tạm dừng kịch bản tự động.",
                "success"
            );
        } else {
            this.setNotice((res && res.error) || "Thao tác không thành công.", "error");
        }
        await this.loadFlows();
        await this.loadDetail();
    }

    async runDryRun() {
        const res = await rpc("/mkt_hub/workflow/dry_run", {
            flow_id: this.state.selectedFlowId,
            version_id: this.state.selectedVersionId,
        });
        this.state.dryRunSteps = (res && res.steps) || [];
        this.state.dryRunOk = Boolean(res && res.ok);
        if (this.state.dryRunOk) {
            this.setNotice(`Kiểm tra kịch bản đạt yêu cầu qua ${this.state.dryRunSteps.length} bước.`, "success");
        } else {
            this.setNotice("Phát hiện lỗi cấu hình trong kịch bản — xem chi tiết màu đỏ ở bên dưới.", "error");
        }
    }

    getFlowStateLabel(st) {
        const m = { draft: "Bản nháp", running: "Đang chạy", paused: "Tạm dừng", archived: "Lưu trữ" };
        return m[st] || st;
    }

    getVersionStateLabel(st) {
        const m = { draft: "Bản nháp", active: "Đang chạy", draining: "Đang hoàn tất", retired: "Đã đóng" };
        return m[st] || st;
    }

    formatDelay(val, unit) {
        if (!val) return "Ngay lập tức";
        const u = { minutes: "phút", hours: "giờ", days: "ngày" };
        return `${val} ${u[unit] || unit}`;
    }

    getTriggerLabel(t) {
        const m = {
            begin: "Khởi đầu",
            opened: "Khi mở Email",
            clicked: "Khi nhấn liên kết",
            not_opened: "Không mở sau chờ",
            replied: "Khi phản hồi",
            shared_card: "Khi chia sẻ thẻ",
            converted: "Khi đã mua hàng",
            timeout: "Sau thời gian chờ",
        };
        return m[t] || t;
    }

    getActionLabel(a) {
        const m = {
            send_email: "Gửi Email",
            send_sms: "Gửi SMS / ZNS",
            send_telegram: "Gửi Telegram",
            send_in_app: "Thông báo In-App",
            send_web_push: "Web Push",
            send_card: "Gửi Thẻ VIP",
            social_post: "Đăng bài Social",
            update_lead_score: "Cộng điểm CRM",
            create_task: "Tạo công việc KPI",
            create_care_activity: "Ghi lịch chăm sóc",
            convert_lead: "Chuyển thành KH",
            webhook: "Gọi Webhook",
        };
        return m[a] || a;
    }

    getActionBadge(a) {
        if (["send_email", "send_card", "send_telegram", "send_web_push"].includes(a)) return "mkt-badge mkt-badge-info";
        if (["send_sms", "send_in_app", "create_task"].includes(a)) return "mkt-badge mkt-badge-ok";
        if (["update_lead_score", "convert_lead"].includes(a)) return "mkt-badge mkt-badge-warn";
        return "mkt-badge mkt-badge-muted";
    }
}

registry.category("actions").add("unified_marketing_hub.workflow_builder", MktWorkflowBuilder);
