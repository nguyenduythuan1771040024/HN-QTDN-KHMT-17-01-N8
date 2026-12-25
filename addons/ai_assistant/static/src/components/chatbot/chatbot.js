/** @odoo-module **/

import { Component, proxy, signal, t, useProps, onMounted, onWillUnmount, onWillUpdateProps, markup } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import { loadBundle } from "@web/core/assets";

function escapeHtml(str) {
    return (str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

function formatInline(s) {
    return s
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*\n]+?)\*/g, "<em>$1</em>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function formatMarkdown(text) {
    if (!text) return markup("");
    const lines = escapeHtml(text).split("\n");
    const out = [];
    let inTable = false;
    let inList = false;

    for (let i = 0; i < lines.length; i++) {
        const line = lines[i].trim();
        if (line.startsWith("|") && line.endsWith("|")) {
            if (inList) { out.push("</ul>"); inList = false; }
            const cells = line.slice(1, -1).split("|").map((c) => formatInline(c.trim()));
            if (cells.every((c) => /^[-:]+$/.test(c))) continue;
            if (!inTable) {
                out.push("<table><thead><tr>" + cells.map((c) => `<th>${c}</th>`).join("") + "</tr></thead><tbody>");
                inTable = true;
            } else {
                out.push("<tr>" + cells.map((c) => `<td>${c}</td>`).join("") + "</tr>");
            }
        } else {
            if (inTable) { out.push("</tbody></table>"); inTable = false; }
            if (/^#{1,3}\s+/.test(line)) {
                if (inList) { out.push("</ul>"); inList = false; }
                out.push(`<h4>${formatInline(line.replace(/^#{1,3}\s+/, ""))}</h4>`);
            } else if (/^[-*]\s+/.test(line)) {
                if (!inList) { out.push("<ul>"); inList = true; }
                out.push(`<li>${formatInline(line.replace(/^[-*]\s+/, ""))}</li>`);
            } else if (line === "") {
                if (inList) { out.push("</ul>"); inList = false; }
                out.push('<div style="height:6px"></div>');
            } else {
                if (inList) { out.push("</ul>"); inList = false; }
                out.push(`<div>${formatInline(line)}</div>`);
            }
        }
    }
    if (inTable) out.push("</tbody></table>");
    if (inList) out.push("</ul>");
    return markup(out.join(""));
}

export class ChartCanvas extends Component {
    static template = "ai_assistant.ChartCanvas";
    props = useProps({ chart: t.object() });

    setup() {
        this.canvasRef = signal(null);
        this.chartInstance = null;

        onMounted(async () => {
            await loadBundle("web.chartjs_lib");
            this.renderChart();
        });
        onWillUnmount(() => {
            if (this.chartInstance) {
                this.chartInstance.destroy();
            }
        });
    }

    renderChart() {
        const canvas = this.canvasRef();
        if (!canvas || !window.Chart) return;
        const { type, title, labels, values } = this.props.chart;
        const colors = [
            "#3b6790", "#2e7d63", "#c98a2e", "#5b6ba3", "#2e7d8b",
            "#7a6aa6", "#b85c5c", "#4b8378", "#8d7b68", "#5f85a8",
            "#4e9a81", "#d4a24c", "#7482b5", "#5199a6", "#9a82b8",
        ];
        this.chartInstance = new window.Chart(canvas.getContext("2d"), {
            type: type === "pie" ? "doughnut" : "bar",
            data: {
                labels,
                datasets: [{
                    label: title || "Số lượng",
                    data: values,
                    backgroundColor: labels.map((_, i) => colors[i % colors.length]),
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: type === "pie", position: "right" },
                    title: { display: !!title, text: title },
                },
            },
        });
    }
}

export class OcrPreviewCard extends Component {
    static template = "ai_assistant.OcrPreviewCard";
    props = useProps({ record: t.object() });

    setup() {
        this.state = proxy({
            data: { ...(this.props.record.data || {}) },
            creating: false,
            created: false,
            statusMsg: "",
        });
    }

    async createRecord() {
        this.state.creating = true;
        this.state.statusMsg = "";
        try {
            const res = await rpc("/ai_assistant/create_record", {
                record_type: this.props.record.record_type,
                data: this.state.data,
            });
            if (res.ok) {
                this.state.created = true;
                this.state.statusMsg = res.message;
            } else {
                this.state.statusMsg = res.message || "Lỗi tạo bản ghi.";
            }
        } catch (e) {
            this.state.statusMsg = String(e);
        } finally {
            this.state.creating = false;
        }
    }
}

