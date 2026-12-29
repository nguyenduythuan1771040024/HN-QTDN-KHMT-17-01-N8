/** @odoo-module **/

import { Component, proxy, useProps, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

export class MktFbAdsManager extends Component {
    static template = "unified_marketing_hub.FbAdsManager";
    props = useProps();

    setup() {
        this.action = useService("action");
        this.state = proxy({
            loading: false,
            notice: "",
            noticeType: "success",
            activeTab: "ads3tier", // ads3tier | autopost | inbox | rules
            toolsMenuOpen: false,
            data: null,
            selectedPostId: null,
            inboxPostKey: null, // "pub_<id>" | "unassigned" | "grouped"
            inboxFilter: "all", // all | new | negative
            replyDrafts: {},
            busyAction: "",
            compose: {
                campaign_id: "",
                product_id: "",
                card_config_id: "",
                headline: "",
                body_text: "",
                cta_type: "get_quote",
                is_sponsored: true,
                daily_budget: 1500000,
                enable_lead_form: true,
                auto_boost_enabled: true,
                publish_now: true,
                scheduled_at: "",
            },
        });
        onMounted(() => this.loadAll());
    }

    async loadAll() {
        this.state.loading = true;
        try {
            const res = await rpc("/mkt_hub/fb_ads/overview", {});
            this.state.data = res;
            if (!this.state.compose.campaign_id && res.options.campaigns.length) {
                this.state.compose.campaign_id = res.options.campaigns[0].id;
            }
            if (!this.state.compose.product_id && res.options.products.length) {
                this.state.compose.product_id = res.options.products[0].id;
            }
            if (!this.state.compose.card_config_id && res.options.cards.length) {
                this.state.compose.card_config_id = res.options.cards[0].id;
            }
            if (!this.state.selectedPostId && res.posts.length) {
                this.state.selectedPostId = res.posts[0].id;
            } else if (this.state.selectedPostId && !res.posts.some((p) => p.id === this.state.selectedPostId)) {
                this.state.selectedPostId = res.posts.length ? res.posts[0].id : null;
            }
            // Mặc định chọn bài đăng có bình luận mới nhất trong Hộp thư (tránh trộn lẫn)
            const navPosts = this.getInboxPostList();
            if (!this.state.inboxPostKey) {
                const withCmts = navPosts.find((x) => x.total > 0);
                this.state.inboxPostKey = withCmts ? withCmts.key : (navPosts[0] ? navPosts[0].key : "grouped");
            } else if (
                this.state.inboxPostKey !== "grouped" &&
                !navPosts.some((x) => x.key === this.state.inboxPostKey)
            ) {
                const withCmts = navPosts.find((x) => x.total > 0);
                this.state.inboxPostKey = withCmts ? withCmts.key : "grouped";
            }
        } catch (err) {
            this.showNotice("Không thể tải dữ liệu Facebook Ads: " + (err.message || err), "error");
        } finally {
            this.state.loading = false;
        }
    }

    showNotice(msg, type = "success") {
        this.state.notice = msg;
        this.state.noticeType = type;
    }

    setTab(tab) {
        this.state.activeTab = tab;
        this.state.toolsMenuOpen = false;
    }

    runToolAction(fn) {
        this.state.toolsMenuOpen = false;
        if (typeof fn === "function") fn();
    }

    getSelectedPost() {
        if (!this.state.data || !this.state.data.posts.length) return null;
        return this.state.data.posts.find((p) => p.id === this.state.selectedPostId) || this.state.data.posts[0];
    }

    pickPost(postId) {
        this.state.selectedPostId = postId;
    }

    openPostInbox(postId) {
        this.state.selectedPostId = postId;
        this.state.inboxPostKey = `pub_${postId}`;
        this.state.activeTab = "inbox";
        this.state.toolsMenuOpen = false;
    }

    selectInboxPost(key) {
        this.state.inboxPostKey = key;
    }

    _matchInboxFilter(item) {
        if (this.state.inboxFilter === "new") return item.state === "new";
        if (this.state.inboxFilter === "negative") return item.sentiment === "negative";
        return true;
    }

    getInboxPostList() {
        const posts = (this.state.data && this.state.data.posts) || [];
        const inbox = (this.state.data && this.state.data.inbox) || [];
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

        const list = posts.map((p) => {
            const key = `pub_${p.id}`;
            const items = byPub.get(key) || [];
            const pending = items.filter((i) => i.state === "new").length;
            const negative = items.filter((i) => i.sentiment === "negative").length;
            byPub.delete(key);
            return {
                key,
                pubId: p.id,
                title: p.headline || p.name || `Bài viết #${p.id}`,
                isSponsored: !!p.is_sponsored,
                deliveryState: p.ad_delivery_state,
                deliveryLabel: p.ad_delivery_label || "",
                state: p.state,
                productName: p.product_name || p.campaign_name || "",
                reach: (p.metrics && p.metrics.reach) || 0,
                likes: (p.metrics && p.metrics.likes) || 0,
                leads: (p.metrics && p.metrics.leads_count) || 0,
                total: items.length,
                pending,
                negative,
                items,
            };
        });

        // Bài có bình luận nhưng không nằm trong top 50 posts vẫn hiển thị gọn
        for (const [key, items] of byPub.entries()) {
            const first = items[0];
            list.push({
                key,
                pubId: first.publication_id,
                title: first.post_title || `Bài viết #${first.publication_id}`,
                isSponsored: !!first.post_is_sponsored,
                deliveryState: "organic",
                deliveryLabel: first.post_delivery_label || "Facebook",
                state: "published",
                productName: "",
                reach: 0,
                likes: 0,
                leads: 0,
                total: items.length,
                pending: items.filter((i) => i.state === "new").length,
                negative: items.filter((i) => i.sentiment === "negative").length,
                items,
            });
        }

        list.sort((a, b) => {
            if ((b.pending > 0) !== (a.pending > 0)) return b.pending > 0 ? 1 : -1;
            if ((b.total > 0) !== (a.total > 0)) return b.total > 0 ? 1 : -1;
            if (b.total !== a.total) return b.total - a.total;
            return (b.pubId || 0) - (a.pubId || 0);
        });

        if (unassigned.length) {
            list.push({
                key: "unassigned",
                pubId: null,
                title: "Tin nhắn Fanpage / Chưa gắn bài viết",
                isSponsored: false,
                deliveryState: "organic",
                deliveryLabel: "Hộp thư chung",
                state: "published",
                productName: "Tương tác trực tiếp qua Messenger / Fanpage",
                reach: 0,
                likes: 0,
                leads: 0,
                total: unassigned.length,
                pending: unassigned.filter((i) => i.state === "new").length,
                negative: unassigned.filter((i) => i.sentiment === "negative").length,
                items: unassigned,
            });
        }
        return list;
    }

    getActiveInboxPost() {
        if (this.state.inboxPostKey === "grouped") return null;
        return this.getInboxPostList().find((p) => p.key === this.state.inboxPostKey) || null;
    }

    getActiveInboxItems() {
        const active = this.getActiveInboxPost();
        if (!active) return [];
        return active.items.filter((i) => this._matchInboxFilter(i));
    }

    getGroupedInboxSections() {
        return this.getInboxPostList()
            .map((post) => ({
                ...post,
                filteredItems: post.items.filter((i) => this._matchInboxFilter(i)),
            }))
            .filter((g) => g.filteredItems.length > 0);
    }

    getTotalPendingInbox() {
        const inbox = (this.state.data && this.state.data.inbox) || [];
        return inbox.filter((i) => i.state === "new").length;
    }

    async quickConvertToLead(inter) {
        try {
            const res = await rpc("/mkt_hub/studio/inbox_action", {
                interaction_id: inter.id,
                action: "lead",
            });
            if (res && res.ok) {
                this.showNotice(`Đã chuyển bình luận của ${inter.author_name} thành Khách hàng tiềm năng CRM (#${res.lead_id}).`, "success");
                await this.loadAll();
            } else {
                this.showNotice((res && res.error) || "Không thể chuyển thành Lead CRM.", "error");
            }
        } catch (err) {
            this.showNotice("Lỗi chuyển Lead CRM: " + (err.message || err), "error");
        }
    }

    formatMoney(val) {
        const n = Math.round(Number(val) || 0);
        return n.toLocaleString("vi-VN") + " ₫";
    }

    formatCompactMoney(val) {
        const n = Number(val) || 0;
        if (n >= 1e9) return (n / 1e9).toFixed(2) + " tỷ";
        if (n >= 1e6) return (n / 1e6).toFixed(1) + " tr";
        if (n >= 1e3) return Math.round(n / 1e3) + "k";
        return Math.round(n).toLocaleString("vi-VN") + " ₫";
    }

    formatNumber(val) {
        return Math.round(Number(val) || 0).toLocaleString("vi-VN");
    }

    isSameId(a, b) {
        return parseInt(a || 0, 10) === parseInt(b || 0, 10);
    }

    getDeliveryBadge(state) {
        if (state === "active") return "mkt-badge mkt-badge-ok";
        if (["ad_fatigue", "learning", "in_review", "learning_limited"].includes(state)) return "mkt-badge mkt-badge-warn";
        if (["rejected_policy", "budget_exhausted"].includes(state)) return "mkt-badge mkt-badge-danger";
        if (state === "organic") return "mkt-badge mkt-badge-info";
        return "mkt-badge mkt-badge-muted";
    }

    getIntentBadge(intent) {
        if (intent === "purchase_intent") return "mkt-badge mkt-badge-ok";
        if (intent === "complaint") return "mkt-badge mkt-badge-danger";
        if (intent === "praise") return "mkt-badge mkt-badge-info";
        return "mkt-badge mkt-badge-muted";
    }

    getIntentLabel(intent) {
        const map = {
            purchase_intent: "Hỏi mua / Báo giá",
            complaint: "Khiếu nại",
            support: "Hỏi kỹ thuật",
            praise: "Khen ngợi",
            spam: "Tin rác",
        };
        return map[intent] || "Tư vấn";
    }

    getRuleTypeLabel(t) {
        const map = {
            pause_high_cpa: "Tự tắt CPA vượt trần",
            alert_ad_fatigue: "Cảnh báo Mỏi QC (Freq)",
            pause_low_ctr: "Tự tắt CTR thấp",
            auto_boost_organic: "Auto-Boost bài tương tác cao",
            pause_out_of_stock: "Tự tắt khi hết tồn kho",
        };
        return map[t] || t;
    }

    getPreviewImageSrc(post) {
        if (!post || !post.image_url) return "";
        return post.image_url;
    }

    getBarWidthStyle(pct) {
        const w = Math.max(0, Math.min(100, parseFloat(pct) || 0));
        return `width:${w}%;`;
    }

    async submitNewPost() {
        const c = this.state.compose;
        if (!c.headline.trim() || !c.body_text.trim()) {
            this.showNotice("Vui lòng nhập Tiêu đề nổi bật và Nội dung bài đăng Facebook.", "error");
            return;
        }
        this.state.busyAction = "create_post";
        try {
            const res = await rpc("/mkt_hub/fb_ads/create_post", {
                campaign_id: c.campaign_id ? parseInt(c.campaign_id, 10) : false,
                product_id: c.product_id ? parseInt(c.product_id, 10) : false,
                card_config_id: c.card_config_id ? parseInt(c.card_config_id, 10) : false,
                headline: c.headline.trim(),
                body_text: c.body_text.trim(),
                cta_type: c.cta_type,
                is_sponsored: !!c.is_sponsored,
                daily_budget: parseFloat(c.daily_budget) || 1500000,
                enable_lead_form: !!c.enable_lead_form,
                auto_boost_enabled: !!c.auto_boost_enabled,
                publish_now: !!c.publish_now,
                scheduled_at: c.scheduled_at || false,
            });
            if (!res.ok) {
                this.showNotice(res.error || "Lỗi khi tạo bài đăng.", "error");
                return;
            }
            c.headline = "";
            c.body_text = "";
            this.state.selectedPostId = res.publication.id;
            const msg = c.publish_now
                ? `Đã đăng bài #${res.publication.id} lên Facebook Giả lập (:3002)!`
                : `Đã hẹn giờ tự động đăng bài #${res.publication.id}.`;
            this.showNotice(msg, "success");
            await this.loadAll();
            this.state.activeTab = "ads3tier";
        } catch (err) {
            this.showNotice("Lỗi: " + (err.message || err), "error");
        } finally {
            this.state.busyAction = "";
        }
    }

    async postAction(pubId, action) {
        this.state.busyAction = `${action}_${pubId}`;
        try {
            const res = await rpc("/mkt_hub/fb_ads/post_action", { pub_id: pubId, action });
            if (res.ok) {
                const labels = {
                    publish: "Đã đăng bài lên Facebook Giả lập (:3002)!",
                    boost: "Đã Boost bài viết thành Quảng cáo (Được tài trợ)!",
                    pause: "Đã tạm dừng phân phối quảng cáo.",
                    resume: "Đã kích hoạt lại phân phối quảng cáo.",
                };
                this.showNotice(labels[action] || "Cập nhật thành công.", "success");
                await this.loadAll();
            } else {
                this.showNotice(res.error || "Thao tác thất bại.", "error");
            }
        } finally {
            this.state.busyAction = "";
        }
    }

    async toggleAdSet(adsetId, action) {
        this.state.busyAction = `adset_${adsetId}`;
        try {
            await rpc("/mkt_hub/fb_ads/adset_toggle", { adset_id: adsetId, action });
            this.showNotice(action === "pause" ? "Đã tạm dừng Nhóm QC." : "Đã kích hoạt Nhóm QC.", "success");
            await this.loadAll();
        } finally {
            this.state.busyAction = "";
        }
    }

    async aiGenerateSeries() {
        this.state.busyAction = "ai_series";
        try {
            const res = await rpc("/mkt_hub/fb_ads/ai_generate_series", {
                product_id: this.state.compose.product_id ? parseInt(this.state.compose.product_id, 10) : false,
                campaign_id: this.state.compose.campaign_id ? parseInt(this.state.compose.campaign_id, 10) : false,
            });
            if (res.ok) {
                this.showNotice(`AI đã soạn chuỗi ${res.count} bài đăng Facebook (trạng thái Nháp) — hãy duyệt và bấm Đăng/Hẹn giờ!`, "success");
                await this.loadAll();
                this.state.activeTab = "autopost";
            } else {
                this.showNotice(res.error || "Không thể soạn chuỗi bài.", "error");
            }
        } finally {
            this.state.busyAction = "";
        }
    }

    async runRulesNow() {
        this.state.busyAction = "run_rules";
        try {
            const res = await rpc("/mkt_hub/fb_ads/run_rules", {});
            if (res.triggered > 0) {
                this.showNotice(`Đã kích hoạt ${res.triggered} quy tắc: ${res.logs.join(" | ")}`, "warn");
            } else {
                this.showNotice("Tất cả bài quảng cáo đều nằm trong ngưỡng an toàn — chưa có quy tắc nào cần can thiệp.", "success");
            }
            await this.loadAll();
        } finally {
            this.state.busyAction = "";
        }
    }

    useAiReply(inter) {
        this.state.replyDrafts[inter.id] = inter.ai_suggested_reply || "";
    }

    async sendReply(inter) {
        const txt = (this.state.replyDrafts[inter.id] || "").trim();
        if (!txt) {
            this.showNotice("Vui lòng nhập nội dung trả lời bình luận.", "error");
            return;
        }
        await rpc("/mkt_hub/fb_ads/reply_comment", { interaction_id: inter.id, reply_text: txt });
        this.state.replyDrafts[inter.id] = "";
        this.showNotice("Đã phản hồi bình luận — nội dung đã hiện ngay trên Facebook Giả lập (:3002)!", "success");
        await this.loadAll();
    }

    async convertInboxToLead(interId) {
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: "Hộp thư Bình luận Facebook",
            res_model: "mkt.social.interaction",
            res_id: interId,
            views: [[false, "form"]],
        });
    }

    async runQuickSim(action) {
        const post = this.getSelectedPost();
        if (!post) {
            this.showNotice("Chưa có bài đăng Facebook nào để mô phỏng.", "error");
            return;
        }
        this.state.busyAction = `sim_${action}`;
        try {
            const res = await rpc("/mkt_hub/fb_ads/simulate", { pub_id: post.id, action });
            const ruleNote = res.rules_triggered > 0 ? ` | Tự động kích hoạt ${res.rules_triggered} Rule: ${res.rule_logs.join("; ")}` : "";
            this.showNotice((res.log || "Đã chạy mô phỏng.") + ruleNote, res.rules_triggered > 0 ? "warn" : "success");
            await this.loadAll();
        } finally {
            this.state.busyAction = "";
        }
    }

    openModel(resModel, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            views: [[false, "list"], [false, "form"]],
        });
    }
}

registry.category("actions").add("unified_marketing_hub.fb_ads_manager", MktFbAdsManager);
