const state = {
  user: null,
  authMode: "login",
  maxQueryLength: 600,
  conversations: [],
  activeConversationId: null,
  messages: [],
  isSending: false,
};

const els = {
  authView: document.getElementById("auth-view"),
  appView: document.getElementById("app-view"),
  authTabs: document.querySelectorAll(".auth-tab"),
  authForm: document.getElementById("auth-form"),
  authUsername: document.getElementById("auth-username"),
  authPassword: document.getElementById("auth-password"),
  authError: document.getElementById("auth-error"),
  authSubmit: document.getElementById("auth-submit"),

  sidebar: document.getElementById("sidebar"),
  sidebarBackdrop: document.getElementById("sidebar-backdrop"),
  openSidebarBtn: document.getElementById("open-sidebar-btn"),
  closeSidebarBtn: document.getElementById("close-sidebar-btn"),

  newChatBtn: document.getElementById("new-chat-btn"),
  conversationList: document.getElementById("conversation-list"),
  userAvatar: document.getElementById("user-avatar"),
  userName: document.getElementById("user-name"),
  logoutBtn: document.getElementById("logout-btn"),

  activeConvTitle: document.getElementById("active-conv-title"),
  messagesContainer: document.getElementById("messages-container"),
  emptyState: document.getElementById("empty-state"),
  messageList: document.getElementById("message-list"),

  chatForm: document.getElementById("chat-form"),
  questionInput: document.getElementById("question-input"),
  charCounter: document.getElementById("char-counter"),
  sendBtn: document.getElementById("send-btn"),
};

async function api(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || "Đã có lỗi xảy ra.");
    err.status = res.status;
    throw err;
  }
  return data;
}

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatMessageHtml(rawText) {
  const escaped = escapeHtml(rawText);
  const lines = escaped.split(/\r?\n/);
  const blocks = [];
  let listItems = [];

  const flushList = () => {
    if (listItems.length > 0) {
      blocks.push(`<ul>${listItems.join("")}</ul>`);
      listItems = [];
    }
  };

  const applyInline = (s) =>
    s
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\[Nguồn\s*(\d+)\]/gi, '<span class="citation-tag">Nguồn $1</span>');

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      flushList();
      continue;
    }
    const bulletMatch = trimmed.match(/^[-•*]\s+(.+)$/);
    if (bulletMatch) {
      listItems.push(`<li>${applyInline(bulletMatch[1])}</li>`);
    } else {
      flushList();
      blocks.push(`<p>${applyInline(trimmed)}</p>`);
    }
  }
  flushList();

  return blocks.join("") || `<p>${applyInline(escaped)}</p>`;
}

function toggleSidebar(open) {
  if (open) {
    els.sidebar.classList.add("open");
    els.sidebarBackdrop.classList.remove("hidden");
  } else {
    els.sidebar.classList.remove("open");
    els.sidebarBackdrop.classList.add("hidden");
  }
}

function showAuth() {
  els.appView.classList.add("hidden");
  els.authView.classList.remove("hidden");
  els.authError.classList.add("hidden");
}

function showApp() {
  els.authView.classList.add("hidden");
  els.appView.classList.remove("hidden");
  const username = state.user?.username || "Người dùng";
  els.userName.textContent = username;
  els.userAvatar.textContent = username.charAt(0).toUpperCase();
  updateCharCounter();
}

function setAuthMode(mode) {
  state.authMode = mode;
  els.authTabs.forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.mode === mode);
  });
  els.authSubmit.textContent = mode === "login" ? "Đăng nhập" : "Tạo tài khoản";
  els.authPassword.autocomplete = mode === "login" ? "current-password" : "new-password";
  els.authError.classList.add("hidden");
}

function renderConversations() {
  els.conversationList.innerHTML = "";
  if (state.conversations.length === 0) {
    els.conversationList.innerHTML =
      '<div class="conv-empty">Chưa có cuộc trò chuyện nào. Nhấn "Cuộc trò chuyện mới" để bắt đầu.</div>';
    return;
  }

  for (const conv of state.conversations) {
    const item = document.createElement("div");
    item.className = `conv-item${conv.id === state.activeConversationId ? " active" : ""}`;

    const titleBtn = document.createElement("button");
    titleBtn.type = "button";
    titleBtn.className = "conv-title-btn";
    titleBtn.textContent = conv.title || "Cuộc trò chuyện mới";
    titleBtn.title = conv.title || "Cuộc trò chuyện mới";
    titleBtn.addEventListener("click", () => selectConversation(conv.id));

    const actions = document.createElement("div");
    actions.className = "conv-actions";

    const renameBtn = document.createElement("button");
    renameBtn.type = "button";
    renameBtn.className = "conv-action-btn";
    renameBtn.title = "Đổi tên";
    renameBtn.innerHTML =
      '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>';
    renameBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      renameConversation(conv);
    });

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "conv-action-btn delete";
    deleteBtn.title = "Xóa";
    deleteBtn.innerHTML =
      '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>';
    deleteBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      removeConversation(conv);
    });

    actions.append(renameBtn, deleteBtn);
    item.append(titleBtn, actions);
    els.conversationList.appendChild(item);
  }
}

