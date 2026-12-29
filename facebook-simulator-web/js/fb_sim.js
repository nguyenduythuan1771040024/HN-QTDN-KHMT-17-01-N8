/* DaiNam Tech — Mock Facebook Simulator Client (:3002) */
let allPosts = [];
let currentFilter = "all";
let searchQuery = "";
let selectedSimPostId = null;

function esc(s) {
    return String(s || "").replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
}

function fmtMoney(v) {
    const n = Math.round(Number(v) || 0);
    if (n >= 1e6) return (n / 1e6).toFixed(1) + " tr";
    if (n >= 1e3) return Math.round(n / 1e3) + "k";
    return n.toLocaleString("vi-VN") + "₫";
}

function fmtNum(v) {
    return Math.round(Number(v) || 0).toLocaleString("vi-VN");
}

function showToast(msg) {
    const el = document.getElementById("fbToast");
    el.textContent = msg;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 3200);
}

function appendLog(msg) {
    const box = document.getElementById("simLog");
    const t = new Date().toLocaleTimeString("vi-VN");
    const entry = document.createElement("div");
    entry.className = "fb-log-entry";
    entry.textContent = `[${t}] ${msg}`;
    if (box.textContent.includes("Chờ kết nối")) box.innerHTML = "";
    box.prepend(entry);
    while (box.children.length > 18) box.lastChild.remove();
}

function getStatusClass(st) {
    if (st === "active") return "st-active";
    if (["ad_fatigue", "learning", "in_review", "learning_limited"].includes(st)) return "st-warn";
    if (["rejected_policy", "budget_exhausted"].includes(st)) return "st-danger";
    return "st-muted";
}

function getIntentBadge(intent) {
    if (intent === "purchase_intent") return `<span class="fb-intent-tag buy">AI: Hỏi mua</span>`;
    if (intent === "complaint") return `<span class="fb-intent-tag bad">AI: Khiếu nại</span>`;
    if (intent === "praise") return `<span class="fb-intent-tag buy">AI: Khen ngợi</span>`;
    return `<span class="fb-intent-tag">AI: Hỗ trợ</span>`;
}

async function fetchFeed(silent = false) {
    try {
        const resp = await fetch("/mkt/fb_sim/feed");
        const data = await resp.json();
        if (!data.ok) throw new Error(data.error || "API error");
        allPosts = data.posts || [];

        if (data.page) {
            document.getElementById("pgName").textContent = data.page.name;
            document.getElementById("pgHandle").textContent = data.page.handle;
            document.getElementById("pgFollowers").textContent = data.page.followers;
            document.getElementById("pgCategory").textContent = data.page.category;
            document.getElementById("pgAddress").textContent = data.page.address;
            document.getElementById("pgRules").textContent = `Quy tắc bảo vệ ngân sách: ${data.active_rules_count} đang bật`;
        }

        document.getElementById("cntAll").textContent = allPosts.length;
        document.getElementById("cntSponsored").textContent = allPosts.filter((p) => p.is_sponsored).length;
        document.getElementById("cntOrganic").textContent = allPosts.filter((p) => !p.is_sponsored).length;
        document.getElementById("cntAlerts").textContent = allPosts.filter((p) => ["ad_fatigue", "rejected_policy", "paused", "budget_exhausted"].includes(p.ad_delivery_state)).length;

        syncSimSelect();
        renderFeed();
        if (!silent) appendLog(`Đồng bộ thành công ${allPosts.length} bài viết từ Odoo :8069.`);
    } catch (err) {
        if (!silent) {
            appendLog(`Lỗi kết nối Odoo: ${err.message}`);
            showToast("Không kết nối được Odoo :8069");
        }
    }
}

function syncSimSelect() {
    const sel = document.getElementById("simPostSelect");
    const prev = selectedSimPostId || Number(sel.value) || (allPosts[0] && allPosts[0].id);
    sel.innerHTML = allPosts.map((p) =>
        `<option value="${p.id}" ${p.id === prev ? "selected" : ""}>#${p.id} ${p.is_sponsored ? "[Ads]" : "[Org]"} ${esc(p.headline.slice(0, 40))}</option>`
    ).join("");
    if (allPosts.length) {
        selectedSimPostId = Number(sel.value) || allPosts[0].id;
    }
}

