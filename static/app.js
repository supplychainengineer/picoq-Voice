// Picoq voice: the one screen. Hold the mic (or type), see a card, confirm with a tap or by saying "yes".
const $ = (id) => document.getElementById(id);
const feed = $("feed");
const BCP = { kn: "kn-IN", te: "te-IN", hi: "hi-IN", en: "en-IN", "": "en-IN" };
const EXAMPLES = [
  "eradu Colgate ondu Lux 475 UPI",
  "రెండు కోల్గేట్, ఒక లక్స్",
  "Bees Colgate aaye, 82 wala",
  "do Colgate ek Lux total 455 cash",
  "3 colget",
  "2 zebra soap",
  "What made me the most money this month?",
  "ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ",
  "Clear the shampoos",
];
const LOW_CONFIDENCE = 0.6;
const CONFIRM = { en: "Total {t}. Save?", kn: "ಒಟ್ಟು {t}. ಸೇವ್ ಮಾಡಲೇ?", te: "మొత్తం {t}. సేవ్ చేయనా?", hi: "कुल {t}. सेव करूँ?" };
const UNDO_SECONDS = 10;
let listenLang = "kn";   // what the mic listens for (Kannada by default; the chips change it)
try { listenLang = localStorage.getItem("picoq-lang") || "kn"; } catch (e) { /* storage blocked */ }
const chosenLang = "";    // typed text: language detected from the words
let lastLang = "en";
let keys = { sarvam: false, anthropic: false };
let pending = null;       // the card waiting for "yes" / Save

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const rs = (n) => "₹" + Math.round(n).toLocaleString("en-IN");

async function api(path, body, form) {
  const opts = form ? { method: "POST", body: form } : body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(data.detail || data.error || r.statusText); e.data = data; e.status = r.status; throw e; }
  return data;
}

function toast(text, ms = 2600) {
  const t = $("toast"); t.textContent = text; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => (t.hidden = true), ms);
}

function scroll() { feed.scrollTop = feed.scrollHeight; }

function me(text, grey) {
  feed.querySelector(".hello")?.remove();
  const el = document.createElement("div");
  el.className = "msg me";
  el.innerHTML = grey ? `<span class="grey">${esc(text)}</span>` : esc(text);
  feed.appendChild(el); scroll();
}

function bot(html) {
  const el = document.createElement("div");
  el.className = "msg bot";
  el.innerHTML = html;
  feed.appendChild(el); scroll();
  return el;
}

// --- speaking back ---------------------------------------------------------------------------------------------------
async function speak(text, lang) {
  if (!text) return;
  if (keys.sarvam) {
    try {
      const { audio } = await api("/api/tts", { text, lang });
      if (audio) { const a = new Audio("data:audio/wav;base64," + audio); speakingNow(true); a.onended = () => speakingNow(false); return a.play(); }
    } catch (e) { /* fall back to the browser's voice */ }
  }
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = BCP[lang] || "en-IN";
  const voice = speechSynthesis.getVoices().find((v) => v.lang === u.lang);
  if (voice) u.voice = voice;
  u.onstart = () => speakingNow(true);
  u.onend = u.onerror = () => speakingNow(false);
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}

// --- what was heard -> a card ----------------------------------------------------------------------------------------
async function heard(text, confidence = 1, mode = "talk", spokenLang = "") {
  text = (text || "").trim();
  if (!text) return;
  const code = spokenLang || lastLang;
  if (confidence < LOW_CONFIDENCE) {       // noisy counter: don't guess
    me(text, true);
    const out = await api("/api/understand", { text: "", lang: code });
    bot(`<div class="reply">${esc(out.reply)}</div><span class="hint">Heard (not sure): “${esc(text)}”</span>`);
    return speak(out.reply, code);
  }
  let out;
  try { out = await api("/api/understand", { text, lang: spokenLang, mode }); }
  catch (e) { me(text); return bot(`<div class="reply warn">Couldn't reach Picoq: ${esc(e.message)}</div>`); }
  if (out.intent === "ignored") return;       // counter talk that wasn't a sale
  lastLang = out.lang || lastLang;
  me(text);
  if ((out.intent === "yes" || out.intent === "no") && pending) return pending[out.intent === "yes" ? "yes" : "no"]();
  if (out.intent === "yes" || out.intent === "no") return bot(`<div class="reply">${esc(out.reply || "OK.")}</div>`);
  if (out.intent === "sale" || out.intent === "stock_in") return entryCard(out);
  if (out.intent.startsWith("ask_")) return tableCard(out);
  if (out.intent === "clear") return dealCard(out);
  bot(`<div class="reply">${esc(out.reply || "")}</div>`);
  speak(out.reply, out.lang);
}

