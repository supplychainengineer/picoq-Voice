// Record an entry by voice or text, then review it before saving.
const $ = (id) => document.getElementById(id);
const feed = $("feed");
const BCP = { kn: "kn-IN", te: "te-IN", hi: "hi-IN", en: "en-IN", "": "en-IN" };
const EXAMPLES = [
  ["Record a sale", "eradu Colgate ondu Lux 475 UPI"],
  ["Add stock", "Received 20 Colgate at 82 each"],
  ["Ask about profit", "What made me the most money this month?"],
];
const LOW_CONFIDENCE = 0.6;
const CONFIRM = { en: "Total {t}. Save?", kn: "ಒಟ್ಟು {t}. ಸೇವ್ ಮಾಡಲೇ?", te: "మొత్తం {t}. సేవ్ చేయనా?", hi: "कुल {t}. सेव करूँ?" };
const UNDO_SECONDS = 10;
let listenLang = "kn";    // what the mic listens for: Kannada by default; the language buttons change it
try { listenLang = localStorage.getItem("picoq-lang") || "kn"; } catch (e) { /* storage blocked */ }
let lastLang = "en";
let keys = { sarvam: false, anthropic: false };
let pending = null;       // the card waiting for "yes" / Save

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const number = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const rs = (n) => "₹" + number.format(n);

async function api(path, body, form) {
  const opts = form ? { method: "POST", body: form } : body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((issue) => issue.msg).join(". ") : data.detail;
    const error = new Error(detail || data.error || r.statusText);
    error.data = data;
    error.status = r.status;
    throw error;
  }
  return data;
}

function toast(text, ms = 2600) {
  const t = $("toast"); t.textContent = text; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => (t.hidden = true), ms);
}

const workspace = $("workspace");
const viewResults = $("view-results");
let responseTrigger;
$("close-workspace").addEventListener("click", () => {
  workspace.hidden = true;
  viewResults.hidden = false;
  (responseTrigger?.isConnected && !workspace.contains(responseTrigger) ? responseTrigger : $("text")).focus();
});
viewResults.addEventListener("click", () => {
  workspace.hidden = false;
  viewResults.hidden = true;
  showResponse(feed.querySelector(".bot:last-of-type") || $("workspace-title"));
});

function showResponse(el) {
  if (workspace.hidden) return;
  el.focus({ preventScroll: true });
  el.scrollIntoView({ block: "nearest" });
}

function me(text, grey) {
  if (workspace.hidden) responseTrigger = document.activeElement;
  workspace.hidden = false;
  viewResults.hidden = true;
  const el = document.createElement("div");
  el.className = "msg me";
  el.innerHTML = grey ? `<span class="grey">${esc(text)}</span>` : esc(text);
  feed.appendChild(el);
}

function bot(html) {
  const el = document.createElement("div");
  el.className = "msg bot";
  el.tabIndex = -1;
  el.innerHTML = html;
  feed.appendChild(el);
  requestAnimationFrame(() => showResponse(el));
  return el;
}

// --- speaking back ---------------------------------------------------------------------------------------------------
// The browser's voices load a moment after the page: keep the list fresh.
let voices = [];
const loadVoices = () => { try { voices = window.speechSynthesis?.getVoices() || []; } catch { voices = []; } };
loadVoices();
window.speechSynthesis?.addEventListener?.("voiceschanged", loadVoices);
const voiceFor = (code) => {
  const want = BCP[code] || "en-IN", short = want.split("-")[0];
  return voices.find((v) => v.lang === want) || voices.find((v) => v.lang.replace("_", "-").toLowerCase().startsWith(short + "-"))
    || voices.find((v) => v.lang.toLowerCase() === short);
};
let toldNoVoice = {};
let currentUtterance = null;   // kept so Chrome doesn't drop it half-way

async function speak(text, lang, textEn = "") {
  if (!text) return;
  if (keys.sarvam) {
    try {
      const { audio } = await api("/api/tts", { text, lang });
      if (audio) { const a = new Audio("data:audio/wav;base64," + audio); speakingNow(true); a.onended = a.onerror = () => speakingNow(false); return await a.play(); }
    } catch (e) { /* fall back to the browser's voice */ }
  }
  if (!("speechSynthesis" in window)) return;
  if (!voices.length) loadVoices();
  let say = text, code = lang || "en", voice = voiceFor(code);
  if (!voice && code !== "en") {
    // no Kannada / Telugu voice in this browser: say it in English rather than stay silent
    if (!toldNoVoice[code]) {
      toldNoVoice[code] = true;
      toast(`This browser has no ${{ kn: "Kannada", te: "Telugu", hi: "Hindi" }[code] || "voice for that language"} voice, so Picoq speaks in English. Add SARVAM_API_KEY for ${{ kn: "Kannada", te: "Telugu", hi: "Hindi" }[code] || "that language"} speech.`);
    }
    if (!textEn) return;
    say = textEn; code = "en"; voice = voiceFor("en");
  }
  const u = new SpeechSynthesisUtterance(say);
  u.lang = voice?.lang || BCP[code] || "en-IN";
  if (voice) u.voice = voice;
  u.onstart = () => speakingNow(true);
  u.onend = u.onerror = () => { speakingNow(false); currentUtterance = null; };
  currentUtterance = u;
  speechSynthesis.cancel();
  setTimeout(() => speechSynthesis.speak(u), 120);   // Chrome can swallow speech started right after cancel()
}

