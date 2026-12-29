/** @odoo-module **/

import { Component, proxy, useProps, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class MktStudio extends Component {
    static template = "unified_marketing_hub.Studio";
    props = useProps();

    setup() {
        this.state = proxy({
            activeTab: "email",
            loading: false,
            aiMenuOpen: false,
            showTestBar: false,
            campaigns: [],
            customers: [],
            contents: [],
            cards: [],
            publications: [],
            inbox: [],
            links: [],
            selectedContent: null,
            previewMode: "desktop",
            showCreateContent: false,
            newContent: { name: "", campaign_id: "", channel_type: "email" },
            // Test-send ("Gửi thử cho tôi") — thông minh theo từng kênh
            testAddress: "",
            testCustomerId: "",
            defaultTelegramChatId: "",
            hasWebhookConfigured: false,
            sendingTest: false,
            // UTM Link & QR Code Studio
            qrForm: {
                campaign_id: "",
                target_url: "http://localhost:3000/products.html",
                name: "",
                utm_source: "offline_booth",
                utm_medium: "qr",
            },
            createdQrLink: null,
            creatingQr: false,
            // SMS / Zalo ZNS
            selectedSmsId: null,
            smsText: "DaiNam Tech kinh chao {{ name | default:'Anh/Chi' }}. Uu dai goi ERP 2026 giam 20% thang nay! Chi tiet: https://dainamtech.vn/erp. Soan TC gui 19001234 de tu choi.",
            smsAudience: 500,
            smsUnitCost: 550,
            smsResult: null,
            // Card Studio
            selectedCardId: null,
            cardForm: {
                name: "",
                campaign_id: "",
                theme_key: "nordic_slate",
                recipient_name: "Nguyễn Hoàng Phương Quỳnh Anh — Công ty Đắk Lắk",
                header: "Thư Mời Hội Nghị DaiNam Tech ERP 2026",
                subheader: "Khám phá hệ sinh thái ERP 11 phân hệ & Marketing Hub đa kênh tích hợp AI bảo mật.",
                badge_text: "DAINAM TECH ERP • THẺ MỜI VIP",
                cta_label: "Xác nhận tham dự ngay",
                campaign_code: "MKT-SUMMIT-26",
                post_suggestion: "",
            },
            cardPreviewUri: "",
            // Social Inbox (phân chia theo từng bài đăng)
            inboxFilter: "all",
            selectedPubKey: null, // "pub_<id>" | "unassigned" | "grouped"
            replyDrafts: {},
            notice: "",
            noticeType: "info",
        });
        this._smsDebounce = null;
        onMounted(async () => {
            await this.loadAll();
            await this.analyzeSms(false);
            await this.renderCardPreview();
        });
    }

    setNotice(msg, type = "info") {
        this.state.notice = msg;
        this.state.noticeType = type;
    }

    runAiMenu(fn) {
        this.state.aiMenuOpen = false;
        if (typeof fn === "function") fn();
    }

    async loadAll() {
        this.state.loading = true;
        try {
            const res = await rpc("/mkt_hub/studio/overview", {});
            this.state.campaigns = res.campaigns || [];
            this.state.customers = res.customers || [];
            this.state.defaultTelegramChatId = res.default_telegram_chat_id || "";
            this.state.hasWebhookConfigured = !!res.has_webhook_configured;
            this.state.contents = res.contents || [];
            this.state.cards = res.cards || [];
            this.state.publications = res.publications || [];
            this.state.inbox = res.inbox || [];
            this.state.links = res.links || [];
            if (this.state.customers.length && !this.state.testCustomerId) {
                this.state.testCustomerId = String(this.state.customers[0].id);
            }
            if (this.state.campaigns.length) {
                if (!this.state.newContent.campaign_id) {
                    this.state.newContent.campaign_id = String(this.state.campaigns[0].id);
                }
                if (!this.state.cardForm.campaign_id) {
                    this.state.cardForm.campaign_id = String(this.state.campaigns[0].id);
                }
                if (!this.state.qrForm.campaign_id) {
                    this.state.qrForm.campaign_id = String(this.state.campaigns[0].id);
                }
            }
            const tab1 = this.getContentsByChannel(["email", "telegram", "in_app", "web_push", "webhook"]);
            if (tab1.length) {
                if (!this.state.selectedContent) {
                    this.pickContent(tab1[0]);
                } else {
                    const refreshed = this.state.contents.find((x) => x.id === this.state.selectedContent.id);
                    if (refreshed) this.state.selectedContent = { ...refreshed };
                }
            }
            const smsList = this.getContentsByChannel(["sms", "zalo_zns"]);
            if (smsList.length && !this.state.selectedSmsId) {
                this.loadSmsFromContent(smsList[0]);
            }
            if (this.state.cards.length && !this.state.selectedCardId) {
                this.pickCard(this.state.cards[0], false);
            }
            const pubGroups = this.getSocialPostList();
            if (!this.state.selectedPubKey) {
                const firstActive = pubGroups.find((p) => p.inboxTotal > 0);
                this.state.selectedPubKey = firstActive ? firstActive.key : (pubGroups[0] ? pubGroups[0].key : "grouped");
            } else if (
                this.state.selectedPubKey !== "grouped" &&
                !pubGroups.some((p) => p.key === this.state.selectedPubKey)
            ) {
                const firstActive = pubGroups.find((p) => p.inboxTotal > 0);
                this.state.selectedPubKey = firstActive ? firstActive.key : "grouped";
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Không thể đồng bộ dữ liệu Studio.", "error");
        } finally {
            this.state.loading = false;
        }
    }

    setTab(tab) {
        this.state.activeTab = tab;
        this.state.notice = "";
    }

    isSameId(a, b) {
        if (a === false || a === null || a === undefined || a === "") return false;
        if (b === false || b === null || b === undefined || b === "") return false;
        return String(a) === String(b);
    }

    getContentsByChannel(types) {
        return (this.state.contents || []).filter((c) => types.includes(c.channel_type));
    }

    pickContent(c) {
        this.state.selectedContent = { ...c };
        this.state.notice = "";
    }

    escapeHtml(str) {
        return String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    normalizeEncodedTokens(str) {
        return String(str || "").replace(
            /(?:\{\{|%7B%7B)(?:%20|\s)*([a-zA-Z0-9_]+)(?:(?:%20|\s)*(?:\||%7C)(?:%20|\s)*default(?:%20|\s)*:(?:%20|\s)*(?:"|%22|'|%27)([^"'%]*)(?:"|%22|'|%27))?(?:%20|\s)*(?:\}\}|%7D%7D)/gi,
            (_m, key, defVal) => (defVal !== undefined ? `{{ ${key} | default:"${defVal}" }}` : `{{ ${key} }}`)
        );
    }

    renderPreviewVariables(rawStr) {
        const c = this.state.selectedContent || {};
        const sampleMap = {
            name: "Nguyễn Minh Quang",
            first_name: "Quang",
            customer_name: "Nguyễn Minh Quang",
            company_name: "Công ty CP Công nghệ Khởi Nghiệp Việt",
            product_name: "Gói Quản trị Doanh nghiệp Toàn diện ERP Suite",
            campaign_name: c.campaign_name || "Ra mắt DaiNam ERP 20 & Trợ lý AI Doanh nghiệp",
            utm_campaign: "launch_erp_2026",
            card_url: "http://localhost:3000/products.html",
            unsubscribe_url: "http://localhost:3000/account.html",
        };
        const normalized = this.normalizeEncodedTokens(rawStr);
        return normalized.replace(
            /\{\{\s*([a-zA-Z0-9_]+)(?:\s*\|\s*default\s*:\s*["']([^"']*)["'])?\s*\}\}/g,
            (_m, key, defVal) => sampleMap[key] || defVal || ""
        );
    }

    getSelectedSmsRecord() {
        return (this.state.contents || []).find((x) => x.id === this.state.selectedSmsId) || null;
    }

    getPreviewSmsText() {
        return this.renderPreviewVariables(this.state.smsText || "");
    }

    getPreviewLines(rawStr) {
        return this.renderPreviewVariables(rawStr || "")
            .replace(/\\n/g, "\n")
            .split(/\n+/)
            .map((l) => l.trim())
            .filter(Boolean);
    }

    getSandboxedEmailDoc() {
        const c = this.state.selectedContent || {};
        const rawHtml = c.body_html || "";
        const cleaned = this.renderPreviewVariables(
            rawHtml.replace(/<script[\s\S]*?>[\s\S]*?<\/script>/gi, "")
        );
        const safeTitle = this.escapeHtml(this.renderPreviewVariables(c.subject || "Thông báo từ DaiNam Tech ERP"));
        const hasInlineCta = /data-dn-cta\s*=\s*["']1["']|<a\b[^>]*style\s*=\s*["'][^"']*background(?:-color)?\s*:/i.test(cleaned);
        const hasInlineUnsub = /unsubscribe|hủy\s+đăng\s+ký|\/mkt\/preferences\//i.test(cleaned);
        const ctaHtml = hasInlineCta
            ? ""
            : `<div style="text-align:center;margin:22px 0 6px;"><a href="http://localhost:3000/products.html" style="display:inline-block;background:linear-gradient(135deg,#1e40af 0%,#0f766e 100%);color:#ffffff;text-decoration:none;font-weight:700;font-size:13.5px;padding:12px 26px;border-radius:999px;">Khám phá giải pháp &rarr;</a></div>`;
        const complianceHtml = hasInlineUnsub
            ? `Tuân thủ Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 &amp; NĐ 91/2020/NĐ-CP`
            : `Tuân thủ Luật BVDLCN 91/2025/QH15 &bull; <a href="http://localhost:3000/account.html" style="color:#1e40af;text-decoration:underline;font-weight:600;">Tùy chỉnh kênh / Hủy đăng ký</a>`;
        const nowStr = new Date().toLocaleString("vi-VN", {
            hour: "2-digit",
            minute: "2-digit",
            day: "2-digit",
            month: "2-digit",
            year: "numeric",
        });
        return `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"/><style>body{margin:0;padding:14px;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#1e293b;line-height:1.6;}img{max-width:100%;height:auto;}table{border-collapse:separate;}</style></head><body><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:580px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #e2e8f0;box-shadow:0 10px 26px -12px rgba(15,23,42,0.16);"><tr><td style="background:linear-gradient(135deg,#0b1426 0%,#1e3a8a 58%,#0f766e 100%);padding:20px 24px 18px;"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;"><span style="font-size:10.5px;font-weight:800;letter-spacing:0.13em;color:#93c5fd;text-transform:uppercase;">DAINAM TECH ERP</span><span style="background:rgba(255,255,255,0.16);border:1px solid rgba(255,255,255,0.24);color:#f0fdfa;padding:2px 9px;border-radius:999px;font-size:9.5px;font-weight:700;letter-spacing:0.05em;">B2B INSIGHT</span></div><div style="font-size:17px;font-weight:800;color:#ffffff;line-height:1.35;">${safeTitle}</div></td></tr><tr><td style="padding:22px 24px 18px;font-size:13.5px;color:#1e293b;">${cleaned}${ctaHtml}</td></tr><tr><td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:13px 20px;text-align:center;"><div style="font-size:11px;color:#475569;padding-bottom:7px;margin-bottom:7px;border-bottom:1px solid #e2e8f0;">Dành cho: <strong style="color:#0f172a;">Nguyễn Minh Quang</strong> &bull; Mã: <span style="font-family:monospace;color:#1e40af;font-weight:700;">DN-PREVIEW</span> &bull; ${nowStr}</div><div style="font-size:10.5px;color:#64748b;margin-bottom:3px;"><strong style="color:#334155;">Công ty CP Công nghệ DaiNam Tech</strong> &bull; Hotline 1900 636 828</div><div style="font-size:10px;color:#64748b;">${complianceHtml}</div></td></tr></table></body></html>`;
    }

    insertVariable(token) {
        if (!this.state.selectedContent) return;
        if (this.state.selectedContent.channel_type === "email") {
            this.state.selectedContent.body_html = (this.state.selectedContent.body_html || "") + token;
        } else {
            this.state.selectedContent.body_text = (this.state.selectedContent.body_text || "") + token;
        }
    }

    async createNewContent() {
        if (!this.state.newContent.name.trim()) {
            this.setNotice("Vui lòng nhập tên mẫu nội dung mới.", "error");
            return;
        }
        try {
            const res = await rpc("/mkt_hub/studio/create_content", {
                name: this.state.newContent.name.trim(),
                campaign_id: Number(this.state.newContent.campaign_id) || null,
                channel_type: this.state.newContent.channel_type,
                subject: this.state.newContent.name.trim(),
                body_html: "<div style='padding:16px'><h2>Kính chào {{ name | default:'Quý khách' }},</h2><p>Nội dung thông báo từ DaiNam Tech ERP.</p></div>",
                body_text: "DaiNam Tech kinh chao {{ name | default:'Anh/Chi' }}.",
            });
            if (res && res.ok) {
                this.state.showCreateContent = false;
                this.state.newContent.name = "";
                await this.loadAll();
                const created = this.state.contents.find((x) => x.id === res.content_id);
                if (created) this.pickContent(created);
                this.setNotice("Đã tạo mẫu nội dung mới thành công.", "success");
            } else {
                this.setNotice((res && res.error) || "Không thể tạo mẫu nội dung.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi khi tạo mẫu nội dung.", "error");
        }
    }

    async saveContent() {
        const c = this.state.selectedContent;
        if (!c) return;
        try {
            const res = await rpc("/mkt_hub/studio/save_content", {
                content_id: c.id,
                subject: c.subject,
                body_html: c.body_html,
                body_text: c.body_text,
            });
            if (res && res.ok) {
                this.state.selectedContent.html_size_kb = res.html_size_kb;
                this.state.selectedContent.warnings = res.warnings || "";
                this.state.selectedContent.body_html = res.body_html;
                this.state.selectedContent.body_text = res.body_text;
                this.setNotice("Đã lưu nội dung và kiểm định an toàn HTML thành công.", "success");
                await this.loadAll();
            } else {
                this.setNotice((res && res.error) || "Không thể lưu nội dung.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi khi lưu nội dung.", "error");
        }
    }

    async runAiGenerate() {
        const c = this.state.selectedContent;
        if (!c) return;
        try {
            const res = await rpc("/mkt_hub/studio/ai_generate", { content_id: c.id });
            if (res && res.ok) {
                this.state.selectedContent.subject = res.subject;
                this.state.selectedContent.body_html = res.body_html;
                this.state.selectedContent.body_text = res.body_text;
                this.state.selectedContent.state = res.state;
                this.state.selectedContent.ai_generated = true;
                this.setNotice("Trợ lý AI đã tạo bản nháp an toàn (đã ẩn dữ liệu nhạy cảm) — vui lòng rà soát trước khi duyệt.", "info");
                await this.loadAll();
            } else {
                this.setNotice((res && res.error) || "Không thể sinh nội dung AI.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi gọi Trợ lý AI.", "error");
        }
    }

    async approveContent() {
        const c = this.state.selectedContent;
        if (!c) return;
        try {
            const res = await rpc("/mkt_hub/studio/approve_content", { content_id: c.id });
            if (res && res.ok) {
                this.state.selectedContent.state = res.state;
                this.setNotice("Đã phê duyệt nội dung sẵn sàng phát hành.", "success");
                await this.loadAll();
            } else {
                this.setNotice((res && res.error) || "Chỉ Quản lý Marketing mới được phê duyệt nội dung.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Không thể phê duyệt nội dung.", "error");
        }
    }

    async generateVariantB() {
        const c = this.state.selectedContent;
        if (!c) return;
        try {
            const res = await rpc("/mkt_hub/studio/generate_variant_b", { content_id: c.id });
            if (res && res.ok) {
                await this.loadAll();
                const created = this.state.contents.find((x) => x.id === res.content_id);
                if (created) this.pickContent(created);
                this.setNotice(`AI đã tạo Biến thể B đối chứng "${res.name}" (khóa Nháp chờ duyệt) — sẵn sàng chạy A/B Testing.`, "success");
            } else {
                this.setNotice((res && res.error) || "Không thể tạo Biến thể B.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi tạo Biến thể B.", "error");
        }
    }

    useAiReply(interaction) {
        if (!interaction || !interaction.ai_suggested_reply) return;
        this.state.replyDrafts[interaction.id] = interaction.ai_suggested_reply;
        this.setNotice("Đã điền sẵn câu trả lời gợi ý từ AI — bạn có thể chỉnh lại rồi bấm Gửi.", "info");
    }

    getIntentLabel(intent) {
        const m = {
            purchase_intent: "Hỏi mua / Báo giá",
            complaint: "Khiếu nại",
            support: "Hỏi kỹ thuật",
            praise: "Khen ngợi",
            spam: "Tin rác / Spam",
        };
        return m[intent] || "Hỗ trợ";
    }

    getIntentBadge(intent) {
        if (intent === "purchase_intent") return "mkt-badge mkt-badge-ok";
        if (intent === "complaint") return "mkt-badge mkt-badge-danger";
        if (intent === "spam") return "mkt-badge mkt-badge-muted";
        return "mkt-badge mkt-badge-info";
    }

    getDeliverabilityBadge(score) {
        const s = Number(score || 0);
        if (s >= 85) return "mkt-badge mkt-badge-ok";
        if (s >= 70) return "mkt-badge mkt-badge-info";
        if (s >= 55) return "mkt-badge mkt-badge-warn";
        return "mkt-badge mkt-badge-danger";
    }

    getTestBarConfig(chType) {
        const t = chType || "email";
        if (t === "in_app") {
            return {
                needsCustomer: true,
                needsAddress: false,
                optionalAddress: true,
                badge: "Đẩy thẳng vào Chuông Cổng :3000 — không cần nhập Email/SĐT",
                placeholder: "",
                buttonLabel: "Gửi thử lên Cổng :3000",
            };
        }
        if (t === "web_push") {
            return {
                needsCustomer: true,
                needsAddress: false,
                optionalAddress: true,
                badge: "Gửi đẩy trình duyệt khách hàng — không cần nhập Email/SĐT",
                placeholder: "",
                buttonLabel: "Gửi thử Web Push",
            };
        }
        if (t === "webhook") {
            const hasDef = !!this.state.hasWebhookConfigured;
            return {
                needsCustomer: false,
                needsAddress: true,
                optionalAddress: hasDef,
                badge: hasDef ? "Đã có Webhook mặc định — có thể bấm gửi ngay" : "",
                placeholder: hasDef
                    ? "Để trống để gửi tới Discord / Slack Webhook mặc định (hoặc dán URL khác)..."
                    : "Dán URL Discord / Slack Webhook nhận bản [BẢN XEM THỬ]...",
                buttonLabel: "Gửi thử Webhook",
            };
        }
        if (t === "telegram") {
            const defChat = this.state.defaultTelegramChatId || "";
            return {
                needsCustomer: false,
                needsAddress: true,
                optionalAddress: !!defChat,
                badge: defChat ? `Chat ID mặc định: ${defChat}` : "",
                placeholder: defChat
                    ? `Để trống để gửi tới Chat ID mặc định (${defChat}) hoặc nhập ID khác...`
                    : "Nhập Telegram Chat ID nhận bản [BẢN XEM THỬ]...",
                buttonLabel: "Gửi thử Telegram",
            };
        }
        return {
            needsCustomer: false,
            needsAddress: true,
            optionalAddress: false,
            badge: "",
            placeholder: "Nhập địa chỉ Email nhận bản [BẢN XEM THỬ] (VD: ten@congty.vn)...",
            buttonLabel: "Gửi thử Email",
        };
    }

    async sendTestContent(mode = "email_tab") {
        const addr = (this.state.testAddress || "").trim();
        let payload;
        if (mode === "sms_tab") {
            if (!addr) {
                this.setNotice("Vui lòng nhập số điện thoại Việt Nam nhận bản xem thử (VD: 0912345678).", "error");
                return;
            }
            const smsRec = this.getSelectedSmsRecord();
            payload = {
                content_id: this.state.selectedSmsId || null,
                target_address: addr,
                channel_type: (smsRec && smsRec.channel_type) || "sms",
                subject: (smsRec && smsRec.subject) || "Bản xem thử SMS / Zalo ZNS",
                body_text: this.state.smsText,
            };
        } else {
            const c = this.state.selectedContent;
            if (!c) return;
            const cfg = this.getTestBarConfig(c.channel_type);
            if (cfg.needsAddress && !cfg.optionalAddress && !addr) {
                const errMap = {
                    email: "Vui lòng nhập địa chỉ Email nhận bản xem thử.",
                    telegram: "Vui lòng nhập Telegram Chat ID nhận bản xem thử.",
                    webhook: "Vui lòng nhập URL Discord / Slack Webhook nhận bản xem thử.",
                };
                this.setNotice(errMap[c.channel_type] || "Vui lòng nhập địa chỉ nhận bản xem thử.", "error");
                return;
            }
            payload = {
                content_id: c.id,
                target_address: cfg.needsCustomer ? "" : addr,
                customer_id: cfg.needsCustomer ? (Number(this.state.testCustomerId) || null) : null,
                channel_type: c.channel_type,
                subject: c.subject,
                body_html: c.body_html,
                body_text: c.body_text,
            };
        }
        this.state.sendingTest = true;
        try {
            const res = await rpc("/mkt_hub/studio/send_test", payload);
            if (res && res.ok) {
                const extraNote = res.delivery_note
                    ? ` — ${res.delivery_note}`
                    : ` (Chế độ: ${res.mode === "production" ? "Kết nối thật" : "Thử nghiệm"}) — Không làm ảnh hưởng KPI chiến dịch.`;
                this.setNotice(`Đã gửi thành công "${res.subject}" tới ${res.address}${extraNote}`, "success");
            } else {
                this.setNotice((res && res.error) || "Gửi bản xem thử không thành công.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi gửi bản xem thử.", "error");
        } finally {
            this.state.sendingTest = false;
        }
    }

    // ==================== TAB 5: UTM LINK & EVENT QR CODE ====================
    async createUtmQrLink() {
        if (!this.state.qrForm.campaign_id) {
            this.setNotice("Vui lòng chọn một chiến dịch trước khi tạo Link UTM & Mã QR.", "error");
            return;
        }
        if (!(this.state.qrForm.target_url || "").trim()) {
            this.setNotice("Vui lòng nhập URL đích cho liên kết.", "error");
            return;
        }
        this.state.creatingQr = true;
        try {
            const res = await rpc("/mkt_hub/studio/create_utm_qr", {
                campaign_id: Number(this.state.qrForm.campaign_id),
                target_url: this.state.qrForm.target_url.trim(),
                name: (this.state.qrForm.name || "").trim(),
                utm_source: this.state.qrForm.utm_source,
                utm_medium: this.state.qrForm.utm_medium,
            });
            if (res && res.ok) {
                this.state.createdQrLink = res.link;
                this.state.qrForm.name = "";
                this.setNotice(`Đã tạo liên kết UTM rút gọn (${res.link.short_code}) và sinh mã QR sự kiện PNG thành công.`, "success");
                await this.loadAll();
            } else {
                this.setNotice((res && res.error) || "Không thể tạo liên kết UTM & Mã QR.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi tạo liên kết UTM & Mã QR.", "error");
        } finally {
            this.state.creatingQr = false;
        }
    }

    pickExistingLink(lk) {
        this.state.createdQrLink = lk;
    }

    async copyText(txt) {
        try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
                await navigator.clipboard.writeText(txt);
            }
            this.setNotice(`Đã sao chép liên kết: ${txt}`, "success");
        } catch (_e) {
            this.setNotice(`Liên kết của bạn: ${txt}`, "info");
        }
    }

    // ==================== TAB 2: SMS / ZALO ZNS ====================
    onSmsFieldInput(field, val) {
        this.state[field] = val;
        if (this._smsDebounce) clearTimeout(this._smsDebounce);
        this._smsDebounce = setTimeout(() => this.analyzeSms(false), 260);
    }

    async analyzeSms(cleanSmart) {
        try {
            const res = await rpc("/mkt_hub/studio/analyze_sms", {
                text: this.state.smsText,
                unit_cost: Number(this.state.smsUnitCost || 550),
                audience_count: Number(this.state.smsAudience || 0),
                clean_smart: Boolean(cleanSmart),
            });
            this.state.smsResult = res;
            if (cleanSmart && res.text !== undefined) {
                this.state.smsText = res.text;
                this.setNotice("Đã chuẩn hóa ký tự thông minh về bảng mã chuẩn GSM-7.", "success");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Không thể phân tích nội dung SMS.", "error");
        }
    }

    loadSmsFromContent(c) {
        this.state.selectedSmsId = c.id;
        this.state.smsText = c.body_text || "";
        this.analyzeSms(false);
    }

    async saveSmsContent() {
        if (!this.state.selectedSmsId) {
            this.setNotice("Vui lòng chọn một mẫu SMS / Zalo ZNS bên dưới trước khi lưu.", "error");
            return;
        }
        const rec = this.state.contents.find((x) => x.id === this.state.selectedSmsId);
        try {
            const res = await rpc("/mkt_hub/studio/save_content", {
                content_id: this.state.selectedSmsId,
                subject: (rec && rec.subject) || "",
                body_text: this.state.smsText,
            });
            if (res && res.ok) {
                this.setNotice("Đã lưu nội dung mẫu SMS / Zalo ZNS thành công.", "success");
                await this.loadAll();
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi khi lưu mẫu SMS.", "error");
        }
    }

    // ==================== TAB 3: DYNAMIC MARKETING CARD ====================
    pickCard(k, renderNow = true) {
        this.state.selectedCardId = k.id;
        this.state.cardForm.name = k.name || "";
        this.state.cardForm.campaign_id = String(k.campaign_id || "");
        this.state.cardForm.theme_key = k.layout_theme || "nordic_slate";
        this.state.cardForm.badge_text = k.badge_text || "DAINAM TECH ERP";
        this.state.cardForm.header = k.header_template || "";
        this.state.cardForm.subheader = k.subheader_template || "";
        this.state.cardForm.cta_label = k.cta_label || "Khám phá ngay";
        this.state.cardForm.campaign_code = k.campaign_code || "MKT-2026";
        this.state.cardForm.post_suggestion = k.post_suggestion || "";
        if (renderNow) this.renderCardPreview();
    }

    startNewCard() {
        this.state.selectedCardId = null;
        this.state.cardForm.name = "Thẻ ưu đãi mới";
        this.setNotice("Đang tạo mẫu thẻ mới — chỉnh thông tin rồi nhấn Lưu mẫu thẻ.", "info");
    }

    async onCardThemeChange(themeKey) {
        this.state.cardForm.theme_key = themeKey;
        await this.renderCardPreview();
    }

    async renderCardPreview() {
        try {
            const res = await rpc("/mkt_hub/studio/render_card_preview", this.state.cardForm);
            if (res && res.ok) {
                this.state.cardPreviewUri = res.image_data_uri;
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Không thể render ảnh xem trước.", "error");
        }
    }

    async saveCardConfig() {
        try {
            const res = await rpc("/mkt_hub/studio/save_card", {
                card_id: this.state.selectedCardId || null,
                campaign_id: Number(this.state.cardForm.campaign_id) || null,
                name: this.state.cardForm.name,
                theme_key: this.state.cardForm.theme_key,
                badge_text: this.state.cardForm.badge_text,
                header: this.state.cardForm.header,
                subheader: this.state.cardForm.subheader,
                cta_label: this.state.cardForm.cta_label,
                post_suggestion: this.state.cardForm.post_suggestion,
            });
            if (res && res.ok) {
                this.state.selectedCardId = res.card_id;
                this.setNotice("Đã lưu mẫu thẻ chia sẻ và tự động cập nhật ảnh cho khách hàng.", "success");
                await this.loadAll();
                await this.renderCardPreview();
            } else {
                this.setNotice((res && res.error) || "Không thể lưu mẫu thẻ.", "error");
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi khi lưu mẫu thẻ.", "error");
        }
    }

    // ==================== TAB 4: SOCIAL & OMNICHANNEL INBOX (PHÂN CHIA THEO BÀI ĐĂNG) ====================
    selectSocialPost(key) {
        this.state.selectedPubKey = key;
    }

    _matchSocialFilter(i) {
        if (this.state.inboxFilter === "new") return i.state === "new";
        if (this.state.inboxFilter === "negative") return i.sentiment === "negative";
        return true;
    }

    getSocialPostList() {
        const pubs = this.state.publications || [];
        const inbox = this.state.inbox || [];
        const byPub = new Map();
        const unassigned = [];

        for (const item of inbox) {
            if (item.publication_id) {
                const key = `pub_${item.publication_id}`;
                if (!byPub.has(key)) byPub.set(key, []);
                byPub.get(key).push(item);
            } else {
                unassigned.push(item);
            }
        }

        const list = pubs.map((p) => {
            const key = `pub_${p.id}`;
            const items = byPub.get(key) || [];
            byPub.delete(key);
            return {
                ...p,
                key,
                title: p.headline || p.name || `Bài đăng #${p.id}`,
                inboxTotal: items.length,
                inboxPending: items.filter((i) => i.state === "new").length,
                inboxNegative: items.filter((i) => i.sentiment === "negative").length,
                items,
            };
        });

        for (const [key, items] of byPub.entries()) {
            const first = items[0];
            list.push({
                id: first.publication_id,
                key,
                name: first.post_title,
                title: first.post_title || `Bài đăng #${first.publication_id}`,
                channel_type: first.channel_type || "facebook",
                account_name: first.channel || "",
                is_sponsored: false,
                state: "published",
                reach: 0,
                likes: 0,
                comments: items.length,
                shares: 0,
                error: "",
                inboxTotal: items.length,
                inboxPending: items.filter((i) => i.state === "new").length,
                inboxNegative: items.filter((i) => i.sentiment === "negative").length,
                items,
            });
        }

        if (unassigned.length) {
            list.push({
                id: null,
                key: "unassigned",
                name: "Tin nhắn trực tiếp / Chưa gắn bài đăng",
                title: "Tin nhắn trực tiếp / Chưa gắn bài đăng",
                channel_type: "facebook",
                account_name: "Omnichannel Inbox",
                is_sponsored: false,
                state: "published",
                reach: 0,
                likes: 0,
                comments: unassigned.length,
                shares: 0,
                error: "",
                inboxTotal: unassigned.length,
                inboxPending: unassigned.filter((i) => i.state === "new").length,
                inboxNegative: unassigned.filter((i) => i.sentiment === "negative").length,
                items: unassigned,
            });
        }
        return list;
    }

    getActiveSocialPost() {
        if (this.state.selectedPubKey === "grouped") return null;
        return this.getSocialPostList().find((p) => p.key === this.state.selectedPubKey) || null;
    }

    getFilteredInbox() {
        const active = this.getActiveSocialPost();
        if (!active) return [];
        return active.items.filter((i) => this._matchSocialFilter(i));
    }

    getGroupedSocialInbox() {
        return this.getSocialPostList()
            .map((p) => ({
                ...p,
                filteredItems: p.items.filter((i) => this._matchSocialFilter(i)),
            }))
            .filter((g) => g.filteredItems.length > 0);
    }

    async publishSocial(pubId) {
        try {
            const res = await rpc("/mkt_hub/studio/publish_social", { publication_id: pubId });
            if (res && res.ok && res.state === "published") {
                this.setNotice("Đã đăng bài thành công trên kênh Social.", "success");
            } else {
                this.setNotice((res && res.error) || "Đăng bài không thành công.", "error");
            }
            await this.loadAll();
        } catch (err) {
            this.setNotice((err && err.message) || "Lỗi đăng bài Social.", "error");
        }
    }

    async inboxAction(id, action) {
        try {
            const replyText = this.state.replyDrafts[id] || "";
            const res = await rpc("/mkt_hub/studio/inbox_action", {
                interaction_id: id,
                action,
                reply_text: replyText,
            });
            if (res && res.ok) {
                if (action === "lead") {
                    this.setNotice(`Đã chuyển thành Khách hàng tiềm năng CRM (#${res.lead_id}).`, "success");
                } else if (action === "chatbot") {
                    this.setNotice("Đã chuyển sang phân hệ CSKH để tiếp nhận hỗ trợ.", "success");
                } else if (action === "ignore") {
                    this.setNotice("Đã ẩn tương tác này khỏi danh sách chờ xử lý.", "info");
                } else {
                    this.state.replyDrafts[id] = "";
                    this.setNotice("Đã gửi phản hồi trực tiếp cho khách hàng.", "success");
                }
                await this.loadAll();
            }
        } catch (err) {
            this.setNotice((err && err.message) || "Không thể xử lý tương tác này.", "error");
        }
    }

    getContentStateLabel(st) {
        const m = { draft: "Bản nháp", review: "Chờ duyệt", approved: "Đã phê duyệt", archived: "Lưu trữ" };
        return m[st] || st;
    }

    getSocialStateLabel(st) {
        const m = { draft: "Bản nháp", scheduled: "Đã lên lịch", published: "Đã đăng", failed: "Đăng lỗi", deleted_externally: "Đã xóa ngoài" };
        return m[st] || st;
    }

    getSentimentLabel(s) {
        const m = { positive: "Tích cực", neutral: "Trung lập", negative: "Khiếu nại / Tiêu cực" };
        return m[s] || s;
    }

    getInboxStateLabel(s) {
        const m = { new: "Chưa xử lý", replied: "Đã phản hồi", converted_lead: "Đã tạo Lead", pushed_cskh: "Đã chuyển CSKH", ignored: "Đã bỏ qua" };
        return m[s] || s;
    }

    formatMoney(val) {
        return new Intl.NumberFormat("vi-VN").format(Math.round(val || 0)) + " ₫";
    }
}

registry.category("actions").add("unified_marketing_hub.studio", MktStudio);