function entryCard(out) {
  const el = bot("");
  const state = { lines: out.lines.map((l) => ({ ...l })), total: out.total, payment: out.payment, mismatch: out.mismatch };
  const render = () => {
    const ready = state.lines.every((l) => l.status === "matched");
    const isSale = out.intent === "sale";
    const rows = state.lines.map((l, i) => {
      if (l.status === "matched") {
        const unit = isSale ? l.unit_price : l.unit_cost;
        const hint = l.heard && l.score < 0.99 ? `<span class="hint">heard “${esc(l.heard)}” → ${esc(l.name)}</span>` : "";
        return `<tr><td>${esc(l.name)}${hint}</td><td class="n">${l.qty}</td><td class="n">${unit ? rs(unit) : "—"}</td><td class="n">${unit ? rs(unit * l.qty) : ""}</td></tr>`;
      }
      const opts = (l.options || []).map((o) => `<button class="pick" data-line="${i}" data-pick="${o.id}">${esc(o.name)}</button>`).join("");
      return `<tr><td colspan="4"><b class="warn">“${esc(l.heard)}” × ${l.qty}</b> ${l.status === "unclear" ? "Which one?" : "Not on your list."}
        <div class="acts">${opts}<button data-line="${i}" data-new="1">+ New product</button></div><div data-form="${i}"></div></td></tr>`;
    }).join("");
    const head = `<tr><th>Item</th><th class="n">Qty</th><th class="n">${isSale ? "Price" : "Cost"}</th><th class="n">Amount</th></tr>`;
    let foot = "";
    if (ready) {
      const calc = state.lines.reduce((s, l) => s + l.qty * ((isSale ? l.unit_price : l.unit_cost) || 0), 0);
      state.total = state.chosenTotal ?? calc;
      foot = `<div class="total"><span>${isSale ? "Total" : "Stock in"}${state.payment ? ` · ${esc(state.payment)}` : ""}</span><span>${state.total ? rs(state.total) : ""}</span></div>`;
      if (state.mismatch) {
        foot += `<div class="acts"><button class="pick" data-total="${state.mismatch.calc}">${rs(state.mismatch.calc)} (my sum)</button><button class="pick" data-total="${state.mismatch.said}">${rs(state.mismatch.said)} (you said)</button></div>`;
      } else {
        foot += `<div class="acts"><button class="go" data-save="1">✓ Save</button><button data-cancel="1">✕ Cancel</button></div>`;
      }
    }
    el.innerHTML = `<div class="reply">${esc(state.reply || out.reply || "")}</div>
      <span class="tag">${isSale ? "Sale" : "Stock in"}</span>
      <table class="lines">${head}${rows}</table>${foot}<div class="state" data-state></div>`;
    if (ready && state.fixed) el.querySelector(".reply").textContent = (CONFIRM[out.lang] || CONFIRM.en).replace("{t}", rs(state.total));
    pending = ready && !state.mismatch ? { yes: save, no: cancel } : null;
    scroll();
  };
  const save = async () => {
    pending = null;
    const body = { kind: out.intent, payment: state.payment, total: state.total, heard: out.heard, lang: out.lang, source: out.source || "voice",
      lines: state.lines.map((l) => ({ product_id: l.product_id, qty: l.qty, unit_price: l.unit_price, unit_cost: l.unit_cost })) };
    el.querySelector(".acts")?.remove();
    const box = el.querySelector("[data-state]");
    try {
      const res = await api("/api/save", body);
      const stock = Object.entries(res.stock).map(([n, s]) => `${n}: ${s}`).join(" · ");
      box.innerHTML = `✓ ${esc(res.reply)} <button data-undo>Undo (${UNDO_SECONDS})</button><span class="hint">Stock now ${esc(stock)}</span>`;
      speak(res.reply, out.lang);
      undoTimer(box, res.entry_id);
    } catch (e) {
      queue(body);                          // offline: kept on the phone, sent later
      box.innerHTML = `💾 Saved on phone. It will sync when you're back online.`;
    }
  };
  const cancel = () => { pending = null; el.querySelector(".acts")?.remove(); el.querySelector("[data-state]").innerHTML = `<span class="hint">Not saved.</span>`; };
  el.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    if (b.dataset.save) return save();
    if (b.dataset.cancel) return cancel();
    if (b.dataset.total) {   // the owner settled the total
      state.chosenTotal = Number(b.dataset.total); state.mismatch = null;
      return render();
    }
    if (b.dataset.pick) {
      const l = state.lines[b.dataset.line];
      const p = (await api("/api/products")).products.find((x) => x.id === Number(b.dataset.pick));
      const learnt = await api("/api/learn", { heard: l.heard, product_id: p.id, lang: out.lang });
      Object.assign(l, { status: "matched", product_id: p.id, name: p.name, unit_price: p.price, unit_cost: l.unit_cost ?? (out.intent === "stock_in" ? p.cost : undefined), score: 1 });
      toast(learnt.reply);
      state.fixed = true;
      return render();
    }
    if (b.dataset.new) {
      const i = b.dataset.line, l = state.lines[i];
      el.querySelector(`[data-form="${i}"]`).innerHTML = `<form class="newform" data-newform="${i}">
        <input name="name" value="${esc(l.heard)}" required aria-label="Product name">
        <input name="price" type="number" min="1" step="0.5" placeholder="Selling price ₹" required aria-label="Selling price">
        <input name="cost" type="number" min="1" step="0.5" placeholder="Cost ₹ (optional)" aria-label="Cost price">
        <button class="go">Add product</button></form>`;
    }
  });
  el.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target, l = state.lines[f.dataset.newform];
    const d = Object.fromEntries(new FormData(f));
    try {
      const p = await api("/api/products", { name: d.name, price: Number(d.price), cost: d.cost ? Number(d.cost) : null, heard: l.heard });
      Object.assign(l, { status: "matched", product_id: p.id, name: p.name, unit_price: Number(d.price), score: 1,
        unit_cost: out.intent === "stock_in" ? (l.unit_cost || Number(d.cost) || null) : undefined });
      toast(`Added ${p.name}`); state.fixed = true; render();
    } catch (e) { toast(e.message); }
  });
  render();
  speak(out.reply, out.lang);
}