// --- what was heard -> a card ----------------------------------------------------------------------------------------
async function heard(text, confidence = 1, mode = "talk", spokenLang = "") {
  text = (text || "").trim();
  if (!text) return;
  const code = spokenLang || lastLang;   // typed text has no language: it's worked out from the words
  if (confidence < LOW_CONFIDENCE) {       // noisy counter: don't guess
    me(text, true);
    try {
      const out = await api("/api/understand", { text: "", lang: code });
      bot(`<div class="reply">${esc(out.reply)}</div><span class="hint">Try again or type your entry.</span>`);
      return speak(out.reply, code, out.reply_en);
    } catch {
      return bot('<div class="reply warn">I couldn’t make that out. Try again when you’re connected.</div>');
    }
  }
  let out;
  try { out = await api("/api/understand", { text, lang: spokenLang, mode }); }
  catch (e) {
    me(text);
    const down = e instanceof TypeError;   // the browser couldn't connect at all: the server isn't running
    return bot(down
      ? `<div class="reply warn">Picoq’s server isn’t answering.</div><span class="hint">In the terminal, run <b>docker compose up</b> in the picoq-Voice folder and keep that window open, then reload this page.</span>`
      : `<div class="reply warn">Picoq couldn’t answer: ${esc(e.message)}</div>`);
  }
  if (out.intent === "ignored") return;       // counter talk that wasn't a sale
  lastLang = out.lang || lastLang;
  me(text);
  if (out.intent === "yes" || out.intent === "no") {
    if (pending?.[out.intent]) return pending[out.intent]();
    const message = pending ? "Review the highlighted items or total before saving." : "There’s no draft waiting for confirmation.";
    return bot(`<div class="reply">${message}</div>`);
  }
  if (out.intent === "sale" || out.intent === "stock_in") return entryCard(out);
  if (out.intent.startsWith("ask_")) return tableCard(out);
  if (out.intent === "clear") return dealCard(out);
  if (out.intent === "undo" && out.undone) refreshDashboard();
  bot(`<div class="reply">${esc(out.reply || "")}</div>`);
  speak(out.reply, out.lang, out.reply_en);
}

