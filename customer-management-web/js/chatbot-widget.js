/**
 * DaiNam Tech AI Customer Support Chatbot Widget
 * Connects to Odoo 20 Chatbot Support Zero-Trust API (/chatbot/api/chat/v2)
 * Includes per-message Helpful/Unhelpful feedback (F9) & 1-5 star conversation rating.
 */

const CHAT_SVG = {
    bot: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/></svg>',
    user: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    chat: '<svg class="chat-icon" width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    close: '<svg class="close-icon" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
    send: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>',
    thumbUp: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/></svg>',
    thumbDown: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>',
    star: '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.5"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>'
};

class ChatbotWidget {
    constructor(config = {}) {
        this.config = {
            apiUrl: config.apiUrl || '',
            sessionId: this.generateSessionId(),
            partnerId: config.partnerId || null,
            autoOpen: config.autoOpen || false,
            ...config
        };

        this.isOpen = false;
        this.conversationId = null;
        this.isTyping = false;
        this.ratedStars = 0;

        this.init();
    }

    generateSessionId() {
        return 'session_' + Date.now() + '_' + Math.random().toString(36).slice(2, 11);
    }

    init() {
        this.createWidget();
        this.attachEventListeners();
        this.loadWelcomeMessage();

        if (this.config.autoOpen) {
            setTimeout(() => this.toggleChat(), 1000);
        }
    }

    createWidget() {
        const widgetHTML = `
            <div class="chatbot-widget">
                <button class="chatbot-button" id="chatbot-toggle" aria-label="Mở trợ lý hỗ trợ">
                    ${CHAT_SVG.chat}
                    ${CHAT_SVG.close}
                </button>
                <div class="chatbot-window" id="chatbot-window">
                    <div class="chatbot-header">
                        <div class="chatbot-avatar">${CHAT_SVG.bot}</div>
                        <div class="chatbot-header-text">
                            <h3>Trợ lý DaiNam Tech</h3>
                            <p><span class="chatbot-online-dot"></span>Sẵn sàng hỗ trợ 24/7</p>
                        </div>
                    </div>
                    <div class="chatbot-messages" id="chatbot-messages"></div>
                    <div class="chatbot-rate-bar" id="chatbot-rate-bar" style="display:none;">
                        <span class="chatbot-rate-label" id="chatbot-rate-label">Đánh giá hỗ trợ:</span>
                        <div class="chatbot-stars" id="chatbot-stars">
                            ${[1, 2, 3, 4, 5].map(n => `<button type="button" class="chatbot-star-btn" data-star="${n}" aria-label="Đánh giá ${n} sao">${CHAT_SVG.star}</button>`).join('')}
                        </div>
                    </div>
                    <div class="chatbot-input">
                        <input
                            type="text"
                            id="chatbot-input"
                            placeholder="Nhập câu hỏi về sản phẩm, đơn hàng..."
                            autocomplete="off"
                        />
                        <button class="chatbot-send-btn" id="chatbot-send" aria-label="Gửi tin nhắn">
                            ${CHAT_SVG.send}
                        </button>
                    </div>
                </div>
            </div>
        `;
        document.body.insertAdjacentHTML('beforeend', widgetHTML);
    }

