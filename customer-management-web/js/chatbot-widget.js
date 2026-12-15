/**
 * DaiNam Tech AI Customer Support Chatbot Widget
 * Connects to Odoo 20 Chatbot Support Zero-Trust API (/chatbot/api/chat/v2)
 */

const CHAT_SVG = {
    bot: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/></svg>',
    user: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    chat: '<svg class="chat-icon" width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    close: '<svg class="close-icon" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
    send: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>'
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

        toggleBtn.addEventListener('click', () => this.toggleChat());
        sendBtn.addEventListener('click', () => this.sendMessage());
        input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.sendMessage();
        });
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
                this.addMessage(response.message, 'bot');
                return;
            }
        } catch (error) {
            console.error('Failed to load welcome message:', error);
        }
        this.addMessage('Xin chào! Tôi là trợ lý hỗ trợ khách hàng DaiNam Tech. Tôi có thể tư vấn sản phẩm, báo giá hoặc tra cứu đơn hàng của bạn.', 'bot');
    }

    async sendMessage() {
        const input = document.getElementById('chatbot-input');
        const message = input.value.trim();

        if (!message || this.isTyping) return;

        this.addMessage(message, 'user');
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
                this.addMessage(response.response, 'bot');
            } else {
                this.addMessage('Xin lỗi, đã có lỗi xảy ra. Vui lòng thử lại.', 'bot');
            }
        } catch (error) {
            this.hideTyping();
            console.error('Chat error:', error);
            this.addMessage('Không thể kết nối đến máy chủ. Vui lòng thử lại sau.', 'bot');
        }
    }

    addMessage(text, type = 'bot') {
        const messagesContainer = document.getElementById('chatbot-messages');
        const time = new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
        const safeText = (typeof escapeHtml === 'function' ? escapeHtml(text) : String(text || '')
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'))
            .replace(/\n/g, '<br>');

        const messageHTML = `
            <div class="chatbot-message ${type === 'user' ? 'user' : 'bot'}">
                <div class="message-avatar">${type === 'bot' ? CHAT_SVG.bot : CHAT_SVG.user}</div>
                <div class="message-content">
                    ${safeText}
                    <div class="message-time">${time}</div>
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
