(() => {
"use strict";

/* Change this only if FastAPI runs on a different address. */
const API_BASE = ["localhost", "127.0.0.1"].includes(window.location.hostname)
  ? "http://127.0.0.1:8000"
  : "https://ip-172-31-39-186.tail896c27.ts.net";

const CFG = { base: API_BASE, pollMs: 2500, maxErrors: 6, storageKey: "ai_vasa_active_job_v3" };
const $ = id => document.getElementById(id);
const S = { state: "idle", mode: "url", id: null, token: null, timer: null, inflight: false, errs: 0, generation: 0, asking: false };
const LABEL = { idle: "Ready", uploading: "Uploading", queued: "Queued", processing: "Processing", completed: "Completed", failed: "Failed" };
const MESSAGE = {
  idle: "Add a video link or media file to begin.",
  uploading: "Uploading your media to the backend…",
  queued: "Your job has been accepted. Waiting for the processing worker…",
  processing: "Your media is being processed. This can take a while for longer recordings. The backend does not currently expose exact stage-by-stage progress.",
  completed: "Analysis complete. Your transcript, summary and insights are ready.",
  failed: "The backend reported that this analysis failed. Your assistant remains locked."
};
const HTTP = {
  404: "The analysis job was not found on the server.",
  409: "The analysis is not ready or cannot accept this request yet.",
  413: "The selected file exceeds the backend upload limit.",
  415: "The backend does not support this file type.",
  422: "The backend rejected the input. Check the URL, file and language.",
  429: "Too many requests. Wait briefly before trying again.",
  500: "The backend encountered an internal error.",
  503: "A backend service is temporarily unavailable."
};

function log(...args) { console.info("[AI VASA]", ...args); }
function toast(message) {
  const el = $("toast"); el.textContent = message; el.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => el.hidden = true, 3600);
}
function show(id, message) { const el = $(id); el.textContent = message || ""; el.hidden = !message; }
function friendly(status, body) {
  let detail = body && body.detail;
  if (Array.isArray(detail)) detail = detail.map(x => x.msg || JSON.stringify(x)).join("; ");
  console.error("[AI VASA] API error", status, body);
  return (typeof detail === "string" && detail) || HTTP[status] || `Request failed (HTTP ${status}).`;
}
class ApiError extends Error { constructor(message, network = false) { super(message); this.network = network; } }

async function api(path, options = {}) {
  let response;
  const headers = new Headers(options.headers || {});

  if (S.token) {
    headers.set("Authorization", `Bearer ${S.token}`);
  }

  try {
    response = await fetch(CFG.base + path, {
      ...options,
      headers,
      cache: "no-store"
    });
  } catch (error) {
    console.error("[AI VASA] Network/CORS error:", error);
    throw new ApiError("Cannot reach FastAPI. Check that the backend is running and CORS allows this frontend origin.", true);
  }

  let data = null;
  try { data = await response.json(); } catch { /* response may not contain JSON */ }

  // Never log response bodies: job creation responses contain bearer tokens.
  log(response.status, options.method || "GET", path);

  if (!response.ok) throw new ApiError(friendly(response.status, data));
  return data;
}

function uploadFile(file, language, progress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    form.append("language", language);
    request.open("POST", CFG.base + "/api/v1/videos/upload");
    request.upload.onprogress = event => {
      if (event.lengthComputable) progress(event.loaded / event.total);
    };
    request.onerror = () => reject(new ApiError("Upload failed. Check the backend connection and CORS configuration.", true));
    request.onload = () => {
      let data = null;
      try { data = JSON.parse(request.responseText); } catch {}
      log(request.status, "POST", "/api/v1/videos/upload");
      if (request.status >= 200 && request.status < 300) resolve(data);
      else reject(new ApiError(friendly(request.status, data)));
    };
    request.send(form);
  });
}

function persistJob() {
  if (!S.id || !S.token) return;

  const snapshot = {
    id: S.id,
    token: S.token,
    title: $("jTitle").textContent || "Analysis",
    state: S.state,
    savedAt: Date.now()
  };

  try {
    sessionStorage.setItem(CFG.storageKey, JSON.stringify(snapshot));
  } catch (error) {
    console.warn("[AI VASA] Could not persist session job state", error);
  }
}