function entryCard(out) {
  const el = bot("");
  const state = { lines: out.lines.map((l) => ({ ...l })), total: out.total, payment: out.payment, mismatch: out.mismatch };
  let phase = "draft";
  let correcting = false;
  const render = () => {
    const ready = state.lines.length > 0 && state.lines.every((l) => l.status === "matched");
    const isSale = out.intent === "sale";
    const usesCurrentCost = !isSale && state.lines.some((line) => !line.unit_cost);
    const rows = state.lines.map((l, i) => {
      if (l.status === "matched") {
        const unit = isSale ? l.unit_price : l.unit_cost;
        const hint = l.heard && l.score < 0.99 ? `<span class="hint">heard “${esc(l.heard)}” → ${esc(l.name)}</span>` : "";
        return `<tr><td>${esc(l.name)}${hint}</td><td class="n">${l.qty}</td><td class="n">${unit == null ? "—" : rs(unit)}</td><td class="n">${unit == null ? "" : rs(unit * l.qty)}</td></tr>`;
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
      foot = `<div class="total"><span>Total${state.payment ? ` · ${esc(state.payment)}` : ""}</span><span data-total-display>${usesCurrentCost ? "Uses current cost" : rs(state.total)}</span></div>`;
      if (state.mismatch) {
        foot += `<div class="acts"><button class="pick" data-total="${state.mismatch.calc}">${rs(state.mismatch.calc)} (item total)</button><button class="pick" data-total="${state.mismatch.said}">${rs(state.mismatch.said)} (spoken total)</button><button data-cancel>Cancel</button></div>`;
      } else {
        foot += `<div class="acts"><button class="go" data-save>Save ${isSale ? "sale" : "stock"}</button><button data-cancel>Cancel</button></div>`;
      }
    } else {
      foot = '<div class="acts"><button data-cancel>Cancel</button></div>';
    }
    el.innerHTML = `<span class="tag">${isSale ? "Sale draft" : "Stock draft"}</span>
      <div class="reply">${esc(out.reply || "")}</div>
      <div class="table-wrap"><table class="lines">${head}${rows}</table></div>${foot}<div class="state" role="status" data-state></div>`;
    if (ready && state.fixed) {
      el.querySelector(".reply").textContent = usesCurrentCost
        ? "Review this delivery before saving."
        : (CONFIRM[out.lang] || CONFIRM.en).replace("{t}", rs(state.total));
    }
    confirmation.yes = ready && !state.mismatch ? save : null;
  };
  const closeDraft = (label) => {
    phase = "done";
    if (pending === confirmation) pending = null;
    if (el.contains(document.activeElement)) el.focus({ preventScroll: true });
    el.querySelector(".tag").textContent = label;
    el.querySelector(".reply").remove();
    el.querySelectorAll(".acts, .newform").forEach((controls) => controls.remove());
  };
  const save = async () => {
    if (phase !== "draft" || correcting || !confirmation.yes) return;
    phase = "saving";
    const body = { kind: out.intent, payment: state.payment, total: out.intent === "sale" ? state.total : undefined, heard: out.heard, lang: out.lang, source: out.source || "voice",
      lines: state.lines.map((l) => ({ product_id: l.product_id, qty: l.qty, unit_price: l.unit_price, unit_cost: l.unit_cost })) };
    const box = el.querySelector("[data-state]");
    if (!navigator.onLine) {
      if (queue(body)) {
        closeDraft("Saved on this device");
        box.textContent = "Queued to sync when you’re back online.";
      } else {
        phase = "draft";
        box.innerHTML = '<span class="warn">Couldn’t save on this device. Keep this draft open and try again when you reconnect.</span>';
      }
      return;
    }
    const buttons = el.querySelectorAll("button");
    buttons.forEach((button) => { button.disabled = true; });
    box.textContent = "Saving…";
    try {
      const res = await api("/api/save", body);
      closeDraft(out.intent === "sale" ? "Sale saved" : "Stock saved");
      el.querySelector("[data-total-display]").textContent = rs(res.total);
      const stock = Object.entries(res.stock).map(([n, s]) => `${n}: ${s}`).join(" · ");
      box.innerHTML = `${esc(res.reply)} <button data-undo>Undo (${UNDO_SECONDS})</button><span class="hint">Stock now ${esc(stock)}</span>`;
      speak(res.reply, out.lang, res.reply_en);
      undoTimer(box, res.entry_id, out.lang);
      refreshDashboard();
    } catch (e) {
      phase = "draft";
      buttons.forEach((button) => { button.disabled = false; });
      const message = e.status < 500
        ? `Couldn’t save: ${e.message}`
        : "Couldn’t confirm the save. Check recent activity before trying again.";
      box.innerHTML = `<span class="warn">${esc(message)}</span>`;
      refreshDashboard();
    }
  };
  const cancel = () => {
    if (phase !== "draft" || correcting) return;
    closeDraft("Draft cancelled");
    el.querySelector("[data-state]").textContent = "No changes were made to stock.";
  };
  const confirmation = { yes: null, no: cancel };
  el.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b || phase !== "draft" || correcting) return;
    if (b.hasAttribute("data-save")) return save();
    if (b.hasAttribute("data-cancel")) return cancel();
    if (b.dataset.total) {   // the owner settled the total
      state.chosenTotal = Number(b.dataset.total); state.mismatch = null; state.fixed = true;
      render();
      return el.querySelector("[data-save]")?.focus();
    }
    if (b.dataset.pick) {
      const l = state.lines[b.dataset.line];
      correcting = b.disabled = true;
      try {
        const p = (await api("/api/products")).products.find((x) => x.id === Number(b.dataset.pick));
        if (!p) throw new Error("Product is no longer available.");
        const learnt = await api("/api/learn", { heard: l.heard, product_id: p.id, lang: out.lang });
        Object.assign(l, { status: "matched", product_id: p.id, name: p.name, unit_price: p.price, unit_cost: l.unit_cost ?? (out.intent === "stock_in" ? p.cost : undefined), score: 1 });
        toast(learnt.reply);
        state.fixed = true;
        render();
        (el.querySelector("[data-save]") || el).focus();
      } catch (e) {
        toast(e.message);
      } finally {
        correcting = b.disabled = false;
      }
      return;
    }
    if (b.dataset.new) {
      const i = b.dataset.line, l = state.lines[i];
      el.querySelector(`[data-form="${i}"]`).innerHTML = `<form class="newform" data-newform="${i}">
        <input name="name" value="${esc(l.heard)}" required aria-label="Product name">
        <input name="price" type="number" min="1" step="0.5" placeholder="Selling price ₹" required aria-label="Selling price">
        <input name="cost" type="number" min="1" step="0.5" placeholder="Cost ₹ (optional)" aria-label="Cost price">
        <button class="go">Add product</button></form>`;
      el.querySelector(`[data-form="${i}"] input`).focus();
    }
  });
  el.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (phase !== "draft" || correcting) return;
    const f = ev.target, l = state.lines[f.dataset.newform];
    const d = Object.fromEntries(new FormData(f));
    const button = f.querySelector("button");
    correcting = button.disabled = true;
    try {
      const p = await api("/api/products", { name: d.name, price: Number(d.price), cost: d.cost ? Number(d.cost) : null, heard: l.heard });
      Object.assign(l, { status: "matched", product_id: p.id, name: p.name, unit_price: Number(d.price), score: 1,
        unit_cost: out.intent === "stock_in" ? (l.unit_cost || Number(d.cost) || null) : undefined });
      toast(`Added ${p.name}`); state.fixed = true; render();
      (el.querySelector("[data-save]") || el).focus();
      refreshDashboard();
    } catch (e) { toast(e.message); }
    finally { correcting = button.disabled = false; }
  });
  render();
  pending = confirmation;
  speak(out.reply, out.lang, out.reply_en);
}