function renderFeed() {
    const container = document.getElementById("fbFeed");
    const q = searchQuery.trim().toLowerCase();
    const list = allPosts.filter((p) => {
        if (currentFilter === "sponsored" && !p.is_sponsored) return false;
        if (currentFilter === "organic" && p.is_sponsored) return false;
        if (currentFilter === "alerts" && !["ad_fatigue", "rejected_policy", "paused", "budget_exhausted"].includes(p.ad_delivery_state)) return false;
        if (q && !(`${p.headline} ${p.body} ${p.product_name}`.toLowerCase().includes(q))) return false;
        return true;
    });

    if (!list.length) {
        container.innerHTML = `<div class="fb-post-card fb-empty-state">Không có bài viết nào phù hợp bộ lọc. Hãy đăng bài mới từ Odoo Ads Manager (:8069)!</div>`;
        return;
    }

    container.innerHTML = list.map((p) => {
        const m = p.metrics || {};
        const cmtsHtml = (p.comments || []).map((c) => `
            <div>
                <div class="fb-cmt-item">
                    <div class="fb-cmt-avatar">${esc((c.author_name || "K").slice(0, 2).toUpperCase())}</div>
                    <div class="fb-cmt-bubble">
                        <div class="fb-cmt-author">${esc(c.author_name)} ${getIntentBadge(c.ai_intent)}</div>
                        <div style="margin-top:2px;">${esc(c.content)}</div>
                    </div>
                </div>
                ${c.reply_text ? `<div class="fb-cmt-reply"><strong>DaiNam Tech (Phản hồi từ Odoo):</strong> ${esc(c.reply_text)}</div>` : ""}
            </div>
        `).join("");

        return `
        <article class="fb-post-card" data-pub-id="${p.id}">
            <div class="fb-post-header">
                <div class="fb-post-author">
                    <div class="fb-mini-avatar">DN</div>
                    <div>
                        <div class="fb-author-name">DaiNam Tech <span class="fb-verified">✓</span></div>
                        <div class="fb-post-sub">
                            ${p.is_sponsored ? `<span class="fb-sponsored-pill">Được tài trợ · Sponsored</span>` : `<span>Bài viết tự nhiên</span>`}
                            <span>·</span>
                            <span>${esc((p.published_at || "").slice(0, 16))}</span>
                        </div>
                    </div>
                </div>
                <span class="fb-status-pill ${getStatusClass(p.ad_delivery_state)}">${esc(p.ad_delivery_label)}</span>
            </div>

            ${p.policy_reject_reason ? `<div class="fb-alert-banner"><strong>Cảnh báo / Lý do từ chối:</strong> ${esc(p.policy_reject_reason)}${p.ai_fix_suggestion ? `<br><strong>Gợi ý AI:</strong> ${esc(p.ai_fix_suggestion)}` : ""}</div>` : ""}

            <div class="fb-post-body">${esc(p.body)}</div>

            <div class="fb-post-img-wrap">
                <img src="${esc(p.image_url)}" alt="${esc(p.headline)}" class="fb-post-img" loading="lazy">
            </div>

            <div class="fb-cta-bar">
                <div style="min-width:0;">
                    <div class="fb-cta-domain">localhost:3000 • ${esc(p.product_name || p.campaign_code)}</div>
                    <div class="fb-cta-headline">${esc(p.headline)}</div>
                </div>
                <div class="fb-cta-actions">
                    ${p.enable_lead_form ? `<button class="fb-cta-btn" onclick="openLeadModal(${p.id}, '${esc(p.headline)}')">${esc(p.cta_label)}</button>` : ""}
                    <button class="fb-cta-btn secondary" onclick="handleCtaClick(${p.id})">Xem Web :3000 ↗</button>
                </div>
            </div>

            ${p.is_sponsored ? `
            <div class="fb-metrics-strip">
                <div class="fb-metric-item"><span>Chi phí</span><strong>${fmtMoney(m.ad_spend)}</strong></div>
                <div class="fb-metric-item"><span>Hiển thị</span><strong>${fmtNum(m.impressions)}</strong></div>
                <div class="fb-metric-item"><span>Reach / Freq</span><strong>${fmtNum(m.reach)} / ${m.frequency}x</strong></div>
                <div class="fb-metric-item"><span>CTR / CPC</span><strong>${m.ctr}% / ${fmtMoney(m.cpc)}</strong></div>
                <div class="fb-metric-item"><span>Lead / CPL</span><strong>${m.leads_count} / ${fmtMoney(m.cpl)}</strong></div>
                <div class="fb-metric-item"><span>Đơn / ROAS</span><strong style="color:#059669;">${m.orders_count} / ${m.roas}x</strong></div>
            </div>` : ""}

            <div class="fb-react-summary">
                <span>${fmtNum(m.likes)} cảm xúc (Yêu thích: ${m.love_count || 0})</span>
                <span>${m.comments_count || 0} bình luận · ${m.shares_count || 0} lượt chia sẻ · ${m.link_clicks || 0} click</span>
            </div>

            <div class="fb-action-row">
                <button class="fb-act-btn" onclick="sendReaction(${p.id}, 'like')">Thích</button>
                <button class="fb-act-btn" onclick="sendReaction(${p.id}, 'love')">Yêu thích</button>
                <button class="fb-act-btn" onclick="focusComment(${p.id})">Bình luận</button>
                <button class="fb-act-btn" onclick="sendShare(${p.id})">Chia sẻ</button>
            </div>

            <div class="fb-comments">
                ${cmtsHtml}
                <form class="fb-cmt-form" onsubmit="submitComment(event, ${p.id})">
                    <input type="text" id="cmt-input-${p.id}" placeholder="Viết bình luận thật (đồng bộ ngay vào Hộp thư Odoo)...">
                    <button type="submit">Gửi</button>
                </form>
            </div>
        </article>`;
    }).join("");
}