function clearPersistedJob() {
  try { sessionStorage.removeItem(CFG.storageKey); } catch {}
}
function setState(state) {
  S.state = state;
  document.body.dataset.state = state;
  const active = state !== "idle";
  $("emptyCard").hidden = active;
  $("jobCard").hidden = !active;
  $("resCard").hidden = state !== "completed";
  $("pill").textContent = LABEL[state] || state;
  $("jMsg").textContent = MESSAGE[state] || MESSAGE.processing;
  $("again").hidden = !["completed", "failed"].includes(state);
  $("refresh").hidden = !["queued", "processing"].includes(state);
  $("start").disabled = ["uploading", "queued", "processing"].includes(state);
  $("start").innerHTML = $("start").disabled ? "Analysis in progress…" : 'Start analysis <span>→</span>';
  const chatReady = state === "completed" && !!S.id;
  $("q").disabled = $("send").disabled = !chatReady || S.asking;
  document.querySelectorAll("#sugg button").forEach(button => button.disabled = !chatReady || S.asking);
  $("lock").hidden = chatReady;
  $("chatEmpty").hidden = !chatReady || $("msgs").children.length > 0;
  const progressBar = $("bar");
  const progressFill = progressBar.firstElementChild;
  progressBar.classList.toggle("determinate", state === "uploading");
  progressBar.classList.toggle("completed", state === "completed");
  progressBar.classList.toggle("failed", state === "failed");

  // Only animate while work is actually in progress. On completion, freeze
  // the indicator at 100%; never leave an infinite shimmer running.
  if (state === "completed") {
    progressFill.style.width = "100%";
  } else if (state === "uploading") {
    // Upload progress is set by XMLHttpRequest.onprogress.
  } else {
    progressFill.style.width = "";
  }
}

function stopPolling() {
  if (S.timer) clearTimeout(S.timer);
  S.timer = null;
  S.generation += 1;
  S.inflight = false;
}
function schedule(generation, delay = CFG.pollMs) {
  if (generation !== S.generation) return;
  S.timer = setTimeout(() => poll(generation), delay);
}
function startPolling() {
  stopPolling();
  S.errs = 0;
  show("jWarn", "");
  const generation = S.generation;
  schedule(generation, 0);
}
async function poll(generation) {
  if (generation !== S.generation || S.inflight || !S.id) return;
  S.inflight = true;
  try {
    const data = await api("/api/v1/videos/" + encodeURIComponent(S.id));
    if (generation !== S.generation) return;
    S.errs = 0;
    show("jWarn", "");
    $("jId").textContent = "Job ID: " + S.id;
    const status = String(data.status || "").toLowerCase();
    if (status === "completed") {
      stopPolling();
      await finish(data);
      return;
    }
    if (status === "failed") {
      stopPolling();
      show("jErr", data.error || "The backend marked this job as failed, but did not provide an error message.");
      setState("failed");
      persistJob();
      return;
    }
    if (status === "queued" || status === "processing") {
      setState(status);
      persistJob();
    } else {
      console.warn("[AI VASA] Unrecognized job status:", data);
      show("jWarn", `The backend returned an unrecognized status "${status || "empty"}". Retrying status check.`);
    }
  } catch (error) {
    if (generation !== S.generation) return;
    S.errs += 1;
    show("jWarn", `Status check failed (${S.errs}/${CFG.maxErrors}): ${error.message} Retrying while keeping this job saved.`);
    if (S.errs >= CFG.maxErrors) {
      S.timer = null;
      show("jWarn", "Automatic checks paused after repeated connection errors. Use Refresh status to reconnect; your saved job ID has been retained.");
      $("refresh").hidden = false;
      S.inflight = false;
      return;
    }
  }
  S.inflight = false;
  if (generation === S.generation) schedule(generation);
}