function renderSources(sources) {
  if (!sources || sources.length === 0) return null;

  const box = document.createElement("div");
  box.className = "sources-box";

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "sources-toggle";
  toggle.innerHTML = `
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
    </svg>
    <span>Căn cứ pháp lý (${sources.length} nguồn)</span>
  `;

  const list = document.createElement("div");
  list.className = "sources-list hidden";

  for (const src of sources) {
    const card = document.createElement("div");
    card.className = "source-card";

    const docLabel = [
      src.document_type,
      src.document_number || src.document_code,
      src.document_title,
    ]
      .filter(Boolean)
      .join(" · ");

    const scorePct =
      src.score !== null && src.score !== undefined
        ? `${Math.round(src.score * 100)}% phù hợp`
        : "";

    card.innerHTML = `
      <div class="source-head">
        <span class="source-name">[Nguồn ${src.rank}] ${escapeHtml(docLabel || "Văn bản pháp luật")}</span>
        ${scorePct ? `<span class="source-score">${scorePct}</span>` : ""}
      </div>
      <div class="source-excerpt">${escapeHtml(src.content || "")}</div>
    `;
    list.appendChild(card);
  }

  toggle.addEventListener("click", () => {
    list.classList.toggle("hidden");
  });

  box.append(toggle, list);
  return box;
}

function renderMessages() {
  const activeConv = state.conversations.find((c) => c.id === state.activeConversationId);
  els.activeConvTitle.textContent = activeConv?.title || "Cuộc trò chuyện mới";

  els.messageList.innerHTML = "";
  const hasMessages = state.messages.length > 0 || state.isSending;
  els.emptyState.classList.toggle("hidden", hasMessages);

  for (const msg of state.messages) {
    const row = document.createElement("div");
    row.className = `msg-row ${msg.role}`;

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";

    if (msg.role === "assistant") {
      const label = document.createElement("div");
      label.className = "msg-role-label";
      label.textContent = "Chuyên viên tư vấn";
      bubble.appendChild(label);
    }

    const content = document.createElement("div");
    content.className = "msg-content";
    content.innerHTML = formatMessageHtml(msg.content);
    bubble.appendChild(content);

    if (msg.role === "assistant" && msg.sources?.length) {
      const sourcesEl = renderSources(msg.sources);
      if (sourcesEl) bubble.appendChild(sourcesEl);
    }

    row.appendChild(bubble);
    els.messageList.appendChild(row);
  }

  if (state.isSending) {
    const loadingRow = document.createElement("div");
    loadingRow.className = "msg-row assistant";
    loadingRow.innerHTML = `
      <div class="msg-bubble">
        <div class="loading-bubble">
          <span class="pulse-dots"><span></span><span></span><span></span></span>
          <span>Đang tra cứu văn bản pháp luật...</span>
        </div>
      </div>
    `;
    els.messageList.appendChild(loadingRow);
  }

  els.messagesContainer.scrollTop = els.messagesContainer.scrollHeight;
}

async function loadConversations(preserveActive = true) {
  const data = await api("/api/conversations");
  state.conversations = data.conversations || [];

  if (!preserveActive || !state.conversations.some((c) => c.id === state.activeConversationId)) {
    state.activeConversationId = state.conversations[0]?.id || null;
  }

  renderConversations();
  if (state.activeConversationId) {
    await selectConversation(state.activeConversationId, false);
  } else {
    state.messages = [];
    renderMessages();
  }
}

async function selectConversation(convId, closeMobile = true) {
  state.activeConversationId = convId;
  renderConversations();
  if (closeMobile) toggleSidebar(false);

  const data = await api(`/api/conversations/${convId}/messages`);
  state.messages = data.messages || [];
  renderMessages();
}

async function createNewConversation() {
  const data = await api("/api/conversations", {
    method: "POST",
    body: JSON.stringify({ title: "Cuộc trò chuyện mới" }),
  });
  const conv = data.conversation;
  state.conversations.unshift(conv);
  state.activeConversationId = conv.id;
  state.messages = [];
  renderConversations();
  renderMessages();
  toggleSidebar(false);
  els.questionInput.focus();
  return conv;
}