function undoTimer(box, entryId) {
  let left = UNDO_SECONDS;
  const btn = box.querySelector("[data-undo]");
  const tick = setInterval(() => {
    left -= 1;
    if (left <= 0) { clearInterval(tick); btn?.remove(); return; }
    if (btn) btn.textContent = `Undo (${left})`;
  }, 1000);
  btn?.addEventListener("click", async () => {
    clearInterval(tick);
    const r = await api("/api/undo", { entry_id: entryId, lang: lastLang });
    box.innerHTML = `↩ ${esc(r.reply)}`; speak(r.reply, lastLang);
  });
}

function tableCard(out) {
  const cols = out.columns || Object.keys(out.table?.[0] || {});
  const money = new Set(["sales", "profit", "locked", "profit_30d"]);
  const label = { name: "Item", qty: "Sold", sales: "Sales", profit: "Profit", stock: "Stock", locked: "Cash stuck", unsold_days: "Days unsold",
    days_left: "Days left", order: "Order", profit_30d: "Profit 30d", bills: "Bills" };
  const rows = (out.table || []).map((r) => `<tr>${cols.map((c) => `<td class="${c === "name" ? "" : "n"}">${money.has(c) ? rs(r[c]) : esc(r[c])}</td>`).join("")}</tr>`).join("");
  bot(`<div class="reply">${esc(out.reply)}</div>${rows ? `<table class="lines"><tr>${cols.map((c) => `<th class="${c === "name" ? "" : "n"}">${label[c] || c}</th>`).join("")}</tr>${rows}</table>` : ""}
    ${out.note ? `<span class="hint">${esc(out.note)}</span>` : ""}${out.total_locked ? `<div class="total"><span>Total stuck</span><span>${rs(out.total_locked)}</span></div>` : ""}`);
  speak(out.reply, out.lang);
}

function dealCard(out) {
  const d = out.deal;
  if (!d) { bot(`<div class="reply">${esc(out.reply)}</div>`); return speak(out.reply, out.lang); }
  const el = bot(`<div class="reply">${esc(out.reply)}</div>
    <table class="lines"><tr><th>Deal</th><th class="n">Was</th><th class="n">Now</th></tr>
    <tr><td>${esc(d.name)}<span class="hint">keeps ${d.margin}% margin</span></td><td class="n">${rs(d.was)}</td><td class="n"><b>${rs(d.price)}</b></td></tr>
    <tr><td>${esc(d.name)} + ${esc(d.bundle_with)}<span class="hint">bundle with a fast seller</span></td><td class="n">${rs(d.bundle_was)}</td><td class="n"><b>${rs(d.bundle_price)}</b></td></tr></table>
    <div class="acts"><button class="go" data-single>Publish ${rs(d.price)}</button><button class="go" data-bundle>Publish bundle ${rs(d.bundle_price)}</button></div><div class="state" data-state></div>`);
  const publish = async (bundle) => {
    const body = bundle ? { title: `${d.name} + ${d.bundle_with}`, price: d.bundle_price, product_ids: d.bundle_ids, lang: out.lang }
                        : { title: d.name, price: d.price, product_ids: [d.product_id], lang: out.lang };
    const r = await api("/api/deals", body);
    el.querySelector(".acts").remove();
    el.querySelector("[data-state]").textContent = `✓ ${r.reply}`;
    speak(r.reply, out.lang);
  };
  el.querySelector("[data-single]").onclick = () => publish(false);
  el.querySelector("[data-bundle]").onclick = () => publish(true);
  pending = { yes: () => publish(false), no: () => { pending = null; } };
  speak(out.reply, out.lang);
}