function undoTimer(box, entryId, code) {
  let left = UNDO_SECONDS;
  const btn = box.querySelector("[data-undo]");
  const tick = setInterval(() => {
    left -= 1;
    if (left <= 0) { clearInterval(tick); btn?.remove(); return; }
    if (btn) btn.textContent = `Undo (${left})`;
  }, 1000);
  btn?.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      const r = await api("/api/undo", { entry_id: entryId, lang: code });
      clearInterval(tick);
      box.textContent = r.reply;
      refreshDashboard();
      speak(r.reply, code, r.reply_en);
    } catch (e) {
      toast(`Couldn’t undo: ${e.message}`);
      btn.disabled = false;
    }
  });
}

function tableCard(out) {
  const cols = out.columns || Object.keys(out.table?.[0] || {});
  const money = new Set(["sales", "profit", "locked", "profit_30d", "price"]);
  const label = { name: "Item", qty: "Sold", sales: "Sales", profit: "Profit", stock: "Stock", locked: "Cash stuck", unsold_days: "Days unsold",
    days_left: "Days left", order: "Order", profit_30d: "Profit 30d", bills: "Bills", price: "Price", day: "Day" };
  const rows = (out.table || []).map((r) => `<tr>${cols.map((c) => `<td class="${c === "name" ? "" : "n"}">${money.has(c) ? rs(r[c]) : esc(r[c])}</td>`).join("")}</tr>`).join("");
  bot(`<div class="reply">${esc(out.reply)}</div>${rows ? `<div class="table-wrap"><table class="lines"><tr>${cols.map((c) => `<th class="${c === "name" ? "" : "n"}">${esc(label[c] || c)}</th>`).join("")}</tr>${rows}</table></div>` : ""}
    ${out.note ? `<span class="hint">${esc(out.note)}</span>` : ""}${out.total_locked ? `<div class="total"><span>Total stuck</span><span>${rs(out.total_locked)}</span></div>` : ""}`);
  speak(out.reply, out.lang, out.reply_en);
}

// After publishing: live on Picoq Local (with a QR that opens the WhatsApp bot on this shop's deals), or saved here only.
function liveDeal(r) {
  if (!r.live) return `<b>${esc(r.reply)}</b><span class="hint warn">${esc(r.live_error || "")}</span>`;
  const where = `<b>${esc(r.reply)}</b><span class="hint">Live on Picoq at ${esc(r.shop)}${r.ends_on ? ` until ${esc(r.ends_on)}` : ""}</span>`;
  if (!r.qr) return where + `<span class="hint warn">QR: ${esc(r.qr_error || "not available")}</span>`;
  return where + `<a class="deal-qr" href="${esc(r.whatsapp)}" target="_blank" rel="noopener">
    <img src="${esc(r.qr)}" alt="QR code: open this deal in Picoq on WhatsApp" width="220" height="220">
    <span>Scan to see it on WhatsApp</span></a>`;
}

function dealCard(out) {
  const d = out.deal;
  if (!d) { bot(`<div class="reply">${esc(out.reply)}</div>`); return speak(out.reply, out.lang, out.reply_en); }
  const el = bot(`<div class="reply">${esc(out.reply)}</div>
    <div class="table-wrap"><table class="lines"><tr><th>Deal</th><th class="n">Was</th><th class="n">Now</th></tr>
    <tr><td>${esc(d.name)}<span class="hint">keeps ${d.margin}% margin</span></td><td class="n">${rs(d.was)}</td><td class="n"><b>${rs(d.price)}</b></td></tr>
    <tr><td>${esc(d.name)} + ${esc(d.bundle_with)}<span class="hint">bundle with a fast seller</span></td><td class="n">${rs(d.bundle_was)}</td><td class="n"><b>${rs(d.bundle_price)}</b></td></tr></table></div>
    <div class="acts"><button class="go" data-single>Publish ${rs(d.price)}</button><button data-bundle>Publish bundle ${rs(d.bundle_price)}</button><button data-cancel>Cancel</button></div><div class="state" data-state></div>`);
  let busy = false;
  const box = el.querySelector("[data-state]");
  const controls = el.querySelector(".acts");
  const close = () => {
    if (pending === confirmation) pending = null;
    controls.remove();
  };
  const publish = async (bundle) => {
    if (busy || !controls.isConnected) return;
    busy = true;
    const buttons = controls.querySelectorAll("button");
    buttons.forEach((button) => { button.disabled = true; });
    box.textContent = "Publishing…";
    const body = bundle ? { title: `${d.name} + ${d.bundle_with}`, price: d.bundle_price, product_ids: d.bundle_ids, lang: out.lang }
                        : { title: d.name, price: d.price, product_ids: [d.product_id], lang: out.lang };
    try {
      const r = await api("/api/deals", body);
      close();
      box.innerHTML = liveDeal(r);
      speak(r.reply, out.lang, r.reply_en);
    } catch (e) {
      box.innerHTML = `<span class="warn">Couldn’t publish: ${esc(e.message)}</span>`;
      buttons.forEach((button) => { button.disabled = false; });
    } finally {
      busy = false;
    }
  };
  const cancel = () => {
    if (busy || !controls.isConnected) return;
    close();
    box.textContent = "Deal draft cancelled.";
  };
  el.querySelector("[data-single]").onclick = () => publish(false);
  el.querySelector("[data-bundle]").onclick = () => publish(true);
  el.querySelector("[data-cancel]").onclick = cancel;
  const confirmation = { yes: () => publish(false), no: cancel };
  pending = confirmation;
  speak(out.reply, out.lang, out.reply_en);
}

