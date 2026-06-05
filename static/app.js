const STORAGE_KEYS = {
  chats: "ai_chatbot_chats_v1",
  settings: "ai_chatbot_settings_v1",
  activeChat: "ai_chatbot_active_chat_v1",
};

const DEFAULTS = {
  provider: "openai",
  model: "gpt-4o-mini",
  apiKey: "",
  saveKey: true,
  theme: "dark",
  language: "Auto",
  systemPrompt: "You are a helpful, accurate, and concise AI assistant.",
  temperature: 0.7,
  maxTokens: 2048,
};

const state = {
  chats: [],
  activeChatId: null,
  settings: { ...DEFAULTS },
  attachments: [],
  abortController: null,
  typing: false,
  compareMode: false,
};

const el = {};
let speechRecognition = null;

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();
  loadState();
  bindEvents();
  renderAll();
  applyTheme();
  initSpeechRecognition();
  updateStatus("Ready");
});

function cacheElements() {
  const ids = [
    "providerSelect", "modelInput", "apiKeyInput", "saveKeyCheck", "languageSelect",
    "systemPrompt", "searchChatsInput", "chatList", "messages", "messageInput",
    "sendBtn", "newChatBtn", "toggleThemeBtn", "toggleKeyBtn", "stopBtn",
    "regenerateBtn", "exportTxtBtn", "exportPdfBtn", "fileInput", "attachmentsArea",
    "clearAttachmentsBtn", "micBtn", "statusText", "tokenUsage", "executionTime",
    "chatTitle", "typingIndicator", "compareBtn"
  ];
  ids.forEach(id => el[id] = document.getElementById(id));
}

function bindEvents() {
  el.newChatBtn.addEventListener("click", createNewChat);
  el.toggleThemeBtn.addEventListener("click", toggleTheme);
  el.toggleKeyBtn.addEventListener("click", toggleKeyVisibility);
  el.stopBtn.addEventListener("click", stopGeneration);
  el.regenerateBtn.addEventListener("click", regenerateLastAnswer);
  el.exportTxtBtn.addEventListener("click", exportTxt);
  el.exportPdfBtn.addEventListener("click", exportPdf);
  el.fileInput.addEventListener("change", handleFileUpload);
  el.clearAttachmentsBtn.addEventListener("click", () => { state.attachments = []; renderAttachments(); saveState(); });
  el.micBtn.addEventListener("click", toggleSpeechRecognition);
  el.compareBtn.addEventListener("click", () => {
    state.compareMode = !state.compareMode;
    el.compareBtn.classList.toggle("primary", state.compareMode);
    updateStatus(state.compareMode ? "Compare mode enabled" : "Compare mode disabled");
  });

  el.providerSelect.addEventListener("change", onSettingsChanged);
  el.modelInput.addEventListener("input", onSettingsChanged);
  el.apiKeyInput.addEventListener("input", onSettingsChanged);
  el.saveKeyCheck.addEventListener("change", onSettingsChanged);
  el.languageSelect.addEventListener("change", onSettingsChanged);
  el.systemPrompt.addEventListener("input", debounce(onSettingsChanged, 150));
  el.searchChatsInput.addEventListener("input", renderChatList);

  el.sendBtn.addEventListener("click", sendMessage);
  el.messageInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  window.addEventListener("beforeunload", saveState);
}

function loadState() {
  try {
    const savedSettings = JSON.parse(localStorage.getItem(STORAGE_KEYS.settings) || "{}");
    state.settings = { ...DEFAULTS, ...savedSettings };

    const chats = JSON.parse(localStorage.getItem(STORAGE_KEYS.chats) || "[]");
    state.chats = Array.isArray(chats) ? chats : [];

    const activeChatId = localStorage.getItem(STORAGE_KEYS.activeChat);
    state.activeChatId = activeChatId || (state.chats[0] && state.chats[0].id) || null;

    hydrateSettingsUI();
    if (!state.activeChatId) {
      createNewChat(true);
    }
  } catch {
    state.chats = [];
    state.activeChatId = null;
    createNewChat(true);
  }
}