async function renameConversation(conv) {
  const nextTitle = window.prompt("Nhập tên mới cho cuộc trò chuyện:", conv.title);
  if (!nextTitle || !nextTitle.trim()) return;
  const data = await api(`/api/conversations/${conv.id}`, {
    method: "PATCH",
    body: JSON.stringify({ title: nextTitle.trim() }),
  });
  const idx = state.conversations.findIndex((c) => c.id === conv.id);
  if (idx !== -1) state.conversations[idx] = data.conversation;
  renderConversations();
  renderMessages();
}

async function removeConversation(conv) {
  if (!window.confirm(`Xóa cuộc trò chuyện "${conv.title}"?`)) return;
  await api(`/api/conversations/${conv.id}`, { method: "DELETE" });
  state.conversations = state.conversations.filter((c) => c.id !== conv.id);
  if (state.activeConversationId === conv.id) {
    state.activeConversationId = state.conversations[0]?.id || null;
    if (state.activeConversationId) {
      await selectConversation(state.activeConversationId, false);
    } else {
      state.messages = [];
      renderMessages();
    }
  }
  renderConversations();
}

async function sendQuestion(rawQuestion) {
  const question = rawQuestion.trim();
  if (!question || state.isSending || question.length > state.maxQueryLength) return;

  if (!state.activeConversationId) {
    await createNewConversation();
  }
  const convId = state.activeConversationId;

  // Optimistic user message
  state.messages.push({ role: "user", content: question, sources: [] });
  state.isSending = true;
  els.questionInput.value = "";
  resizeTextarea();
  updateCharCounter();
  renderMessages();

  try {
    const data = await api(`/api/conversations/${convId}/chat`, {
      method: "POST",
      body: JSON.stringify({ question }),
    });

    // Replace optimistic list with persisted user + assistant messages
    state.messages.pop();
    state.messages.push(data.user_message, data.assistant_message);

    if (data.conversation) {
      const idx = state.conversations.findIndex((c) => c.id === convId);
      if (idx !== -1) {
        state.conversations.splice(idx, 1);
      }
      state.conversations.unshift(data.conversation);
    }
  } catch (err) {
    state.messages.pop();
    state.messages.push({
      role: "assistant",
      content: err.message || "Không thể gửi câu hỏi lúc này. Vui lòng thử lại.",
      sources: [],
    });
  } finally {
    state.isSending = false;
    updateCharCounter();
    renderConversations();
    renderMessages();
  }
}

function resizeTextarea() {
  els.questionInput.style.height = "auto";
  els.questionInput.style.height = `${Math.min(els.questionInput.scrollHeight, 160)}px`;
}

function updateCharCounter() {
  const len = els.questionInput.value.length;
  els.charCounter.textContent = `${len} / ${state.maxQueryLength}`;
  const over = len > state.maxQueryLength;
  els.charCounter.classList.toggle("over", over);
  els.sendBtn.disabled = state.isSending || len === 0 || els.questionInput.value.trim().length === 0 || over;
}

// Event bindings
els.authTabs.forEach((tab) => {
  tab.addEventListener("click", () => setAuthMode(tab.dataset.mode));
});

els.authForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.authError.classList.add("hidden");
  els.authSubmit.disabled = true;
  const endpoint = state.authMode === "login" ? "/api/auth/login" : "/api/auth/register";
  try {
    const data = await api(endpoint, {
      method: "POST",
      body: JSON.stringify({
        username: els.authUsername.value,
        password: els.authPassword.value,
      }),
    });
    state.user = data.user;
    showApp();
    await loadConversations(false);
  } catch (err) {
    els.authError.textContent = err.message;
    els.authError.classList.remove("hidden");
  } finally {
    els.authSubmit.disabled = false;
  }
});

els.logoutBtn.addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  state.user = null;
  state.conversations = [];
  state.activeConversationId = null;
  state.messages = [];
  els.authPassword.value = "";
  showAuth();
});

els.newChatBtn.addEventListener("click", createNewConversation);
els.openSidebarBtn.addEventListener("click", () => toggleSidebar(true));
els.closeSidebarBtn.addEventListener("click", () => toggleSidebar(false));
els.sidebarBackdrop.addEventListener("click", () => toggleSidebar(false));

els.questionInput.addEventListener("input", () => {
  resizeTextarea();
  updateCharCounter();
});

els.questionInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendQuestion(els.questionInput.value);
  }
});

els.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendQuestion(els.questionInput.value);
});

document.querySelectorAll(".starter-chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    sendQuestion(btn.dataset.question || btn.textContent);
  });
});

// Bootstrap
(async function init() {
  try {
    const me = await api("/api/auth/me");
    state.user = me.user;
    if (me.max_query_length) state.maxQueryLength = me.max_query_length;
    showApp();
    await loadConversations(false);
  } catch {
    showAuth();
  }
})();