// --- orders from AI agents ------------------------------------------------------------------------------------------
// An agent (Claude, through the MCP tool request_order) asks the shop to hold items for pickup. The request is read
// aloud; "haudu" / Accept records the sale, "illa" / Decline refuses it. Unanswered requests expire after 10 minutes.
const orderCards = new Map();   // order id -> { el, confirmation, done }

function orderCard(o) {
  workspace.hidden = false;
  viewResults.hidden = true;
  const rows = o.items.map((l) => `<tr><td>${esc(l.name)}</td><td class="n">${l.qty}</td><td class="n">${rs(l.price)}</td><td class="n">${rs(l.price * l.qty)}</td></tr>`).join("");
  const el = bot(`<span class="tag order-tag">Agent order · pickup</span><div class="reply">${esc(o.reply)}</div>
    <div class="table-wrap"><table class="lines"><tr><th>Item</th><th class="n">Qty</th><th class="n">Price</th><th class="n">Amount</th></tr>${rows}</table></div>
    <div class="total"><span>Pay at the counter</span><span>${rs(o.total)}</span></div>
    <span class="hint">Asked by an AI assistant for a customer. No payment taken, no name or number shared. Expires in 10 minutes.</span>
    <div class="acts"><button class="go" data-accept>Accept</button><button data-decline>Decline</button></div><div class="state" role="status" data-state></div>`);
  const card = { el, done: false };
  const box = el.querySelector("[data-state]");
  const controls = el.querySelector(".acts");
  let busy = false;
  const finish = (text) => {
    card.done = true;
    if (pending === card.confirmation) pending = null;
    controls.remove();
    box.textContent = text;
  };
  const decide = async (how) => {
    if (busy || card.done) return;
    busy = true;
    controls.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    try {
      const r = await api(`/api/orders/${o.id}/${how}`, { lang: lastLang });
      finish(r.reply);
      speak(r.reply, lastLang, r.reply_en);
      if (r.ok && how === "accept") refreshDashboard();
    } catch (e) {
      box.innerHTML = `<span class="warn">Couldn’t answer: ${esc(e.message)}</span>`;
      controls.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    } finally {
      busy = false;
    }
  };
  el.querySelector("[data-accept]").onclick = () => decide("accept");
  el.querySelector("[data-decline]").onclick = () => decide("decline");
  card.confirmation = { yes: () => decide("accept"), no: () => decide("decline") };
  card.expire = () => finish("No longer waiting: expired, or answered on another screen.");
  if (!pending) pending = card.confirmation;   // don't take "yes" away from a draft the owner is confirming
  orderCards.set(o.id, card);
  speak(o.reply, lastLang, o.reply_en);
}

async function pollOrders() {
  try {
    const { orders } = await api(`/api/orders/pending?lang_code=${encodeURIComponent(lastLang)}`);
    const waiting = new Set(orders.map((o) => o.id));
    for (const o of orders) if (!orderCards.has(o.id)) orderCard(o);
    for (const [id, card] of orderCards) {
      if (!card.done && !waiting.has(id)) card.expire();
      if (!card.done && !pending) pending = card.confirmation;   // the owner finished another card: this one's next
    }
  } catch { /* offline: try again next tick */ }
}
setInterval(pollOrders, 4000);
pollOrders();

// --- offline queue ---------------------------------------------------------------------------------------------------
const QUEUE_KEY = "picoq-queue";
let flushing = false;
const queued = () => JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
function queue(body) {
  try {
    localStorage.setItem(QUEUE_KEY, JSON.stringify([...queued(), body]));
    return true;
  } catch {
    return false;
  }
}

async function flush() {
  if (flushing || !navigator.onLine) return;
  flushing = true;
  let synced = 0;
  try {
    for (const body of queued()) {
      await api("/api/save", body);
      synced += 1;
      localStorage.setItem(QUEUE_KEY, JSON.stringify(queued().slice(1)));
    }
  } catch (e) {
    toast(`Couldn’t sync queued entries: ${e.message}`);
  } finally {
    flushing = false;
    if (synced) refreshDashboard();
  }
}

// --- listening -------------------------------------------------------------------------------------------------------
// Tap the mic once: it keeps listening in the chosen language, shows the words as they come, and sends each sentence
// when the speaker pauses. Tap again to stop. It pauses while Picoq is speaking, so it doesn't hear itself.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const mic = $("mic");
let listening = false, rec = null, counterRec = null, speaking = false, media = null;

function live(text) { const el = $("live"); el.hidden = !text; el.textContent = text || ""; }

function showMic(on) {
  mic.classList.toggle("on", on);
  mic.setAttribute("aria-pressed", on);
  $("micnote").textContent = on ? "Listening · tap to stop" : "Tap to talk";
}