// --- offline queue ---------------------------------------------------------------------------------------------------
function queue(body) {
  try { const q = JSON.parse(localStorage.getItem("picoq-queue") || "[]"); q.push(body); localStorage.setItem("picoq-queue", JSON.stringify(q)); } catch (e) { /* storage blocked */ }
}
async function flush() {
  let q = [];
  try { q = JSON.parse(localStorage.getItem("picoq-queue") || "[]"); } catch (e) { return; }
  const left = [];
  for (const body of q) { try { await api("/api/save", body); } catch (e) { left.push(body); } }
  try { localStorage.setItem("picoq-queue", JSON.stringify(left)); } catch (e) { /* ignore */ }
  if (q.length && !left.length) toast(`Synced ${q.length} saved entr${q.length === 1 ? "y" : "ies"}`);
}
window.addEventListener("online", flush);

// --- listening -------------------------------------------------------------------------------------------------------
// Tap the mic once: it keeps listening, shows the words as they come, and sends each sentence when the speaker pauses.
// Tap again to stop. It pauses while Picoq is speaking, so it doesn't hear itself.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const mic = $("mic");
let listening = false, rec = null, speaking = false;

function live(text) { const el = $("live"); el.hidden = !text; el.textContent = text || ""; }

function browserRec(continuousMode) {
  const r = new Recognition();
  r.lang = BCP[listenLang];
  r.interimResults = true;
  r.continuous = true;
  r.maxAlternatives = 1;
  r.onresult = (ev) => {
    let interim = "";
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      const res = ev.results[i];
      if (res.isFinal) { live(""); heard(res[0].transcript, res[0].confidence || 0.9, continuousMode, listenLang); }
      else interim += res[0].transcript;
    }
    if (interim) live("🎙️ " + interim);
  };
  r.onerror = (ev) => {
    if (ev.error === "not-allowed" || ev.error === "service-not-allowed") { toast("Allow the microphone for this page, then tap the mic again."); stopListening(); }
    else if (ev.error === "network") toast("Voice needs an internet connection (Chrome sends speech to Google).");
    else if (ev.error === "language-not-supported") toast("This browser can't listen in that language. Use Chrome.");
  };
  r.onend = () => { if (listening && !speaking && rec === r) { try { r.start(); } catch (e) { /* already starting */ } } };
  return r;
}

// With SARVAM_API_KEY: record, cut at each pause (1.2 s of quiet after speech), send each piece for text.
let media = null;
async function sarvamListen() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext(), src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser();
  an.fftSize = 1024; src.connect(an);
  const buf = new Uint8Array(an.fftSize);
  let recorder = null, chunks = [], voiced = false, quietSince = 0;
  const startPiece = () => { chunks = []; voiced = false; recorder = new MediaRecorder(stream); recorder.ondataavailable = (e) => chunks.push(e.data); recorder.onstop = sendPiece; recorder.start(); };
  const sendPiece = async () => {
    const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
    if (listening) startPiece();
    if (!voiced || blob.size < 2000) return;
    live("…");
    const form = new FormData(); form.append("audio", blob, "speech.webm"); form.append("lang_code", listenLang);
    try { const r = await api("/api/stt", null, form); live(""); if (r.text) heard(r.text, 0.9, "talk", r.lang || listenLang); }
    catch (e) { live(""); toast("Speech service: " + e.message); }
  };
  const tick = () => {
    if (!listening) return;
    an.getByteTimeDomainData(buf);
    let sum = 0; for (const v of buf) sum += (v - 128) ** 2;
    const loud = Math.sqrt(sum / buf.length) > 6 && !speaking;
    const now = performance.now();
    if (loud) { voiced = true; quietSince = 0; live("🎙️ …"); }
    else if (voiced) { quietSince = quietSince || now; if (now - quietSince > 1200 && recorder.state === "recording") recorder.stop(); }
    requestAnimationFrame(tick);
  };
  startPiece(); tick();
  media = { stop: () => { try { recorder.state === "recording" && recorder.stop(); } catch (e) {} stream.getTracks().forEach((t) => t.stop()); ctx.close(); } };
}