    attachEventListeners() {
        const toggleBtn = document.getElementById('chatbot-toggle');
        const sendBtn = document.getElementById('chatbot-send');
        const input = document.getElementById('chatbot-input');
        const starsWrap = document.getElementById('chatbot-stars');

        toggleBtn.addEventListener('click', () => this.toggleChat());
        sendBtn.addEventListener('click', () => this.sendMessage());
        input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.sendMessage();
        });
        if (starsWrap) {
            starsWrap.addEventListener('click', (e) => {
                const btn = e.target.closest('.chatbot-star-btn');
                if (btn) this.rateConversation(Number(btn.dataset.star));
            });
        }
    }

    toggleChat() {
        this.isOpen = !this.isOpen;
        const win = document.getElementById('chatbot-window');
        const button = document.getElementById('chatbot-toggle');

        if (this.isOpen) {
            win.classList.add('active');
            button.classList.add('active');
            document.getElementById('chatbot-input').focus();
        } else {
            win.classList.remove('active');
            button.classList.remove('active');
        }
    }

    async loadWelcomeMessage() {
        try {
            const response = await this.apiCall('/chatbot/api/welcome', {});
            if (response && response.success) {
                this.addMessage(response.message, 'bot', null);
                return;
            }
        } catch (error) {
            console.error('Failed to load welcome message:', error);
        }
        this.addMessage('Xin chào! Tôi là trợ lý hỗ trợ khách hàng DaiNam Tech. Tôi có thể tư vấn sản phẩm, báo giá hoặc tra cứu đơn hàng của bạn.', 'bot', null);
    }

    async sendMessage() {
        const input = document.getElementById('chatbot-input');
        const message = input.value.trim();

        if (!message || this.isTyping) return;

        this.addMessage(message, 'user', null);
        input.value = '';
        this.showTyping();

        try {
            const response = await this.apiCall('/chatbot/api/chat/v2', {
                message: message,
                session_id: this.config.sessionId,
                partner_id: this.config.partnerId
            });

            this.hideTyping();

            if (response && response.success) {
                this.conversationId = response.conversation_id;
                this.addMessage(response.response, 'bot', response.message_id || null);
                const rateBar = document.getElementById('chatbot-rate-bar');
                if (rateBar && this.conversationId) {
                    rateBar.style.display = 'flex';
                }
            } else {
                this.addMessage('Xin lỗi, đã có lỗi xảy ra. Vui lòng thử lại.', 'bot', null);
            }
        } catch (error) {
            this.hideTyping();
            console.error('Chat error:', error);
            this.addMessage('Không thể kết nối đến máy chủ. Vui lòng thử lại sau.', 'bot', null);
        }
    }

    async rateMessage(messageId, rating, btnEl) {
        if (!messageId) return;
        const wrap = btnEl.closest('.msg-rate-actions');
        try {
            const res = await this.apiCall('/chatbot/api/rate-message', {
                message_id: messageId,
                rating: rating,
                session_id: this.config.sessionId
            });
            if (res && res.success && wrap) {
                wrap.querySelectorAll('button').forEach(b => b.classList.remove('active'));
                btnEl.classList.add('active');
                const note = wrap.querySelector('.msg-rate-thanks');
                if (note) note.textContent = rating === 'up' ? 'Cảm ơn phản hồi!' : 'Đã ghi nhận để cải thiện.';
            }
        } catch (e) {}
    }

    async rateConversation(stars) {
        if (!this.conversationId || stars < 1 || stars > 5) return;
        try {
            const res = await this.apiCall('/chatbot/api/rate', {
                conversation_id: this.conversationId,
                rating: String(stars),
                session_id: this.config.sessionId
            });
            if (res && res.success) {
                this.ratedStars = stars;
                document.querySelectorAll('#chatbot-stars .chatbot-star-btn').forEach(b => {
                    b.classList.toggle('filled', Number(b.dataset.star) <= stars);
                });
                const lbl = document.getElementById('chatbot-rate-label');
                if (lbl) lbl.textContent = `Cảm ơn bạn đã đánh giá ${stars}/5 sao!`;
            }
        } catch (e) {}
    }

    formatChatbotMarkdown(text) {
        const esc = (typeof escapeHtml === 'function' ? escapeHtml(text) : String(text || '')
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'));
        const inline = (s) => s
            .replace(/`([^`\n]+)`/g, '<code>$1</code>')
            .replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>')
            .replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>');

        const lines = esc.replace(/\r\n/g, '\n').split('\n');
        const out = [];
        let listType = null;
        let inTable = false;
        let inQuote = false;
        const closeList = () => { if (listType) { out.push(`</${listType}>`); listType = null; } };
        const closeTable = () => { if (inTable) { out.push('</tbody></table></div>'); inTable = false; } };
        const closeQuote = () => { if (inQuote) { out.push('</blockquote>'); inQuote = false; } };

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i].trim();
            if (line.startsWith('|') && line.endsWith('|') && line.length > 2) {
                closeList(); closeQuote();
                const rawCells = line.slice(1, -1).split('|').map(c => c.trim());
                if (rawCells.every(c => /^[-:\s]+$/.test(c))) continue;
                const cells = rawCells.map(inline);
                if (!inTable) {
                    out.push('<div class="cb-table-wrap"><table><thead><tr>' + cells.map(c => `<th>${c}</th>`).join('') + '</tr></thead><tbody>');
                    inTable = true;
                } else {
                    out.push('<tr>' + cells.map(c => `<td>${c}</td>`).join('') + '</tr>');
                }
                continue;
            }
            closeTable();

            if (/^&gt;\s?/.test(line)) {
                closeList();
                if (!inQuote) { out.push('<blockquote class="cb-callout">'); inQuote = true; }
                out.push(`<p>${inline(line.replace(/^&gt;\s?/, ''))}</p>`);
                continue;
            }
            closeQuote();

            const hMatch = line.match(/^#{1,4}\s+(.+)$/);
            if (hMatch) {
                closeList();
                out.push(`<h4 class="cb-h">${inline(hMatch[1])}</h4>`);
                continue;
            }

            const ulMatch = line.match(/^[-*•✓]\s+(.+)$/);
            if (ulMatch) {
                if (listType !== 'ul') { closeList(); out.push('<ul>'); listType = 'ul'; }
                out.push(`<li>${inline(ulMatch[1])}</li>`);
                continue;
            }

            const olMatch = line.match(/^\d+[.)]\s+(.+)$/);
            if (olMatch) {
                if (listType !== 'ol') { closeList(); out.push('<ol>'); listType = 'ol'; }
                out.push(`<li>${inline(olMatch[1])}</li>`);
                continue;
            }

            if (line === '') {
                closeList();
                continue;
            }

            closeList();
            out.push(`<p class="cb-p">${inline(line)}</p>`);
        }
        closeTable(); closeQuote(); closeList();
        return out.join('');
    }

    addMessage(text, type = 'bot', messageId = null) {
        const messagesContainer = document.getElementById('chatbot-messages');
        const time = new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
        const renderedBody = type === 'bot'
            ? `<div class="cb-md">${this.formatChatbotMarkdown(text)}</div>`
            : (typeof escapeHtml === 'function' ? escapeHtml(text) : String(text || '')
                .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')).replace(/\n/g, '<br>');

        const rateHtml = (type === 'bot' && messageId)
            ? `<div class="msg-rate-actions" data-msg-id="${Number(messageId)}">
                   <button type="button" class="msg-rate-btn" title="Hữu ích" onclick="window.chatbot.rateMessage(${Number(messageId)}, 'up', this)">${CHAT_SVG.thumbUp}</button>
                   <button type="button" class="msg-rate-btn" title="Chưa chính xác" onclick="window.chatbot.rateMessage(${Number(messageId)}, 'down', this)">${CHAT_SVG.thumbDown}</button>
                   <span class="msg-rate-thanks"></span>
               </div>`
            : '';

        const messageHTML = `
            <div class="chatbot-message ${type === 'user' ? 'user' : 'bot'}">
                <div class="message-avatar">${type === 'bot' ? CHAT_SVG.bot : CHAT_SVG.user}</div>
                <div class="message-content">
                    ${renderedBody}
                    <div class="message-foot">
                        <span class="message-time">${time}</span>
                        ${rateHtml}
                    </div>
                </div>
            </div>
        `;

        messagesContainer.insertAdjacentHTML('beforeend', messageHTML);
        this.scrollToBottom();
    }

    showTyping() {
        this.isTyping = true;
        const messagesContainer = document.getElementById('chatbot-messages');
        const typingHTML = `
            <div class="chatbot-message bot" id="typing-indicator">
                <div class="message-avatar">${CHAT_SVG.bot}</div>
                <div class="typing-indicator active">
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                </div>
            </div>
        `;
        messagesContainer.insertAdjacentHTML('beforeend', typingHTML);
        this.scrollToBottom();
    }

    hideTyping() {
        this.isTyping = false;
        const indicator = document.getElementById('typing-indicator');
        if (indicator) indicator.remove();
    }

    scrollToBottom() {
        const messagesContainer = document.getElementById('chatbot-messages');
        if (messagesContainer) {
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }
    }

    async apiCall(endpoint, data) {
        const url = `${this.config.apiUrl}${endpoint}`;
        const headers = { 'Content-Type': 'application/json' };
        const token = localStorage.getItem('customer_token');
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const response = await fetch(url, {
            method: 'POST',
            headers,
            body: JSON.stringify({
                jsonrpc: '2.0',
                method: 'call',
                params: data,
                id: Date.now()
            })
        });

        const result = await response.json();
        return result.result || result;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.chatbot = new ChatbotWidget({
        apiUrl: '',
        autoOpen: false
    });
});