function browserRec(mode) {
  const r = new Recognition();
  r.lang = BCP[listenLang];
  r.interimResults = true;
  r.continuous = true;
  r.maxAlternatives = 1;
  r.onresult = (ev) => {
    let interim = "";
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      const res = ev.results[i];
      if (res.isFinal) { live(""); heard(res[0].transcript, res[0].confidence || 0.9, mode, listenLang); }
      else interim += res[0].transcript;
    }
    if (interim) live(interim);
  };
  r.onerror = (ev) => {
    if (ev.error === "aborted" || ev.error === "no-speech") return;
    if (["not-allowed", "service-not-allowed"].includes(ev.error)) { toast("Allow microphone access in your browser, then tap the mic again."); stopListening(); stopCounter(); }
    else if (ev.error === "network") toast("Voice needs an internet connection: Chrome sends speech to Google to turn it into text.");
    else if (ev.error === "language-not-supported") toast("This browser can’t listen in that language. Use Chrome.");
  };
  r.onend = () => {   // Chrome stops after a silence: keep going while the mic is on
    const keep = (r === rec && listening) || (r === counterRec && $("counter").checked);
    if (keep && !speaking) { try { r.start(); } catch (e) { /* already starting */ } }
  };
  r.start();
  return r;
}

// With SARVAM_API_KEY: record, cut at each pause (1.2 s of quiet after speech), and send each piece for text.
async function sarvamListen() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext(), an = ctx.createAnalyser();
  ctx.createMediaStreamSource(stream).connect(an);
  an.fftSize = 1024;
  const buf = new Uint8Array(an.fftSize);
  let recorder = null, chunks = [], voiced = false, quietSince = 0;
  const startPiece = () => {
    chunks = []; voiced = false; quietSince = 0;
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = sendPiece;
    recorder.start();
  };
  const sendPiece = async () => {
    const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
    const wasVoiced = voiced;
    if (listening) startPiece();
    if (!wasVoiced || blob.size < 2000) return;
    live("…");
    const form = new FormData(); form.append("audio", blob, "speech.webm"); form.append("lang_code", listenLang);
    try {
      const result = await api("/api/stt", null, form);
      live("");
      if (result.text) heard(result.text, 0.9, "talk", result.lang || listenLang);
    } catch { live(""); toast("Speech service unavailable. Try again or type your entry."); }
  };
  const tick = () => {
    if (!listening) return;
    an.getByteTimeDomainData(buf);
    let sum = 0; for (const v of buf) sum += (v - 128) ** 2;
    const loud = Math.sqrt(sum / buf.length) > 6 && !speaking;
    const now = performance.now();
    if (loud) { voiced = true; quietSince = 0; live("Listening…"); }
    else if (voiced) {
      quietSince = quietSince || now;
      if (now - quietSince > 1200 && recorder.state === "recording") recorder.stop();
    }
    requestAnimationFrame(tick);
  };
  startPiece(); tick();
  media = { stop: () => { try { if (recorder.state === "recording") recorder.stop(); } catch {} stream.getTracks().forEach((t) => t.stop()); ctx.close(); } };
}

async function startListening() {
  if (listening) return;
  if (counterRec) stopCounter();
  const useSarvam = keys.sarvam && window.MediaRecorder && navigator.mediaDevices?.getUserMedia;
  if (!useSarvam && !Recognition) return toast("This browser doesn’t support voice input. Try Chrome or type your entry.");
  listening = true;
  showMic(true);
  window.speechSynthesis?.cancel();
  try {
    if (useSarvam) await sarvamListen();
    else rec = browserRec("talk");
  } catch {
    toast("Microphone unavailable. Check browser permissions or type your entry.");
    stopListening();
  }
}

function stopListening() {
  listening = false;
  showMic(false);
  live("");
  if (rec) { const r = rec; rec = null; try { r.stop(); } catch {} }
  if (media) { media.stop(); media = null; }
}

// pause the mic while Picoq speaks, then pick up again
function speakingNow(on) {
  speaking = on;
  for (const r of [rec, counterRec]) {
    if (!r) continue;
    if (on) { try { r.abort(); } catch {} }
    else { try { r.start(); } catch {} }
  }
}

mic.addEventListener("click", () => (listening ? stopListening() : startListening()));

function stopCounter() {
  $("counter").checked = false;
  $("countertag").textContent = "";
  if (counterRec) { const r = counterRec; counterRec = null; try { r.stop(); } catch {} }
}

$("counter").addEventListener("change", (e) => {
  if (!e.target.checked) return stopCounter();
  if (!Recognition) { stopCounter(); return toast("Counter listening needs Chrome."); }
  stopListening();
  try {
    counterRec = browserRec("counter");
    $("countertag").textContent = "Listening for sales. Review each one before saving.";
  } catch {
    stopCounter();
    toast("Counter listening couldn’t start. Check microphone access.");
  }
});