async function finish(data) {
  $("rTitle").textContent = data.title || "Analysis results";
  $("summary").textContent = data.summary || "The backend did not return a summary.";
  $("insights").textContent = typeof data.insights === "string" ? data.insights : (data.insights ? JSON.stringify(data.insights, null, 2) : "No insights were returned.");
  $("transcript").textContent = "Loading transcript…";
  setState("completed");
  persistJob();
  try {
    const transcript = await api(`/api/v1/videos/${encodeURIComponent(S.id)}/transcript`);
    $("transcript").textContent = transcript.transcript || "No transcript was returned.";
  } catch (error) {
    $("transcript").textContent = "Transcript could not be loaded: " + error.message;
  }
  $("msgs").replaceChildren();
  addMessage("assistant", "Your analysis is complete. Ask me anything about this recording.");
  toast("Analysis complete — assistant unlocked");
}

function resetJob() {
  stopPolling();
  S.id = null;
  S.token = null;
  clearPersistedJob();
  $("msgs").replaceChildren();
  show("jErr", ""); show("jWarn", "");
}
async function startAnalysis() {
  if (["uploading", "queued", "processing"].includes(S.state)) return;
  show("inErr", "");
  const language = $("lang").value;
  let response, title = "New analysis";
  resetJob();
  try {
    if (S.mode === "url") {
      const source = $("url").value.trim();
      let parsed;
      try { parsed = new URL(source); } catch { throw new Error("Enter a valid video URL first."); }
      if (!["http:", "https:"].includes(parsed.protocol)) throw new Error("Only HTTP and HTTPS URLs are supported.");
      title = parsed.hostname;
      $("jTitle").textContent = title;
      setState("uploading");
      $("jMsg").textContent = "Submitting your video link to FastAPI…";
      response = await api("/api/v1/videos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source, language })
      });
    } else {
      const file = $("file").files[0];
      if (!file) throw new Error("Choose an audio or video file first.");
      if (!file.size) throw new Error("The selected file is empty.");
      if (!/\.(mp4|mov|mkv|webm|mp3|wav|m4a|aac|flac|ogg)$/i.test(file.name)) throw new Error("Unsupported file extension.");
      title = file.name;
      $("jTitle").textContent = title;
      setState("uploading");
      response = await uploadFile(file, language, fraction => {
        $("bar").firstElementChild.style.width = Math.round(fraction * 100) + "%";
        $("jMsg").textContent = `Uploading ${file.name}… ${Math.round(fraction * 100)}%`;
      });
    }
    if (!response || !response.video_id) {
      console.error("[AI VASA] Unexpected accepted-job response:", response);
      throw new Error("The backend response did not contain video_id. Check the POST response in the terminal or browser Network panel.");
    }
    if (!response.access_token) {
      throw new Error("The backend did not return an access token. Please check the API response.");
    }

    S.id = response.video_id;
    S.token = response.access_token;
    $("jId").textContent = "Job ID: " + S.id;
    setState("queued");
    $("jMsg").textContent = response.message || MESSAGE.queued;
    persistJob();
    log("Job accepted. Starting status polling for", S.id);
    startPolling();
  } catch (error) {
    console.error("[AI VASA] Could not start analysis:", error);
    setState("idle");
    show("inErr", error.message);
  }
}

async function restoreJob() {
  let saved;
  try {
    saved = JSON.parse(sessionStorage.getItem(CFG.storageKey) || "null");
  } catch {}

  // A job ID without its matching bearer token cannot be restored.
  if (!saved || !saved.id || !saved.token) {
    clearPersistedJob();
    return false;
  }

  S.id = saved.id;
  S.token = saved.token;
  $("jTitle").textContent = saved.title || "Restored analysis";
  $("jId").textContent = "Job ID: " + S.id;
  $("jMsg").textContent = "Restoring your previous analysis and checking its current server status…";
  setState("queued");
  log("Restoring saved job", S.id);
  startPolling();
  return true;
}