export class AdminActionCard extends Component {
    static template = "ai_assistant.AdminActionCard";
    props = useProps({ action: t.object() });

    setup() {
        this.state = proxy({
            password: "",
            running: false,
            done: false,
            error: "",
            resultMsg: "",
        });
    }

    async confirmExecute() {
        if (!this.state.password.trim()) {
            this.state.error = "Vui lòng nhập mật khẩu Quản trị viên để xác nhận & tạo bản sao lưu.";
            return;
        }
        this.state.running = true;
        this.state.error = "";
        try {
            const act = this.props.action;
            const res = await rpc("/ai_assistant/admin_execute", {
                operation: act.operation || "write",
                model_name: act.model_name,
                record_ids: act.record_ids || [],
                vals: act.vals || {},
                password: this.state.password,
                reason: act.reason || "Admin xác nhận thao tác qua AI",
            });
            if (res && res.ok) {
                this.state.done = true;
                this.state.password = "";
                this.state.resultMsg = `${res.message} (Đã lưu Backup #${res.backup_id} trong Kiểm soát AI).`;
            } else {
                this.state.error = (res && res.message) || "Không thể thực thi thao tác.";
            }
        } catch (err) {
            this.state.error = (err && err.message) || "Xác thực hoặc thực thi thất bại.";
        } finally {
            this.state.running = false;
        }
    }
}

export class ChatbotCore extends Component {
    static template = "ai_assistant.ChatbotCore";
    static components = { ChartCanvas, OcrPreviewCard, AdminActionCard };
    props = useProps({
        sessionId: t.any().optional(),
        messages: t.array(),
        title: t.string().optional(),
        screenContext: t.string().optional(),
        onSessionUpdated: t.function().optional(),
        onClose: t.function().optional(),
    });

    setup() {
        this.messagesRef = signal(null);
        this.fileInputRef = signal(null);
        this.state = proxy({
            messages: [...(this.props.messages || [])],
            inputText: "",
            loading: false,
            pendingImageB64: null,
            pendingImageUrl: null,
            pendingFilename: "",
        });

        onWillUpdateProps((nextProps) => {
            if (nextProps.messages !== this.props.messages) {
                this.state.messages = [...(nextProps.messages || [])];
                this.scrollToBottom();
            }
        });
        onMounted(() => this.scrollToBottom());
    }

    get quickPrompts() {
        const ctx = this.props.screenContext || "";
        if (ctx.includes("nhan_vien")) {
            return [
                "Thống kê nhân viên theo quê quán",
                "Thống kê nhân viên theo nhóm tuổi",
                "Xếp hạng top nhân viên doanh số cao nhất",
            ];
        }
        if (ctx.includes("van_ban")) {
            return [
                "Thống kê văn bản đến và đi",
                "Tìm văn bản đến gần đây",
            ];
        }
        if (ctx.includes("mkt.")) {
            return [
                "Tổng quan hiệu quả chiến dịch Marketing & ROI",
                "Chiến dịch nào có doanh thu quy kết cao nhất?",
            ];
        }
        if (ctx.includes("khach_hang")) {
            return [
                "Tổng quan đơn hàng & doanh thu",
                "Khách hàng nào có nguy cơ rời bỏ cao?",
                "Sản phẩm nào tồn kho thấp cần nhập?",
            ];
        }
        return [
            "Xếp hạng top nhân viên doanh số cao nhất",
            "Tổng quan đơn hàng & doanh thu",
            "Thống kê chiến dịch Marketing & ROI",
            "Thống kê nhân viên theo quê quán",
        ];
    }

    pickDisambiguation(opt) {
        const val = (opt && (opt.prompt || opt.query_value || opt.label)) || "";
        if (!val) return;
        this.state.inputText = val;
        this.send();
    }

    formatMarkdown(text) {
        return formatMarkdown(text);
    }

    scrollToBottom() {
        setTimeout(() => {
            const el = this.messagesRef(); if (el) el.scrollTop = el.scrollHeight;
        }, 50);
    }

    triggerFile() {
        this.fileInputRef()?.click();
    }

