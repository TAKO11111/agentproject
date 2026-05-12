/* ===================================================================
   智能健康助手 - 前端交互逻辑
   =================================================================== */

// ──────────────────────────────────────────
// 状态管理
// ──────────────────────────────────────────
const STATE = {
    userId: "web_user",
    currentConvId: null,
    conversations: [],
    isStreaming: false,
    abortController: null,
};

// ──────────────────────────────────────────
// DOM 引用
// ──────────────────────────────────────────
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const DOM = {
    sidebar: $("#sidebar"),
    sidebarToggle: $("#sidebarToggle"),
    conversationList: $("#conversationList"),
    emptyState: $("#emptyState"),
    chatArea: $("#chatArea"),
    chatHeader: $("#chatHeader"),
    currentConvTitle: $("#currentConvTitle"),
    messages: $("#messages"),
    chatInput: $("#chatInput"),
    sendBtn: $("#sendBtn"),
    newChatBtn: $("#newChatBtn"),
    newChatBtnSide: $("#newChatBtnSide"),
    uploadBtn: $("#uploadBtn"),
    uploadModal: $("#uploadModal"),
    closeModal: $("#closeModal"),
    uploadZone: $("#uploadZone"),
    fileInput: $("#fileInput"),
    selectFileBtn: $("#selectFileBtn"),
    uploadProgress: $("#uploadProgress"),
    progressFill: $("#progressFill"),
    progressText: $("#progressText"),
    uploadResult: $("#uploadResult"),
};

// ──────────────────────────────────────────
// 初始化
// ──────────────────────────────────────────
document.addEventListener("DOMContentLoaded", async () => {
    await loadConversations();
    setupEventListeners();
    // 不在此处调用 autoResizeTextarea，因为 chatArea 初始为 hidden 状态

    // 从 URL 参数中读取对话 ID
    const params = new URLSearchParams(window.location.search);
    const convId = params.get("conv");
    if (convId) {
        switchConversation(convId);
    }
});

// ──────────────────────────────────────────
// API 调用
// ──────────────────────────────────────────

async function apiGet(path) {
    const res = await fetch(path);
    if (!res.ok) throw new Error(`API 错误: ${res.status}`);
    return res.json();
}

async function apiPost(path, data) {
    const res = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams(data),
    });
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || `API 错误: ${res.status}`);
    }
    return res.json();
}

async function apiDelete(path) {
    const res = await fetch(path, { method: "DELETE" });
    if (!res.ok) throw new Error(`API 错误: ${res.status}`);
    return res.json();
}

// ──────────────────────────────────────────
// 对话管理
// ──────────────────────────────────────────

async function loadConversations() {
    try {
        const data = await apiGet(`/api/conversations?user_id=${STATE.userId}`);
        STATE.conversations = data.conversations || [];
        renderConversations();
    } catch (e) {
        console.error("加载对话列表失败:", e);
    }
}

function renderConversations() {
    const list = DOM.conversationList;
    if (STATE.conversations.length === 0) {
        list.innerHTML = `
            <div style="text-align:center;padding:32px 16px;color:var(--text-light);font-size:13px;">
                暂无对话，点击下方新建
            </div>
        `;
        return;
    }

    list.innerHTML = STATE.conversations
        .map(
            (c) => `
        <div class="conv-item ${c.id === STATE.currentConvId ? "active" : ""}" data-id="${c.id}">
            <span class="conv-icon">💬</span>
            <div class="conv-info">
                <div class="conv-title">${escapeHtml(c.title || "新对话")}</div>
                <div class="conv-time">${formatTime(c.updated_at || c.created_at)}</div>
            </div>
            <button class="conv-delete" data-id="${c.id}" title="删除对话">&times;</button>
        </div>
    `
        )
        .join("");
}

async function createNewConversation() {
    try {
        const data = await apiPost("/api/conversations", {
            user_id: STATE.userId,
            title: "新对话",
        });
        STATE.conversations.unshift(data.conversation);
        renderConversations();
        await switchConversation(data.conversation.id);
        return data.conversation;
    } catch (e) {
        showToast("创建对话失败: " + e.message, "error");
        return null;
    }
}

async function deleteConversation(convId) {
    if (!confirm("确定要删除这个对话吗？对话内容将被永久删除。")) return;

    try {
        await apiDelete(`/api/conversations/${convId}?user_id=${STATE.userId}`);
        STATE.conversations = STATE.conversations.filter((c) => c.id !== convId);
        renderConversations();

        if (STATE.currentConvId === convId) {
            STATE.currentConvId = null;
            showEmptyState();
        }
        showToast("对话已删除", "success");
    } catch (e) {
        showToast("删除失败: " + e.message, "error");
    }
}