function hydrateSettingsUI() {
  el.providerSelect.value = state.settings.provider;
  el.modelInput.value = state.settings.model;
  el.apiKeyInput.value = state.settings.apiKey || "";
  el.saveKeyCheck.checked = !!state.settings.saveKey;
  el.languageSelect.value = state.settings.language;
  el.systemPrompt.value = state.settings.systemPrompt;
  document.documentElement.dataset.theme = state.settings.theme;
}

function onSettingsChanged() {
  state.settings.provider = el.providerSelect.value;
  state.settings.model = el.modelInput.value.trim() || DEFAULTS.model;
  state.settings.language = el.languageSelect.value;
  state.settings.systemPrompt = el.systemPrompt.value;
  state.settings.saveKey = el.saveKeyCheck.checked;
  state.settings.theme = document.documentElement.dataset.theme || "dark";

  if (state.settings.saveKey) {
    state.settings.apiKey = el.apiKeyInput.value.trim();
  } else {
    state.settings.apiKey = "";
  }

  saveState();
}

function saveState() {
  if (state.settings.saveKey) {
    state.settings.apiKey = el.apiKeyInput.value.trim();
  } else {
    state.settings.apiKey = "";
  }
  localStorage.setItem(STORAGE_KEYS.settings, JSON.stringify(state.settings));
  localStorage.setItem(STORAGE_KEYS.chats, JSON.stringify(state.chats));
  if (state.activeChatId) localStorage.setItem(STORAGE_KEYS.activeChat, state.activeChatId);
}

function renderAll() {
  renderChatList();
  renderActiveChat();
  renderAttachments();
}

function activeChat() {
  return state.chats.find(c => c.id === state.activeChatId) || null;
}