    onFileSelected(ev) {
        const file = ev.target.files?.[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {
            const dataUrl = reader.result;
            this.state.pendingImageUrl = dataUrl;
            this.state.pendingImageB64 = dataUrl.split(",")[1];
            this.state.pendingFilename = file.name;
        };
        reader.readAsDataURL(file);
        ev.target.value = "";
    }

    clearAttachment() {
        this.state.pendingImageB64 = null;
        this.state.pendingImageUrl = null;
        this.state.pendingFilename = "";
    }

    useQuickPrompt(text) {
        this.state.inputText = text;
        this.send();
    }

    onKeyDown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.send();
        }
    }

    async send() {
        const text = (this.state.inputText || "").trim();
        const imgB64 = this.state.pendingImageB64;
        if ((!text && !imgB64) || this.state.loading) return;

        const tempUser = {
            id: "tmp_" + Date.now(),
            role: "user",
            content: text || `[Ảnh OCR: ${this.state.pendingFilename}]`,
            image_url: this.state.pendingImageUrl,
            payload: {},
        };
        this.state.messages.push(tempUser);
        const filename = this.state.pendingFilename;
        this.state.inputText = "";
        this.clearAttachment();
        this.state.loading = true;
        this.scrollToBottom();

        try {
            const res = await rpc("/ai_assistant/send", {
                session_id: this.props.sessionId,
                prompt: text,
                image_b64: imgB64,
                image_filename: filename,
                screen_context: this.props.screenContext || "",
            });
            this.state.messages.pop();
            this.state.messages.push(res.user_message, res.assistant_message);
            if (this.props.onSessionUpdated) {
                this.props.onSessionUpdated(res.session_id, res.session_name, this.state.messages);
            }
        } catch (e) {
            this.state.messages.push({
                id: "err_" + Date.now(),
                role: "assistant",
                content: `Lỗi kết nối: ${e.message || e}`,
                payload: {},
            });
        } finally {
            this.state.loading = false;
            this.scrollToBottom();
        }
    }
}

export class ChatbotPage extends Component {
    static template = "ai_assistant.ChatbotPage";
    static components = { ChatbotCore };
    props = useProps();

    setup() {
        this.state = proxy({
            sessions: [],
            activeSessionId: false,
            messages: [],
        });
        onMounted(() => this.loadSessions());
    }

    async loadSessions(sessionId = null) {
        const res = await rpc("/ai_assistant/sessions", { session_id: sessionId });
        this.state.sessions = res.sessions;
        this.state.activeSessionId = res.active_session_id;
        this.state.messages = res.messages;
    }

    async selectSession(id) {
        await this.loadSessions(id);
    }

    async newSession() {
        const s = await rpc("/ai_assistant/session/create", {});
        await this.loadSessions(s.id);
    }

    async deleteSession(id) {
        await rpc("/ai_assistant/session/delete", { session_id: id });
        await this.loadSessions();
    }

    onSessionUpdated(sessionId, sessionName, messages) {
        this.state.messages = messages;
        const found = this.state.sessions.find((s) => s.id === sessionId);
        if (found) found.name = sessionName;
    }
}

export class FloatingChatbot extends Component {
    static template = "ai_assistant.FloatingChatbot";
    static components = { ChatbotCore };
    props = useProps();

    setup() {
        this.actionService = useService("action");
        this.state = proxy({
            open: false,
            sessionId: false,
            messages: [],
        });
    }

    get isOnChatbotPage() {
        try {
            return this.actionService.currentController?.action?.tag === "ai_assistant.chatbot_page";
        } catch {
            return false;
        }
    }

    get currentScreenContext() {
        try {
            const ctrl = this.actionService.currentController;
            const model = ctrl?.props?.resModel || "";
            const name = ctrl?.action?.name || "";
            return model ? `Model: ${model} (${name})` : "";
        } catch {
            return "";
        }
    }

    async toggleOpen() {
        this.state.open = !this.state.open;
        if (this.state.open && !this.state.sessionId) {
            const res = await rpc("/ai_assistant/sessions", {});
            this.state.sessionId = res.active_session_id;
            this.state.messages = res.messages;
        }
    }

    onSessionUpdated(sessionId, sessionName, messages) {
        this.state.sessionId = sessionId;
        this.state.messages = messages;
    }
}

registry.category("actions").add("ai_assistant.chatbot_page", ChatbotPage);
registry.category("main_components").add("AiFloatingChatbot", { Component: FloatingChatbot });
