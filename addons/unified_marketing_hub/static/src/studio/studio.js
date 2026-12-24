/** @odoo-module **/

import { Component, proxy, useProps, onMounted } from "@odoo/owl";
import { markup } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class MktStudio extends Component {
    static template = "unified_marketing_hub.Studio";
    props = useProps();

    setup() {
        this.state = proxy({
            activeTab: "email",
            contents: [],
            cards: [],
            publications: [],
            inbox: [],
            selectedContent: null,
            smsText: "DaiNam Tech kinh chao {{ name | default:'Anh/Chi' }}. Uu dai goi ERP 2026 giam 20% thang nay! Chi tiet: https://dainamtech.vn/erp. Soan TC gui 19001234 de tu choi.",
            smsAudience: 500,
            smsUnitCost: 550,
            smsResult: null,
            cardForm: {
                theme_key: "nordic_slate",
                recipient_name: "Nguyễn Hoàng Phương Quỳnh Anh — Công ty Đắk Lắk",
                header: "Thư Mời Hội Nghị DaiNam Tech ERP 2026",
                subheader: "Khám phá hệ sinh thái ERP 11 phân hệ & Unified Marketing Hub tích hợp AI bảo mật.",
                badge_text: "DAINAM TECH ERP • VIP PASS",
                cta_label: "Xác nhận tham dự ngay",
                campaign_code: "MKT-SUMMIT-26",
            },
            cardPreviewUri: "",
            notice: "",
        });
        onMounted(async () => {
            await this.loadAll();
            await this.analyzeSms(false);
            await this.renderCardPreview();
        });
    }

    async loadAll() {
        const res = await rpc("/mkt_hub/studio/overview", {});
        this.state.contents = res.contents || [];
        this.state.cards = res.cards || [];
        this.state.publications = res.publications || [];
        this.state.inbox = res.inbox || [];
        const emails = this.getContentsByChannel(["email"]);
        if (emails.length && !this.state.selectedContent) {
            this.pickContent(emails[0]);
        }
    }

    setTab(tab) {
        this.state.activeTab = tab;
        this.state.notice = "";
    }

    getContentsByChannel(types) {
        return (this.state.contents || []).filter((c) => types.includes(c.channel_type));
    }

    pickContent(c) {
        this.state.selectedContent = { ...c };
    }

    getSafeEmailPreview() {
        const htmlStr = (this.state.selectedContent && this.state.selectedContent.body_html) || "";
        const cleaned = htmlStr.replace(/<script[\s\S]*?>[\s\S]*?<\/script>/gi, "");
        return markup(cleaned);
    }

    async saveContent() {
        const c = this.state.selectedContent;
        if (!c) return;
        const res = await rpc("/mkt_hub/studio/save_content", {
            content_id: c.id,
            subject: c.subject,
            body_html: c.body_html,
            body_text: c.body_text,
        });
        if (res.ok) {
            this.state.notice = "✅ Đã lưu nội dung & kiểm tra biên HTML.";
            await this.loadAll();
        }
    }

    async runAiGenerate() {
        const c = this.state.selectedContent;
        if (!c) return;
        const res = await rpc("/mkt_hub/studio/ai_generate", { content_id: c.id });
        if (res.ok) {
            this.state.selectedContent.subject = res.subject;
            this.state.selectedContent.body_html = res.body_html;
            this.state.selectedContent.body_text = res.body_text;
            this.state.selectedContent.state = res.state;
            this.state.selectedContent.ai_generated = true;
            this.state.notice = "✨ Trợ lý AI đã sinh nội dung (đã che PII qua DLP) và khóa ở trạng thái Draft chờ bạn kiểm duyệt!";
            await this.loadAll();
        } else {
            this.state.notice = "⚠️ " + res.error;
        }
    }

    async approveContent() {
        const c = this.state.selectedContent;
        if (!c) return;
        const res = await rpc("/mkt_hub/studio/approve_content", { content_id: c.id });
        if (res.ok) {
            this.state.selectedContent.state = res.state;
            this.state.notice = "✅ Đã phê duyệt nội dung phát hành (Human-in-the-loop).";
            await this.loadAll();
        } else {
            this.state.notice = "⚠️ " + res.error;
        }
    }

    async onSmsFieldInput(field, val) {
        this.state[field] = val;
        await this.analyzeSms(false);
    }

    async onCardThemeChange(themeKey) {
        this.state.cardForm.theme_key = themeKey;
        await this.renderCardPreview();
    }

    async analyzeSms(cleanSmart) {
        const res = await rpc("/mkt_hub/studio/analyze_sms", {
            text: this.state.smsText,
            unit_cost: Number(this.state.smsUnitCost || 550),
            audience_count: Number(this.state.smsAudience || 0),
            clean_smart: Boolean(cleanSmart),
        });
        this.state.smsResult = res;
        if (cleanSmart && res.text !== undefined) {
            this.state.smsText = res.text;
            this.state.notice = "🧹 Đã chuẩn hóa ký tự thông minh từ Word về GSM-7.";
        }
    }

    loadSmsFromContent(c) {
        this.state.smsText = c.body_text || "";
        this.analyzeSms(false);
    }

    async renderCardPreview() {
        const res = await rpc("/mkt_hub/studio/render_card_preview", this.state.cardForm);
        if (res.ok) {
            this.state.cardPreviewUri = res.image_data_uri;
        }
    }

    async publishSocial(pubId) {
        const res = await rpc("/mkt_hub/studio/publish_social", { publication_id: pubId });
        this.state.notice = res.ok
            ? (res.state === "published" ? "📣 Đã đăng bài thành công trên kênh!" : "⚠️ Kênh báo lỗi: " + res.error)
            : "⚠️ " + res.error;
        await this.loadAll();
    }

    async inboxAction(id, action) {
        const res = await rpc("/mkt_hub/studio/inbox_action", { interaction_id: id, action });
        if (res.ok) {
            this.state.notice = action === "lead"
                ? `✅ Đã chuyển thành Lead CRM (#${res.lead_id}) gắn chuẩn UTM!`
                : "🤖 Đã đẩy tương tác sang phân hệ Chatbot CSKH!";
            await this.loadAll();
        }
    }

    formatMoney(val) {
        return new Intl.NumberFormat("vi-VN").format(Math.round(val || 0)) + " ₫";
    }
}

registry.category("actions").add("unified_marketing_hub.studio", MktStudio);