// --- typing, photos, buttons -----------------------------------------------------------------------------------------
$("typed").addEventListener("submit", (e) => { e.preventDefault(); const t = $("text").value; $("text").value = ""; heard(t); });
$("photo").addEventListener("change", async (e) => {
  const file = e.target.files[0]; if (!file) return;
  me("Bill photo");
  const form = new FormData(); form.append("photo", file); form.append("lang_code", listenLang);
  try { const out = await api("/api/bill", null, form); out.intent === "sale" ? entryCard(out) : bot(`<div class="reply">${esc(out.reply)}</div>`); }
  catch (err) {
    bot(`<div class="reply warn">${err.data?.error === "key_not_set" ? "Bill photos need ANTHROPIC_API_KEY (key not set). Speak or type the sale instead." : esc(err.message)}</div>`);
  }
  e.target.value = "";
});
const languageButtons = [...document.querySelectorAll(".langs button")];
function setLanguage(button, announce = false) {
  for (const option of languageButtons) {
    option.setAttribute("aria-pressed", option === button);
  }
  listenLang = button.dataset.lang || "kn";
  lastLang = listenLang;
  try { localStorage.setItem("picoq-lang", listenLang); } catch (e) { /* storage blocked */ }
  if (announce) {
    toast("Listening in " + button.textContent);
    if (listening) { stopListening(); startListening(); }   // switch language straight away
    if (counterRec) { stopCounter(); $("counter").checked = true; $("counter").dispatchEvent(new Event("change")); }
  }
}
for (const [index, button] of languageButtons.entries()) {
  button.addEventListener("click", () => setLanguage(button, true));
  button.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = languageButtons[(index + step + languageButtons.length) % languageButtons.length];
    setLanguage(next, true);
    next.focus();
  });
}
setLanguage(languageButtons.find((button) => button.dataset.lang === listenLang) || languageButtons[0]);

const QUESTIONS = { profit: "What made me the most money this month?", stuck: "What's stuck?", reorder: "What should I reorder?", today: "How much did I sell today?" };
$("examples").innerHTML = EXAMPLES.map(([label, text]) => `<button type="button" data-say="${esc(text)}" title="${esc(text)}">${esc(label)}</button>`).join("");
document.addEventListener("click", (e) => {
  const button = e.target.closest("button[data-say], button[data-ask]");
  if (button) heard(button.dataset.say || QUESTIONS[button.dataset.ask]);
});

const sidebar = document.querySelector(".sidebar");
const navToggle = $("nav-toggle");
function markActiveLink() {
  const current = window.location.hash || "#dashboard";
  for (const link of sidebar.querySelectorAll(".nav-link")) {
    const active = link.hash === current;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
window.addEventListener("hashchange", markActiveLink);
markActiveLink();

function setNavigation(expanded) {
  sidebar?.classList.toggle("expanded", expanded);
  navToggle?.setAttribute("aria-expanded", String(expanded));
}
navToggle?.addEventListener("click", () => setNavigation(!sidebar?.classList.contains("expanded")));
sidebar?.addEventListener("click", (e) => {
  if (e.target.closest("a")) setNavigation(false);
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (sidebar?.classList.contains("expanded")) {
    setNavigation(false);
    navToggle.focus();
  } else if (!workspace.hidden && workspace.contains(document.activeElement)) {
    $("close-workspace").click();
  }
});
$("record-sale")?.addEventListener("click", () => requestAnimationFrame(() => $("text").focus({ preventScroll: true })));

// Tilt the decorative shop scene on devices with a hover-capable pointer.
const scene = $("shop-scene");
if (scene) {
  const hero = scene.closest(".hero");
  const motion = window.matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
  let frame = 0;
  let pointerX;
  let pointerY;

  const resetScene = () => {
    cancelAnimationFrame(frame);
    frame = 0;
    scene.style.removeProperty("--scene-x");
    scene.style.removeProperty("--scene-y");
  };
  hero.addEventListener("pointermove", (event) => {
    if (!motion.matches || event.pointerType === "touch") return;
    pointerX = event.clientX;
    pointerY = event.clientY;
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      const bounds = hero.getBoundingClientRect();
      const x = (pointerX - bounds.left) / bounds.width - 0.5;
      const y = 0.5 - (pointerY - bounds.top) / bounds.height;
      scene.style.setProperty("--scene-x", `${(y * 12).toFixed(2)}deg`);
      scene.style.setProperty("--scene-y", `${(x * 16).toFixed(2)}deg`);
    });
  }, { passive: true });
  hero.addEventListener("pointerleave", resetScene);
  hero.addEventListener("pointercancel", resetScene);
  motion.addEventListener("change", resetScene);
}

// --- dashboard -------------------------------------------------------------------------------------------------------
const shopDate = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", weekday: "long", day: "numeric", month: "long" });
const dayLabel = new Intl.DateTimeFormat("en-IN", { timeZone: "UTC", weekday: "short" });
const salesDate = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" });
const salesTime = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit" });
const shopDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" });

function setConnection(label, online) {
  const element = $("connection");
  const dot = element.querySelector(".connection-dot");
  if (dot) element.replaceChildren(dot, label);
  else element.textContent = label;
  element.dataset.online = String(online);
}