function createNewChat(skipSave = false) {
  const chat = {
    id: (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : `chat_${Date.now()}_${Math.random().toString(36).slice(2)}`,
    title: "New Chat",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    messages: [],
    metadata: {},
  };
  state.chats.unshift(chat);
  state.activeChatId = chat.id;
  if (!skipSave) saveState();
  renderAll();
  clearChatArea();
  updateStatus("New chat created");
}

function clearChatArea() {
  el.messages.innerHTML = "";
  el.chatTitle.textContent = activeChat()?.title || "Untitled Chat";
  el.tokenUsage.textContent = "Tokens: —";
  el.executionTime.textContent = "Time: —";
}

function renderChatList() {
  const query = (el.searchChatsInput.value || "").toLowerCase().trim();
  el.chatList.innerHTML = "";

  const chats = state.chats.filter(chat => {
    const hay = `${chat.title} ${(chat.messages || []).map(m => m.content).join(" ")}`.toLowerCase();
    return !query || hay.includes(query);
  });

  if (!chats.length) {
    el.chatList.innerHTML = `<div class="subtle-empty">No chats found.</div>`;
    return;
  }

  chats.forEach(chat => {
    const item = document.createElement("div");
    item.className = `chat-item ${chat.id === state.activeChatId ? "active" : ""}`;

    const left = document.createElement("div");
    left.style.minWidth = "0";

    const title = document.createElement("p");
    title.className = "title";
    title.textContent = chat.title || "Untitled Chat";

    const sub = document.createElement("p");
    sub.className = "sub";
    sub.textContent = `${(chat.messages || []).length} messages`;

    left.appendChild(title);
    left.appendChild(sub);

    const del = document.createElement("button");
    del.className = "delete";
    del.title = "Delete chat";
    del.textContent = "×";
    del.addEventListener("click", (e) => {
      e.stopPropagation();
      deleteChat(chat.id);
    });

    item.appendChild(left);
    item.appendChild(del);

    item.addEventListener("click", () => {
      state.activeChatId = chat.id;
      saveState();
      renderActiveChat();
      renderChatList();
    });

    el.chatList.appendChild(item);
  });
}

function renderActiveChat() {
  const chat = activeChat();
  el.chatTitle.textContent = chat?.title || "Untitled Chat";
  el.messages.innerHTML = "";

  if (!chat || !chat.messages.length) {
    const empty = document.createElement("div");
    empty.className = "message assistant";
    empty.innerHTML = `
      <div class="avatar">AI</div>
      <div class="bubble">
        <h3 style="margin-top:0">Start your conversation</h3>
        <p>Choose a provider, paste your API key, and ask anything.</p>
        <p>You can also upload files, use voice input, export chats, or switch themes.</p>
      </div>
    `;
    el.messages.appendChild(empty);
    scrollToBottom();
    return;
  }

  chat.messages.forEach((msg, idx) => {
    el.messages.appendChild(renderMessage(msg, idx, chat));
  });
  scrollToBottom();
}

function renderMessage(msg, idx, chat) {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${msg.role}`;

  if (msg.role === "assistant") {
    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = "AI";
    wrapper.appendChild(avatar);
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const content = document.createElement("div");
  content.className = "content";
  content.innerHTML = renderMarkdown(msg.content || "");
  bubble.appendChild(content);

  const meta = document.createElement("div");
  meta.className = "message-meta";
  if (msg.execution_time != null) {
    const sec = document.createElement("span");
    sec.textContent = `Execution: ${msg.execution_time}s`;
    meta.appendChild(sec);
  }
  if (msg.token_usage) {
    const tk = document.createElement("span");
    tk.textContent = `Tokens: ${msg.token_usage}`;
    meta.appendChild(tk);
  }
  if (msg.model) {
    const model = document.createElement("span");
    model.textContent = `Model: ${msg.model}`;
    meta.appendChild(model);
  }
  if (meta.childNodes.length) bubble.appendChild(meta);

  const actions = document.createElement("div");
  actions.className = "message-actions";

  const copyBtn = document.createElement("button");
  copyBtn.textContent = "Copy";
  copyBtn.addEventListener("click", async () => {
    await navigator.clipboard.writeText(msg.content || "");
    updateStatus("Message copied");
  });
  actions.appendChild(copyBtn);

  if (msg.role === "assistant") {
    const regenBtn = document.createElement("button");
    regenBtn.textContent = "Regenerate";
    regenBtn.addEventListener("click", regenerateLastAnswer);
    actions.appendChild(regenBtn);
  }

  bubble.appendChild(actions);

  wrapper.appendChild(bubble);
  setTimeout(() => {
    wrapper.querySelectorAll("pre code").forEach(block => hljs.highlightElement(block));
  }, 0);
  return wrapper;
}

function renderMarkdown(text) {
  const safe = String(text || "");
  if (window.marked) {
    marked.setOptions({
      breaks: true,
      gfm: true,
      highlight: (code, lang) => {
        try {
          if (lang && hljs.getLanguage(lang)) {
            return hljs.highlight(code, { language: lang }).value;
          }
        } catch {}
        return code;
      }
    });
    return marked.parse(safe);
  }
  return safe.replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>");
}

function renderAttachments() {
  el.attachmentsArea.innerHTML = "";
  if (!state.attachments.length) {
    el.attachmentsArea.innerHTML = `<span style="color:var(--muted);font-size:12px">No attached files</span>`;
    return;
  }

  state.attachments.forEach((file, index) => {
    const chip = document.createElement("div");
    chip.className = "attachment-chip";
    chip.innerHTML = `<span>📎 ${escapeHtml(file.filename)}${file.status === "ok" ? "" : " · " + escapeHtml(file.status)}</span>`;
    const remove = document.createElement("button");
    remove.textContent = "×";
    remove.title = "Remove file";
    remove.addEventListener("click", () => {
      state.attachments.splice(index, 1);
      renderAttachments();
      saveState();
    });
    chip.appendChild(remove);
    el.attachmentsArea.appendChild(chip);
  });
}

async function handleFileUpload() {
  const files = [...el.fileInput.files];
  if (!files.length) return;

  updateStatus("Uploading files...");
  const fd = new FormData();
  files.forEach(file => fd.append("files", file));

  try {
    const res = await fetch("/upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || "Upload failed");

    const extracted = data.files || [];
    extracted.forEach(file => state.attachments.push(file));
    renderAttachments();
    saveState();
    updateStatus(`${extracted.length} file(s) attached`);
  } catch (err) {
    alert(err.message);
    updateStatus("File upload failed");
  } finally {
    el.fileInput.value = "";
  }
}

function chatPayloadFromCurrentInput(userText) {
  const chat = activeChat();
  const attachmentsText = state.attachments
    .filter(a => a && a.text)
    .map(a => `FILE: ${a.filename}\n${a.text}`)
    .join("\n\n---\n\n");

  return {
    provider: el.providerSelect.value,
    api_key: el.apiKeyInput.value.trim(),
    model: el.modelInput.value.trim(),
    messages: [...(chat?.messages || []).map(m => ({ role: m.role, content: m.content }))],
    system_prompt: el.systemPrompt.value,
    temperature: state.settings.temperature,
    max_tokens: state.settings.maxTokens,
    language: el.languageSelect.value,
    attachments_text: attachmentsText,
    stream: true,
  };
}

async function sendMessage({ regenerate = false } = {}) {
  const userText = (el.messageInput.value || "").trim();
  const chat = activeChat();
  if (!chat) return;

  if (!regenerate && !userText) return;

  const apiKey = el.apiKeyInput.value.trim();
  if (!apiKey) {
    alert("Please paste your API key first.");
    return;
  }

  if (!regenerate) {
    chat.messages.push({ role: "user", content: userText, createdAt: new Date().toISOString() });
    chat.updatedAt = new Date().toISOString();
  }

  const payload = chatPayloadFromCurrentInput(userText);
  if (!regenerate) el.messageInput.value = "";
  saveState();
  renderChatList();
  renderActiveChat();

  const assistantMessage = {
    role: "assistant",
    content: "",
    createdAt: new Date().toISOString(),
    model: el.modelInput.value.trim(),
  };
  chat.messages.push(assistantMessage);
  const assistantIndex = chat.messages.length - 1;
  state.typing = true;
  updateTyping(true);
  el.stopBtn.disabled = false;
  updateStatus("Generating response...");

  const controller = new AbortController();
  state.abortController = controller;

  try {
    const res = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `HTTP ${res.status}`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalMeta = {};

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let lines = buffer.split("\n");
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.trim()) continue;
        let item;
        try {
          item = JSON.parse(line);
        } catch {
          continue;
        }

        if (item.type === "token") {
          assistantMessage.content += item.delta || "";
          rerenderAssistantMessage(chat, assistantIndex);
          scrollToBottom();
        } else if (item.type === "meta") {
          finalMeta = item;
        } else if (item.type === "error") {
          throw new Error(item.message || "Generation error");
        } else if (item.type === "done") {
          assistantMessage.execution_time = item.execution_time;
        }
      }
    }

    if (finalMeta.usage) {
      assistantMessage.token_usage = usageToText(finalMeta.usage);
    } else {
      assistantMessage.token_usage = usageToText({});
    }

    if (!assistantMessage.execution_time && typeof finalMeta.execution_time === "number") {
      assistantMessage.execution_time = finalMeta.execution_time;
    }
    if (!assistantMessage.content.trim()) assistantMessage.content = "_No content returned._";

    chat.updatedAt = new Date().toISOString();
    chat.title = deriveTitle(chat);
    saveState();
    renderChatList();
    renderActiveChat();
    updateStatus("Response complete");
  } catch (err) {
    if (err.name === "AbortError") {
      assistantMessage.content = assistantMessage.content || "_Generation stopped._";
      updateStatus("Generation stopped");
    } else {
      assistantMessage.content = `⚠️ ${err.message}`;
      updateStatus("Error: " + err.message);
    }
    chat.updatedAt = new Date().toISOString();
    saveState();
    renderChatList();
    renderActiveChat();
  } finally {
    state.typing = false;
    updateTyping(false);
    el.stopBtn.disabled = true;
    state.abortController = null;
  }
}

function rerenderAssistantMessage(chat, index) {
  const target = el.messages.querySelectorAll(".message.assistant")[index];
  if (!target) {
    renderActiveChat();
    return;
  }
  const bubbleContent = target.querySelector(".content");
  const msg = chat.messages[index];
  if (bubbleContent) bubbleContent.innerHTML = renderMarkdown(msg.content || "");
  setTimeout(() => target.querySelectorAll("pre code").forEach(block => hljs.highlightElement(block)), 0);
}

function updateTyping(show) {
  el.typingIndicator.classList.toggle("hidden", !show);
  el.messages.scrollTop = el.messages.scrollHeight;
}

function scrollToBottom() {
  el.messages.scrollTop = el.messages.scrollHeight;
}

function updateStatus(text) {
  el.statusText.textContent = text;
}

function stopGeneration() {
  if (state.abortController) state.abortController.abort();
}

function regenerateLastAnswer() {
  const chat = activeChat();
  if (!chat) return;
  const lastUserIndex = [...chat.messages].map((m, i) => [m, i]).reverse().find(([m]) => m.role === "user");
  const lastAssistantIndex = [...chat.messages].map((m, i) => [m, i]).reverse().find(([m]) => m.role === "assistant");
  if (!lastUserIndex || !lastAssistantIndex) {
    alert("No previous user message to regenerate from.");
    return;
  }
  chat.messages.splice(lastAssistantIndex[1], 1);
  saveState();
  renderActiveChat();
  sendMessage({ regenerate: true });
}

function deleteChat(chatId) {
  if (!confirm("Delete this chat?")) return;
  state.chats = state.chats.filter(c => c.id !== chatId);
  if (!state.chats.length) {
    state.activeChatId = null;
    createNewChat();
  } else {
    state.activeChatId = state.chats[0].id;
  }
  saveState();
  renderAll();
  updateStatus("Chat deleted");
}

function deriveTitle(chat) {
  const firstUser = (chat.messages || []).find(m => m.role === "user");
  if (!firstUser) return "New Chat";
  const text = (firstUser.content || "").replace(/\s+/g, " ").trim();
  return text.length > 38 ? text.slice(0, 38) + "…" : text || "New Chat";
}

function usageToText(usage) {
  if (!usage || typeof usage !== "object") return "N/A";
  const tokens = [
    usage.prompt_tokens,
    usage.completion_tokens,
    usage.total_tokens,
    usage.promptTokenCount,
    usage.candidatesTokenCount,
    usage.totalTokenCount,
  ].filter(v => typeof v === "number");
  if (!tokens.length) return "N/A";
  const total = usage.total_tokens || usage.totalTokenCount || tokens[tokens.length - 1];
  return String(total);
}

async function exportTxt() {
  const chat = activeChat();
  if (!chat) return;
  const response = await fetch("/export/txt", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: chat.title || "ai_chatbot_chat",
      messages: chat.messages,
      metadata: {
        provider: el.providerSelect.value,
        model: el.modelInput.value,
        language: el.languageSelect.value,
      }
    }),
  });
  downloadBlob(await response.blob(), `${slugify(chat.title || "chat")}.txt`);
}

async function exportPdf() {
  const chat = activeChat();
  if (!chat) return;
  const response = await fetch("/export/pdf", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: chat.title || "AI Chatbot Chat",
      messages: chat.messages,
      metadata: {
        provider: el.providerSelect.value,
        model: el.modelInput.value,
        language: el.languageSelect.value,
      }
    }),
  });
  downloadBlob(await response.blob(), `${slugify(chat.title || "chat")}.pdf`);
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function slugify(text) {
  return String(text).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "chat";
}

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toggleTheme() {
  const current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  state.settings.theme = next;
  saveState();
}

function applyTheme() {
  document.documentElement.dataset.theme = state.settings.theme || "dark";
}

function toggleKeyVisibility() {
  el.apiKeyInput.type = el.apiKeyInput.type === "password" ? "text" : "password";
}

function initSpeechRecognition() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    el.micBtn.disabled = true;
    el.micBtn.title = "Voice input unavailable in this browser";
    return;
  }
  speechRecognition = new SR();
  speechRecognition.lang = "en-US";
  speechRecognition.interimResults = false;
  speechRecognition.maxAlternatives = 1;

  speechRecognition.onresult = (event) => {
    const text = event.results[0][0].transcript;
    el.messageInput.value = `${el.messageInput.value ? el.messageInput.value + " " : ""}${text}`.trim();
  };
  speechRecognition.onend = () => {
    el.micBtn.classList.remove("primary");
  };
  speechRecognition.onerror = () => {
    el.micBtn.classList.remove("primary");
  };
}

function toggleSpeechRecognition() {
  if (!speechRecognition) return;
  try {
    el.micBtn.classList.add("primary");
    speechRecognition.start();
  } catch {
    el.micBtn.classList.remove("primary");
  }
}

function debounce(fn, delay = 150) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), delay);
  };
}