async function sendInteract(payload) {
    const resp = await fetch("/mkt/fb_sim/interact", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!data.ok) {
        showToast(data.error || "Có lỗi xảy ra");
        return null;
    }
    showToast(data.message);
    appendLog(`#${payload.publication_id} [${payload.action}] ${data.message}`);
    if (data.rules_triggered > 0) {
        appendLog(`RULE TRIGGERED: ${(data.rule_logs || []).join(" | ")}`);
    }
    await fetchFeed(true);
    return data;
}

window.sendReaction = (pubId, reaction) => sendInteract({ publication_id: pubId, action: "reaction", reaction });
window.sendShare = (pubId) => sendInteract({ publication_id: pubId, action: "share" });
window.focusComment = (pubId) => document.getElementById(`cmt-input-${pubId}`)?.focus();

window.submitComment = async (ev, pubId) => {
    ev.preventDefault();
    const input = document.getElementById(`cmt-input-${pubId}`);
    const content = (input.value || "").trim();
    if (!content) return;
    input.value = "";
    await sendInteract({
        publication_id: pubId,
        action: "comment",
        author_name: "Khách hàng Facebook (Demo Live)",
        author_handle: "demo.fb@dainamtech.vn",
        content,
    });
};

window.handleCtaClick = async (pubId) => {
    const data = await sendInteract({ publication_id: pubId, action: "cta_click" });
    if (data && data.redirect_url) {
        window.open(data.redirect_url, "_blank", "noopener,noreferrer");
    }
};

window.openLeadModal = (pubId, headline) => {
    document.getElementById("leadPubId").value = pubId;
    document.getElementById("leadModalSub").textContent = `Bài #${pubId}: ${headline} — Dữ liệu đổ thẳng về CRM & Meta CAPI Lead.`;
    document.getElementById("leadModalBg").classList.add("open");
};

document.getElementById("leadCancelBtn").addEventListener("click", () => {
    document.getElementById("leadModalBg").classList.remove("open");
});

document.getElementById("leadForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const res = await sendInteract({
        publication_id: Number(document.getElementById("leadPubId").value),
        action: "lead_submit",
        name: document.getElementById("leadName").value.trim(),
        company: document.getElementById("leadCompany").value.trim(),
        email: document.getElementById("leadEmail").value.trim(),
        phone: document.getElementById("leadPhone").value.trim(),
        consent_marketing: document.getElementById("leadConsent").checked,
    });
    if (res) {
        document.getElementById("leadModalBg").classList.remove("open");
        document.getElementById("leadForm").reset();
    }
});

document.getElementById("simPostSelect").addEventListener("change", (ev) => {
    selectedSimPostId = Number(ev.target.value);
});

document.querySelectorAll("[data-sim]").forEach((btn) => {
    btn.addEventListener("click", async () => {
        const pubId = selectedSimPostId || Number(document.getElementById("simPostSelect").value);
        if (!pubId) return showToast("Chưa có bài viết để mô phỏng.");
        const action = btn.dataset.sim;
        const payload = { publication_id: pubId, action };
        if (btn.dataset.imps) payload.impressions = Number(btn.dataset.imps);
        const resp = await fetch("/mkt/fb_sim/simulate_traffic", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (data.ok) {
            showToast(data.log + (data.rules_triggered > 0 ? ` (Kích hoạt ${data.rules_triggered} Rule!)` : ""));
            appendLog(`#${pubId} [SIM:${action}] ${data.log}`);
            if (data.rules_triggered > 0) appendLog(`AUTO RULE: ${(data.rule_logs || []).join(" | ")}`);
            await fetchFeed(true);
        }
    });
});

document.querySelectorAll(".fb-filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
        document.querySelectorAll(".fb-filter-btn").forEach((x) => x.classList.remove("active"));
        btn.classList.add("active");
        currentFilter = btn.dataset.filter;
        renderFeed();
    });
});

document.getElementById("fbSearch").addEventListener("input", (ev) => {
    searchQuery = ev.target.value || "";
    renderFeed();
});
document.getElementById("btnRefreshNow").addEventListener("click", () => fetchFeed(false));

const FB_THEME_KEY = "dn_fb_sim_dark_v1";
const btnFbTheme = document.getElementById("btnFbTheme");
function applyFbTheme(isDark) {
    document.body.classList.toggle("fb-dark-mode", !!isDark);
    if (btnFbTheme) {
        btnFbTheme.setAttribute("aria-pressed", String(!!isDark));
        btnFbTheme.innerHTML = isDark
            ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>`
            : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`;
    }
}
try { applyFbTheme(localStorage.getItem(FB_THEME_KEY) === "1"); } catch {}
if (btnFbTheme) {
    btnFbTheme.addEventListener("click", () => {
        const next = !document.body.classList.contains("fb-dark-mode");
        applyFbTheme(next);
        try { localStorage.setItem(FB_THEME_KEY, next ? "1" : "0"); } catch {}
    });
}

fetchFeed(false);
setInterval(() => {
    if (document.visibilityState === "visible") fetchFeed(true);
}, 5000);
