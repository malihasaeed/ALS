// Change this if your backend runs elsewhere.
const API_BASE = "http://127.0.0.1:5000";

const chatEl = document.getElementById("chat");
const formEl = document.getElementById("chatForm");
const msgEl = document.getElementById("message");
const btnSend = document.getElementById("btnSend");
const btnClear = document.getElementById("btnClear");
const btnSources = document.getElementById("btnSources");

let showSources = false;

// --- Utilities ---
function escapeHtml(s) {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function scrollToBottom() {
  chatEl.scrollTop = chatEl.scrollHeight;
}

function autosizeTextarea(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 160) + "px";
}

// --- UI rendering ---
function addMessage({ role, text, sources = null, meta = null }) {
  const row = document.createElement("div");
  row.className = "row";

  const avatar = document.createElement("div");
  avatar.className = `avatar ${role === "user" ? "user" : "ai"}`;
  avatar.textContent = role === "user" ? "You" : "AI";

  const bubble = document.createElement("div");
  bubble.className = `bubble ${role === "user" ? "user" : ""}`;
  bubble.innerHTML = escapeHtml(text || "");

  if (meta) {
    const metaEl = document.createElement("div");
    metaEl.className = "meta";
    metaEl.textContent = meta;
    bubble.appendChild(metaEl);
  }

  if (sources && Array.isArray(sources)) {
    const sourcesWrap = document.createElement("div");
    sourcesWrap.className = `sources ${showSources ? "show" : ""}`;

    sources.forEach((s, i) => {
      const item = document.createElement("div");
      item.className = "source-item";

      const head = document.createElement("div");
      head.className = "source-head";

      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = `Source ${i + 1}`;

      const score = document.createElement("span");
      score.className = "small";
      score.textContent = typeof s.score === "number" ? `score: ${s.score.toFixed(4)}` : "";

      const metaStr = document.createElement("span");
      metaStr.className = "small";
      metaStr.textContent =
        s.metadata && typeof s.metadata === "object"
          ? Object.entries(s.metadata).map(([k, v]) => `${k}=${v}`).join(", ")
          : (s.metadata ? String(s.metadata) : "");

      head.appendChild(badge);
      if (score.textContent) head.appendChild(score);
      if (metaStr.textContent) head.appendChild(metaStr);

      const body = document.createElement("div");
      body.className = "source-text";
      body.innerHTML = escapeHtml((s.text || "").trim());

      item.appendChild(head);
      item.appendChild(body);
      sourcesWrap.appendChild(item);
    });

    bubble.appendChild(sourcesWrap);
  }

  row.appendChild(avatar);
  row.appendChild(bubble);
  chatEl.appendChild(row);
  scrollToBottom();
}

function setBusy(isBusy) {
  btnSend.disabled = isBusy;
  msgEl.disabled = isBusy;
  btnSend.textContent = isBusy ? "Sending..." : "Send";
}

// --- Network call ---
async function sendToBackend(message, k = 20) {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, k })
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const msg = err.error || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return res.json();
}

// --- Events ---
btnClear.addEventListener("click", () => {
  chatEl.innerHTML = "";
  msgEl.focus();
});

btnSources.addEventListener("click", () => {
  showSources = !showSources;
  // Toggle existing source panels
  document.querySelectorAll(".sources").forEach(el => {
    el.classList.toggle("show", showSources);
  });
});

msgEl.addEventListener("input", () => autosizeTextarea(msgEl));

msgEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    formEl.requestSubmit();
  }
});

formEl.addEventListener("submit", async (e) => {
  e.preventDefault();
  const message = (msgEl.value || "").trim();
  if (!message) return;

  addMessage({ role: "user", text: message });
  msgEl.value = "";
  autosizeTextarea(msgEl);

  setBusy(true);

  // Typing indicator
  const typingId = "typing-" + Math.random().toString(16).slice(2);
  addMessage({ role: "ai", text: "…" , meta: "Thinking" });
  const lastRow = chatEl.lastElementChild;
  lastRow.dataset.typingId = typingId;

  try {
    const data = await sendToBackend(message, 20);

    // Remove typing indicator
    if (lastRow && lastRow.dataset.typingId === typingId) {
      lastRow.remove();
    }

    addMessage({
      role: "ai",
      text: data.answer || "",
      sources: data.sources || []
    });
  } catch (err) {
    if (lastRow && lastRow.dataset.typingId === typingId) {
      lastRow.remove();
    }
    addMessage({
      role: "ai",
      text: `Error: ${String(err.message || err)}`,
      meta: "Backend error"
    });
  } finally {
    setBusy(false);
    msgEl.focus();
  }
});

// Initial welcome
addMessage({
  role: "ai",
  text: "Ask a question. I will answer using retrieved sources.",
  meta: "Ready"
});
msgEl.focus();