async function startListening() {
  if (listening) return;
  if (!keys.sarvam && !Recognition) { toast("Voice needs Chrome. You can type instead."); return; }
  listening = true;
  mic.classList.add("on"); mic.setAttribute("aria-pressed", "true"); $("micnote").textContent = "Listening · tap to stop";
  speechSynthesis?.cancel();
  try {
    if (keys.sarvam && window.MediaRecorder) await sarvamListen();
    else { rec = browserRec("talk"); rec.start(); }
  } catch (e) { toast("Mic blocked: " + e.message); stopListening(); }
}

function stopListening() {
  listening = false;
  mic.classList.remove("on"); mic.setAttribute("aria-pressed", "false"); $("micnote").textContent = "Tap to talk";
  live("");
  if (rec) { const r = rec; rec = null; try { r.stop(); } catch (e) {} }
  if (media) { media.stop(); media = null; }
}

// pause listening while Picoq speaks, then pick up again
function speakingNow(on) {
  speaking = on;
  if (!rec) return;
  if (on) { try { rec.abort(); } catch (e) {} }
  else if (listening) { try { rec.start(); } catch (e) {} }
}

mic.addEventListener("click", () => (listening ? stopListening() : startListening()));

let counterRec = null;
$("counter").addEventListener("change", (e) => {
  if (e.target.checked) {
    if (!Recognition) { toast("Counter listening needs Chrome."); e.target.checked = false; return; }
    stopListening();
    counterRec = browserRec("counter");
    counterRec.onend = () => { if ($("counter").checked) { try { counterRec.start(); } catch (err) {} } };   // keep listening
    counterRec.start();
    $("countertag").textContent = "Only items and amounts are kept.";
  } else {
    if (counterRec) { counterRec.onend = null; counterRec.stop(); counterRec = null; }
    $("countertag").textContent = "";
  }
});

// --- typing, photos, buttons -----------------------------------------------------------------------------------------
$("typed").addEventListener("submit", (e) => { e.preventDefault(); const t = $("text").value; $("text").value = ""; heard(t); });
$("photo").addEventListener("change", async (e) => {
  const file = e.target.files[0]; if (!file) return;
  me("📷 Bill photo");
  const form = new FormData(); form.append("photo", file); form.append("lang_code", listenLang);
  try { const out = await api("/api/bill", null, form); out.intent === "sale" ? entryCard(out) : bot(`<div class="reply">${esc(out.reply)}</div>`); }
  catch (err) {
    bot(`<div class="reply warn">${err.data?.error === "key_not_set" ? "Bill photos need ANTHROPIC_API_KEY (key not set). Speak or type the sale instead." : esc(err.message)}</div>`);
  }
  e.target.value = "";
});
const langButtons = document.querySelectorAll(".langs button");
const showLang = () => langButtons.forEach((x) => x.setAttribute("aria-checked", x.dataset.lang === listenLang));
langButtons.forEach((b) => b.addEventListener("click", () => {
  listenLang = b.dataset.lang; lastLang = listenLang; showLang();
  try { localStorage.setItem("picoq-lang", listenLang); } catch (e) { /* storage blocked */ }
  if (listening) { stopListening(); startListening(); }   // listen in the new language straight away
  toast("Listening in " + b.textContent);
}));
showLang();
const QUESTIONS = { profit: "What made me the most money this month?", stuck: "What's stuck?", reorder: "What should I reorder?", today: "How much did I sell today?" };
document.querySelectorAll(".ask button").forEach((b) => b.addEventListener("click", () => heard(b.dataset.say || QUESTIONS[b.dataset.ask])));
$("examples").innerHTML = EXAMPLES.map((t) => `<button>${esc(t)}</button>`).join("");
$("examples").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) heard(b.textContent); });

(async () => {
  try {
    const s = await api("/api/status");
    keys = s.keys;
    $("keys").innerHTML = `Speech: <b>${keys.sarvam ? "Sarvam AI" : "browser (Chrome)"}</b> · Bill photos: <b>${keys.anthropic ? "on" : "key not set"}</b> · ${s.products} products`;
  } catch (e) { $("keys").textContent = "Server not reachable."; }
  flush();
})();