async function switchConversation(convId) {
    STATE.currentConvId = convId;
    renderConversations();

    // 更新 URL
    const url = new URL(window.location);
    url.searchParams.set("conv", convId);
    window.history.replaceState({}, "", url);

    // 加载消息
    try {
        const data = await apiGet(
            `/api/conversations/${convId}/messages?user_id=${STATE.userId}`
        );
        const messages = data.messages || [];

        // 更新标题
        const conv = STATE.conversations.find((c) => c.id === convId);
        DOM.currentConvTitle.textContent = conv ? conv.title : "新对话";

        showChatArea();
        renderMessages(messages);
    } catch (e) {
        console.error("加载消息失败:", e);
        showEmptyState();
    }
}

// ──────────────────────────────────────────
// 消息渲染
// ──────────────────────────────────────────

function renderMessages(messages) {
    DOM.messages.innerHTML = "";
    if (messages.length === 0) {
        // 显示欢迎消息
        addWelcomeMessage();
        return;
    }

    messages.forEach((m) => {
        addMessageToUI("user", m.user);
        addMessageToUI("assistant", m.assistant);
    });

    scrollToBottom();
}

function addWelcomeMessage() {
    const welcomeText =
        "您好！我是您的智能健康助手 👋\n\n我可以为您提供以下帮助：\n\n💊 **医疗常识咨询** — 基于知识库回答常见健康问题\n📋 **健康报告生成** — 为您整理个人健康总结\n🏥 **就医导航** — 查找附近医院并规划路线\n🌤 **天气查询** — 了解天气对健康的影响\n📄 **文档上传** — 上传医疗文档丰富知识库\n\n请告诉我您需要什么帮助？";
    addMessageToUI("assistant", welcomeText);
}