function addMessage(kind, text) {
  $("chatEmpty").hidden = true;
  const node = document.createElement("div");
  node.className = "message " + kind;
  node.textContent = text;
  $("msgs").append(node);
  $("msgs").scrollTop = $("msgs").scrollHeight;
  return node;
}
async function ask(question) {
  const value = question.trim();
  if (!value || S.asking) return;
  if (!S.id || S.state !== "completed") {
    addMessage("error", "Your recording is still processing. Questions become available after the backend reports completed.");
    return;
  }
  S.asking = true;
  $("q").value = "";
  addMessage("user", value);
  const waiting = addMessage("waiting", "Searching your transcript…");
  setState("completed");
  try {
    const data = await api(`/api/v1/videos/${encodeURIComponent(S.id)}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: value })
    });
    waiting.remove();
    addMessage("assistant", data.answer || "The backend returned an empty answer.");
  } catch (error) {
    waiting.remove();
    addMessage("error", "I could not answer that question: " + error.message);
  } finally {
    S.asking = false;
    setState(S.state);
  }
}

async function checkHealth() {
  $("hText").textContent = "Checking backend…";
  $("hHint").textContent = CFG.base;
  $("hDot").className = "dot";
  try {
    const data = await api("/health");
    $("hText").textContent = data.status === "healthy" ? "Backend connected" : "Backend reachable";
    $("hDot").className = "dot online";
  } catch (error) {
    $("hText").textContent = "Backend unavailable";
    $("hHint").textContent = error.message;
    $("hDot").className = "dot offline";
  }
}
function setMode(mode) {
  S.mode = mode;
  document.querySelectorAll("[data-mode]").forEach(button => button.classList.toggle("selected", button.dataset.mode === mode));
  $("urlMode").hidden = mode !== "url";
  $("fileMode").hidden = mode !== "file";
  show("inErr", "");
}

document.querySelectorAll("[data-mode]").forEach(button => button.addEventListener("click", () => setMode(button.dataset.mode)));
document.querySelectorAll("[data-res]").forEach(button => button.addEventListener("click", () => {
  document.querySelectorAll("[data-res]").forEach(tab => tab.classList.toggle("selected", tab === button));
  ["summary", "insights", "transcript"].forEach(id => $(id).hidden = id !== button.dataset.res);
}));
document.querySelectorAll("#sugg button").forEach(button => button.addEventListener("click", () => ask(button.textContent)));
$("start").addEventListener("click", startAnalysis);
$("newBtn").addEventListener("click", () => {
  resetJob(); S.asking = false;
  $("url").value = ""; $("file").value = ""; $("fname").textContent = "";
  show("inErr", ""); setState("idle"); window.scrollTo({ top: 0, behavior: "smooth" });
});
$("curBtn").addEventListener("click", () => $("jobCard").scrollIntoView({ behavior: "smooth", block: "center" }));
$("hBtn").addEventListener("click", checkHealth);
$("refresh").addEventListener("click", () => {
  if (!S.id) return;
  stopPolling(); S.errs = 0; startPolling();
});
$("clearUrl").addEventListener("click", () => $("url").value = "");
$("file").addEventListener("change", () => {
  const file = $("file").files[0];
  $("fname").textContent = file ? `${file.name} · ${(file.size / 1048576).toFixed(1)} MB` : "";
});
["dragover", "dragenter"].forEach(name => $("drop").addEventListener(name, event => { event.preventDefault(); $("drop").classList.add("dragging"); }));
["dragleave", "drop"].forEach(name => $("drop").addEventListener(name, event => { event.preventDefault(); $("drop").classList.remove("dragging"); }));
$("drop").addEventListener("drop", event => {
  const file = event.dataTransfer.files[0];
  if (!file) return;
  const transfer = new DataTransfer(); transfer.items.add(file); $("file").files = transfer.files;
  $("file").dispatchEvent(new Event("change"));
});
$("askForm").addEventListener("submit", event => { event.preventDefault(); ask($("q").value); });
$("q").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); $("askForm").requestSubmit(); }
});

setState("idle");
checkHealth();
restoreJob();
window.addEventListener("pagehide", () => { if (S.timer) clearTimeout(S.timer); });
})();