function renderTrend(id, current, previous, format, hasSales) {
  $(`metric-${id}`).textContent = format(current);
  const trend = $(`trend-${id}`);
  const change = Math.round((current - previous) * 100) / 100;
  trend.classList.toggle("is-up", hasSales && change > 0);
  trend.classList.toggle("is-down", hasSales && change < 0);
  trend.textContent = !hasSales ? `Yesterday: ${format(previous)}`
    : change ? `${change > 0 ? "+" : "−"}${format(Math.abs(change))} vs yesterday` : "Same as yesterday";
}

function renderChart(days) {
  const largest = Math.max(0, ...days.map(({ revenue }) => revenue));
  const tickUnit = 10 ** Math.floor(Math.log10(largest || 100) - 0.5);
  const interval = Math.max(tickUnit, Math.ceil(largest / (3 * tickUnit)) * tickUnit);
  const max = 3 * interval;
  $("chart-total").textContent = rs(days.reduce((sum, { revenue }) => sum + revenue, 0));
  const axis = [3, 2, 1, 0].map((multiple) => `<span>${rs(interval * multiple)}</span>`).join("");
  const bars = days.map(({ date, revenue }, index) => {
    const today = index === days.length - 1;
    const label = today ? "Today" : dayLabel.format(new Date(date + "T00:00:00Z"));
    return `<li class="chart-day${today ? " is-today" : ""}" aria-label="${label}, ${rs(revenue)}" title="${label} · ${rs(revenue)}">
      <div class="chart-track" aria-hidden="true"><span class="chart-bar" style="--height:${Math.max(0, revenue) / max * 100}%"></span></div>
      <span class="chart-label" aria-hidden="true">${label}</span>
    </li>`;
  }).join("");
  $("chart").innerHTML = `<div class="chart-grid"><div class="chart-axis" aria-hidden="true">${axis}</div><ol class="chart-bars" aria-label="Daily sales for the last seven days">${bars}</ol></div>`;
}

function renderActivity(entries) {
  $("activity").innerHTML = entries.map((entry) => {
    const sale = entry.kind === "sale";
    const item = entry.items[0];
    const more = entry.items.length - 1;
    const description = item ? `${item.name}${item.qty === 1 ? "" : ` × ${number.format(item.qty)}`}${more ? ` + ${more} more` : ""}` : "Entry";
    const at = new Date(entry.at);
    const time = shopDay.format(at) === shopDay.format(new Date()) ? salesTime.format(at) : salesDate.format(at);
    const payment = entry.payment === "cash" ? "Cash" : entry.payment;
    const kind = sale ? "sale" : "stock in";
    const detail = [entry.sample ? `Sample ${kind}` : kind[0].toUpperCase() + kind.slice(1), payment, time].filter(Boolean).join(" · ");
    return `<li class="activity-row">
      <span class="activity-icon activity-${sale ? "sale" : "stock"}" aria-hidden="true"><svg class="icon"><use href="#${sale ? "i-up-right" : "i-box"}"></use></svg></span>
      <div class="activity-copy"><strong title="${esc(description)}">${esc(description)}</strong><small>${esc(detail)}</small></div>
      <strong class="activity-total">${rs(entry.total)}</strong>
    </li>`;
  }).join("") || '<li class="activity-empty">Your saved sales and stock entries will appear here.</li>';
}

let dashboardRequest = 0;
let dashboardLoaded = false;
async function refreshDashboard() {
  const request = ++dashboardRequest;
  try {
    const data = await api("/api/dashboard");
    if (request !== dashboardRequest) return;
    const { today, previous } = data;
    const hasSales = today.bills > 0;
    renderTrend("revenue", today.revenue, previous.revenue, rs, hasSales);
    renderTrend("bills", today.bills, previous.bills, (n) => number.format(n), hasSales);
    renderTrend("items", today.items, previous.items, (n) => number.format(n), hasSales);
    renderTrend("profit", today.profit, previous.profit, rs, hasSales);
    renderChart(data.days);
    renderActivity(data.recent);
    dashboardLoaded = true;
    setConnection("Online", true);
  } catch {
    if (request !== dashboardRequest) return;
    setConnection(navigator.onLine ? "Unavailable" : "Offline", false);
    if (!dashboardLoaded) {
      for (const id of ["revenue", "bills", "items", "profit"]) {
        $(`trend-${id}`).textContent = "Unavailable";
      }
      $("chart").querySelector(".panel-placeholder").textContent = "Sales trend unavailable.";
      $("activity").querySelector(".panel-placeholder").textContent = "Shop activity unavailable.";
    }
  }
}

$("dashboard-date").textContent = shopDate.format(new Date());
window.addEventListener("online", () => { refreshDashboard(); flush(); });
window.addEventListener("offline", () => { dashboardRequest += 1; setConnection("Offline", false); });
refreshDashboard();

(async () => {
  try {
    const s = await api("/api/status");
    keys = s.keys;
    $("keys").textContent = `Speech: ${keys.sarvam ? "Sarvam AI" : Recognition ? "browser" : "unsupported in this browser"} · Bill photos: ${keys.anthropic ? "enabled" : "key not set"}`;
  } catch (e) { $("keys").textContent = "Server not reachable."; }
  flush();
})();