function addMessageToUI(role, content) {
    const div = document.createElement("div");
    div.className = `message ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = role === "user" ? "👤" : "🤖";

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.innerHTML = markdownToHtml(content);

    div.appendChild(avatar);
    div.appendChild(bubble);
    DOM.messages.appendChild(div);
    scrollToBottom();
}

function addTypingIndicator() {
    const div = document.createElement("div");
    div.className = "message assistant";
    div.id = "typingIndicator";

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = "🤖";

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.innerHTML = `<div class="typing-indicator"><span></span><span></span><span></span></div>`;

    div.appendChild(avatar);
    div.appendChild(bubble);
    DOM.messages.appendChild(div);
    scrollToBottom();
}

function removeTypingIndicator() {
    const indicator = document.getElementById("typingIndicator");
    if (indicator) indicator.remove();
}

function updateAssistantMessage(content) {
    let lastMsg = DOM.messages.querySelector(".message.assistant:last-child .bubble");
    if (!lastMsg || lastMsg.closest(".message")?.id === "typingIndicator") {
        // 如果是打字指示器，先移除它再加新消息
        removeTypingIndicator();
        addMessageToUI("assistant", "");
        lastMsg = DOM.messages.querySelector(".message.assistant:last-child .bubble");
    }
    if (lastMsg) {
        lastMsg.innerHTML = markdownToHtml(content);
        scrollToBottom();
    }
}

function scrollToBottom() {
    setTimeout(() => {
        DOM.messages.scrollTop = DOM.messages.scrollHeight;
    }, 50);
}

// ──────────────────────────────────────────
// 发送消息
// ──────────────────────────────────────────

async function sendMessage() {
    const text = DOM.chatInput.value.trim();
    if (!text || STATE.isStreaming) return;

    // 确保有当前对话
    if (!STATE.currentConvId) {
        await createNewConversation();
        if (!STATE.currentConvId) return;
    }

    // 清空输入
    DOM.chatInput.value = "";
    autoResizeTextarea();

    // 显示用户消息
    addMessageToUI("user", text);

    // 显示打字指示器
    addTypingIndicator();

    STATE.isStreaming = true;
    DOM.sendBtn.disabled = true;

    STATE.abortController = new AbortController();

    try {
        const formData = new URLSearchParams();
        formData.append("query", text);
        formData.append("user_id", STATE.userId);

        const response = await fetch(
            `/api/chat/${STATE.currentConvId}`,
            {
                method: "POST",
                headers: { "Content-Type": "application/x-www-form-urlencoded" },
                body: formData,
                signal: STATE.abortController.signal,
            }
        );

        if (!response.ok) {
            throw new Error(`服务器错误: ${response.status}`);
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let fullContent = "";
        let buffer = "";

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split("\n");
            buffer = lines.pop() || ""; // 保留未完成行

            for (const line of lines) {
                if (line.startsWith("data: ")) {
                    try {
                        const data = JSON.parse(line.slice(6));
                        if (data.type === "chunk") {
                            fullContent += data.content;
                            updateAssistantMessage(fullContent);
                        } else if (data.type === "done") {
                            fullContent = data.content;
                            updateAssistantMessage(fullContent);
                        } else if (data.type === "error") {
                            throw new Error(data.content);
                        }
                    } catch (e) {
                        if (e.message !== "Unexpected end of JSON input") {
                            console.error("SSE 解析错误:", e, line);
                        }
                    }
                }
            }
        }

        // 刷新对话列表（标题可能已更新）
        await loadConversations();
    } catch (e) {
        if (e.name === "AbortError") {
            showToast("发送已取消", "info");
        } else {
            removeTypingIndicator();
            addMessageToUI("assistant", `❌ 抱歉，发生了错误：${e.message}`);
            showToast("发送失败: " + e.message, "error");
        }
    } finally {
        STATE.isStreaming = false;
        DOM.sendBtn.disabled = false;
        STATE.abortController = null;
    }
}

// ──────────────────────────────────────────
// 文件上传
// ──────────────────────────────────────────

async function uploadFile(file) {
    if (!file) return;

    // 验证文件类型
    const ext = "." + file.name.split(".").pop().toLowerCase();
    if (![".txt", ".pdf"].includes(ext)) {
        showUploadResult(`不支持的文件格式 "${ext}"，仅支持 .txt 和 .pdf`, false);
        resetFileInput();
        return;
    }

    // 验证文件大小 (最大 20MB)
    if (file.size > 20 * 1024 * 1024) {
        showUploadResult("文件大小超过限制（最大 20MB）", false);
        resetFileInput();
        return;
    }

    // 显示进度
    DOM.uploadZone.classList.add("hidden");
    DOM.uploadResult.classList.add("hidden");
    DOM.uploadResult.className = "upload-result hidden";
    DOM.uploadProgress.classList.remove("hidden");
    DOM.progressFill.style.width = "0%";
    DOM.progressText.textContent = "正在上传...";

    let progressInterval = null;
    try {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("user_id", STATE.userId);

        // 模拟进度
        let progress = 0;
        progressInterval = setInterval(() => {
            progress = Math.min(progress + Math.random() * 15, 80);
            DOM.progressFill.style.width = progress + "%";
        }, 400);

        const res = await fetch("/api/knowledge/upload", {
            method: "POST",
            body: formData,
        });

        if (progressInterval) clearInterval(progressInterval);

        if (!res.ok) {
            let errMsg = res.statusText;
            try {
                const errData = await res.json();
                errMsg = errData.detail || errMsg;
            } catch (_) {}
            throw new Error(errMsg);
        }

        const data = await res.json();
        DOM.progressFill.style.width = "100%";
        DOM.progressText.textContent = "✅ 处理完成!";

        setTimeout(() => {
            DOM.uploadProgress.classList.add("hidden");
            showUploadResult(data.message || "文件上传成功！", true);
        }, 600);
    } catch (e) {
        if (progressInterval) clearInterval(progressInterval);
        DOM.uploadProgress.classList.add("hidden");
        showUploadResult("❌ " + e.message, false);
    } finally {
        resetFileInput();
    }
}

function resetFileInput() {
    // 重置文件输入框，允许重复选择同一文件
    DOM.fileInput.value = "";
}

// ──────────────────────────────────────────
// UI 辅助函数
// ──────────────────────────────────────────

function showEmptyState() {
    DOM.emptyState.classList.remove("hidden");
    DOM.chatArea.classList.add("hidden");
}

function showChatArea() {
    DOM.emptyState.classList.add("hidden");
    DOM.chatArea.classList.remove("hidden");
    // 重置输入框高度（确保从 hidden 状态切换后可用）
    DOM.chatInput.style.height = "";
    DOM.chatInput.style.height = "auto";
    setTimeout(() => {
        DOM.chatInput.style.height = Math.min(DOM.chatInput.scrollHeight || 24, 200) + "px";
        DOM.chatInput.focus();
    }, 50);
}

function showUploadResult(message, success) {
    DOM.uploadResult.classList.remove("hidden");
    DOM.uploadResult.className = `upload-result ${success ? "success" : "error"}`;
    DOM.uploadResult.textContent = message;
    DOM.uploadZone.classList.remove("hidden");
}

function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.style.cssText = `
        position: fixed;
        bottom: 24px;
        left: 50%;
        transform: translateX(-50%);
        padding: 10px 24px;
        border-radius: 8px;
        font-size: 13px;
        font-weight: 500;
        z-index: 300;
        background: ${
            type === "error"
                ? "#fef2f2;color:#dc2626;border:1px solid #fecaca"
                : type === "success"
                ? "#f0fdf4;color:#16a34a;border:1px solid #bbf7d0"
                : "#f0f4ff;color:#4f6ef7;border:1px solid #c7d2fe"
        };
        box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        animation: fadeIn 0.3s ease;
        max-width: 90vw;
    `;
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = "0";
        toast.style.transition = "opacity 0.3s";
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

function formatTime(isoStr) {
    if (!isoStr) return "";
    const date = new Date(isoStr);
    const now = new Date();
    const diff = now - date;

    if (diff < 60000) return "刚刚";
    if (diff < 3600000) return `${Math.floor(diff / 60000)} 分钟前`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)} 小时前`;

    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    const hours = String(date.getHours()).padStart(2, "0");
    const minutes = String(date.getMinutes()).padStart(2, "0");
    return `${month}-${day} ${hours}:${minutes}`;
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

function markdownToHtml(text) {
    if (!text) return "";

    // 转义 HTML
    let html = escapeHtml(text);

    // 代码块
    html = html.replace(/```(\w*)\n([\s\S]*?)```/g, "<pre><code>$2</code></pre>");

    // 行内代码
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");

    // 加粗
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");

    // 斜体
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");

    // 换行
    html = html.replace(/\n/g, "<br>");

    return html;
}

function autoResizeTextarea() {
    // 只在文本框可见时调整高度，避免 display:none 时计算出错
    if (DOM.chatArea.classList.contains("hidden")) return;
    DOM.chatInput.style.height = "auto";
    const newHeight = Math.min(DOM.chatInput.scrollHeight, 200);
    DOM.chatInput.style.height = Math.max(newHeight, 24) + "px";
}

// ──────────────────────────────────────────
// 事件监听
// ──────────────────────────────────────────

function setupEventListeners() {
    // 侧栏切换
    DOM.sidebarToggle.addEventListener("click", () => {
        DOM.sidebar.classList.toggle("collapsed");
    });

    // 新建对话
    DOM.newChatBtn.addEventListener("click", createNewConversation);
    DOM.newChatBtnSide.addEventListener("click", createNewConversation);

    // 空状态开始按钮
    const startChatBtn = document.getElementById("startChatBtn");
    if (startChatBtn) {
        startChatBtn.addEventListener("click", createNewConversation);
    }

    // 发送消息
    DOM.sendBtn.addEventListener("click", sendMessage);

    DOM.chatInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    DOM.chatInput.addEventListener("input", autoResizeTextarea);

    // 对话列表事件代理
    DOM.conversationList.addEventListener("click", (e) => {
        const deleteBtn = e.target.closest(".conv-delete");
        if (deleteBtn) {
            e.stopPropagation();
            deleteConversation(deleteBtn.dataset.id);
            return;
        }

        const item = e.target.closest(".conv-item");
        if (item) {
            switchConversation(item.dataset.id);
        }
    });

    // 文件上传模态框
    DOM.uploadBtn.addEventListener("click", () => {
        DOM.uploadModal.classList.remove("hidden");
        DOM.uploadZone.classList.remove("hidden");
        DOM.uploadProgress.classList.add("hidden");
        DOM.uploadResult.classList.add("hidden");
    });

    DOM.closeModal.addEventListener("click", () => {
        DOM.uploadModal.classList.add("hidden");
    });

    DOM.uploadModal.addEventListener("click", (e) => {
        if (e.target === DOM.uploadModal) {
            DOM.uploadModal.classList.add("hidden");
        }
    });

    // 文件选择：只有点击"选择文件"按钮才打开文件对话框
    DOM.selectFileBtn.addEventListener("click", (e) => {
        e.stopPropagation();  // 阻止冒泡到 uploadZone
        DOM.fileInput.click();
    });

    // 点击上传区域其他位置不做任何事（避免干扰）
    DOM.uploadZone.addEventListener("click", (e) => {
        // 如果点击的是上传区域背景（不是按钮），不做操作
        if (e.target === DOM.uploadZone || e.target.closest(".upload-zone") === DOM.uploadZone) {
            // 仅用于拖拽提示，点击不触发文件选择
        }
    });

    DOM.fileInput.addEventListener("change", (e) => {
        if (e.target.files.length > 0) {
            uploadFile(e.target.files[0]);
        }
    });

    // 拖拽上传
    DOM.uploadZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        DOM.uploadZone.classList.add("dragover");
    });

    DOM.uploadZone.addEventListener("dragleave", () => {
        DOM.uploadZone.classList.remove("dragover");
    });

    DOM.uploadZone.addEventListener("drop", (e) => {
        e.preventDefault();
        DOM.uploadZone.classList.remove("dragover");
        if (e.dataTransfer.files.length > 0) {
            uploadFile(e.dataTransfer.files[0]);
        }
    });

    // 键盘快捷键
    document.addEventListener("keydown", (e) => {
        // Ctrl+Enter 发送（不管焦点在哪）
        if (e.ctrlKey && e.key === "Enter") {
            e.preventDefault();
            sendMessage();
        }
        // Escape 关闭模态框
        if (e.key === "Escape") {
            DOM.uploadModal.classList.add("hidden");
        }
    });
}
