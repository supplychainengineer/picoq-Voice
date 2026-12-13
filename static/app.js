// Record an entry by voice or text, then review it before saving.
const $ = (id) => document.getElementById(id);
const feed = $("feed");
const BCP = { kn: "kn-IN", te: "te-IN", hi: "hi-IN", en: "en-IN", "": "en-IN" };
// Which of the demo's three businesses this page is (app/stores.py): kirana, barber or bakery
let store = "kirana";
try { store = localStorage.getItem("picoq-store") || "kirana"; } catch (e) { /* storage blocked */ }
let EXAMPLES = [
  ["Record a sale", "eradu Colgate ondu Lux 475 UPI"],
  ["Add stock", "Received 20 Colgate at 82 each"],
  ["Ask about profit", "What made me the most money this month?"],
];
const LOW_CONFIDENCE = 0.6;
const CONFIRM = { en: "Total {t}. Save?", kn: "ಒಟ್ಟು {t}. ಸೇವ್ ಮಾಡಲೇ?", te: "మొత్తం {t}. సేవ్ చేయనా?", hi: "कुल {t}. सेव करूँ?" };
const UNDO_SECONDS = 10;
// short read-back before anything is saved: "2 Maggi, ₹30. Confirm?"
const SHORT_CONFIRM = { en: "{x}. Confirm?", kn: "{x}. ಸರಿನಾ?", te: "{x}. సరేనా?", hi: "{x}. ठीक है?" };
const shortName = (name) => String(name || "").replace(/\s+\d+(\.\d+)?\s*(g|gm|gms|kg|ml|l|ltr|litre)\b.*$/i, "").trim() || name;
const newId = () => (window.crypto?.randomUUID?.() || `d${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`);
let listenLang = "kn";    // what the mic listens for: Kannada by default; the language buttons change it
try { listenLang = localStorage.getItem("picoq-lang") || "kn"; } catch (e) { /* storage blocked */ }
let lastLang = "en";
let keys = { sarvam: false, anthropic: false };
let pending = null;       // the card waiting for "yes" / Save
let lastSaid = "";        // what Picoq said last: sent along so a follow-up ("how much is that?") can be read

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const number = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const rs = (n) => "₹" + number.format(Math.abs(n) >= 100 ? Math.round(n) : n);   // ₹3,343 not ₹3,342.5; small prices keep paise

async function api(path, body, form) {
  const opts = form ? { method: "POST", body: form } : body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  opts.headers = { ...(opts.headers || {}), "X-Picoq-Store": store };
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

const phone = window.matchMedia("(max-width: 790px)");
function showResponse(el) {
  if (workspace.hidden) return;
  el.focus({ preventScroll: true });
  // on a phone the results are part of the page: bring the new card's top into view, under the header
  const asked = el.previousElementSibling?.classList.contains("me") ? el.previousElementSibling : el;   // keep what was said in view too
  (phone.matches ? asked : el).scrollIntoView({ block: phone.matches ? "start" : "nearest", behavior: phone.matches ? "smooth" : "auto" });
}

function me(text, grey) {
  if (workspace.hidden) responseTrigger = document.activeElement;
  workspace.hidden = false;
  viewResults.hidden = true;
  const el = document.createElement("div");
  el.className = "msg me";
  el.innerHTML = grey ? `<span class="grey">${esc(text)}</span>` : esc(text);
  feed.appendChild(el);
  return el;
}

// shown straight away while Picoq works it out (a hard sentence can take Claude a few seconds)
function thinking() {
  const el = document.createElement("div");
  el.className = "msg bot thinking";
  el.setAttribute("role", "status");
  el.innerHTML = '<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>Thinking…';
  feed.appendChild(el);
  requestAnimationFrame(() => showResponse(el));
  setMicState("thinking");
  return { done: () => { el.remove(); setMicState(); } };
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

let currentAudio = null, hush = 0, ttsLoading = 0;
// Hands-free: once the owner taps the mic on, it comes back after every reply, until they tap it off.
let handsFree = false;
async function speak(text, lang, textEn = "") {
  if (!text || listening || hush) return;      // a listening session is never interrupted, and never hears Picoq
  lastSaid = String(text).slice(0, 400);
  if (keys.sarvam) {
    try {
      ttsLoading += 1;
      let audio;
      try { ({ audio } = await api("/api/tts", { text, lang })); } finally { ttsLoading -= 1; }
      if (audio && !listening) {
        const a = new Audio("data:audio/wav;base64," + audio);
        currentAudio = a;
        speakingNow(true);
        a.onended = a.onerror = () => { speakingNow(false); if (currentAudio === a) currentAudio = null; };
        return await a.play();
      }
      if (listening) return;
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
  setTimeout(() => { if (!listening) speechSynthesis.speak(u); }, 120);   // Chrome can swallow speech started right after cancel()
}

// --- what was heard -> a card ----------------------------------------------------------------------------------------
async function heard(text, confidence = 1, mode = "talk", spokenLang = "") {
  text = (text || "").trim();
  if (!text) return;
  if (mode === "session") return sessionHeard(text, spokenLang);   // listening: collect quietly, never reply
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
  const mine = mode === "counter" ? null : me(text);   // counter talk shows only once it turns out to be a sale
  const wait = mode === "counter" ? { done() {} } : thinking();
  try { out = await api("/api/understand", { text, lang: spokenLang, mode, before: lastSaid, ...(here || {}) }); }
  catch (e) {
    wait.done();
    if (!mine) me(text);
    const down = e instanceof TypeError;   // the browser couldn't connect at all: the server isn't running
    return bot(down
      ? `<div class="reply warn">Picoq’s server isn’t answering.</div><span class="hint">In the terminal, run <b>docker compose up</b> in the picoq-Voice folder and keep that window open, then reload this page.</span>`
      : `<div class="reply warn">Picoq couldn’t answer: ${esc(e.message)}</div>`);
  }
  wait.done();
  if (out.intent === "ignored") { mine?.remove(); return; }       // counter talk that wasn't a sale
  lastLang = out.lang || lastLang;
  if (!mine) me(text);
  if (out.number != null && pending?.price?.(out.number)) return;   // the price for a new product, said out loud
  if (out.intent === "yes" || out.intent === "no") {
    if (pending?.[out.intent]) return pending[out.intent]();
    if (out.intent === "yes" && pending?.addNew) return pending.addNew();   // "ಸೇರಿಸಿ": add the unknown item
    const message = pending ? "Review the highlighted items or total before saving." : "There’s no draft waiting for confirmation.";
    return bot(`<div class="reply">${message}</div>`);
  }
  if (out.intent === "ask_bill" && pending?.readBack?.()) {   // the sale on screen isn't saved yet: its total is the answer
    const r = pending.readBack();
    bot(`<div class="reply">${esc(r.text)}</div><span class="hint">Not saved yet.</span>`);
    return speak(r.text, out.lang, r.en);
  }
  if (out.intent === "sale" || out.intent === "stock_in") return entryCard(out);
  if (out.intent.startsWith("ask_")) return tableCard(out);
  if (out.intent === "clear") return dealCard(out);
  if (out.intent === "price" || (out.intent === "new_product" && out.price)) return productCard(out);
  if (out.intent === "undo" && out.undone) refreshDashboard();
  bot(`<div class="reply">${esc(out.reply || "")}</div>`);
  speak(out.reply, out.lang, out.reply_en);
}

function entryCard(out) {
  const el = bot("");
  const state = { lines: out.lines.map((l) => ({ ...l })), total: out.total, payment: out.payment, mismatch: out.mismatch, editing: false, failed: false };
  const clientId = newId();   // the same id on every try: the server records this draft once, however often it's sent
  const isSale = out.intent === "sale";
  const unitOf = (l) => (isSale ? l.unit_price : l.unit_cost) || 0;
  const itemTotal = () => state.lines.reduce((s, l) => s + l.qty * unitOf(l), 0);
  const allMatched = () => state.lines.length > 0 && state.lines.every((l) => l.status === "matched");
  // a sale said with its amount ("two Maggi for thirty rupees") keeps the amount that was said
  if (isSale && !state.mismatch && allMatched() && out.total != null && Math.abs(out.total - itemTotal()) > 0.001) state.chosenTotal = out.total;
  let phase = "draft";
  let correcting = false;
  const items = () => {
    const names = state.lines.filter((l) => l.status === "matched").map((l) => `${number.format(l.qty)} ${shortName(l.name)}`);
    return names.length > 2 ? `${names.slice(0, 2).join(", ")} + ${names.length - 2} more` : names.join(", ");
  };
  const usesCost = () => !isSale && state.lines.some((l) => !l.unit_cost);
  const readBack = () => {
    const x = `${items()}${usesCost() ? "" : `, ${rs(state.total)}`}`;
    return { text: (SHORT_CONFIRM[out.lang] || SHORT_CONFIRM.en).replace("{x}", x), en: SHORT_CONFIRM.en.replace("{x}", x) };
  };
  const render = () => {
    const ready = allMatched();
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
      const calc = itemTotal();
      state.total = state.chosenTotal ?? calc;
      foot = `<div class="total"><span>Total${state.payment ? ` · ${esc(state.payment)}` : ""}</span><span data-total-display>${usesCurrentCost ? "Uses current cost" : rs(state.total)}</span></div>`;
      if (state.editing) {
        const qtys = state.lines.map((l, i) => `<label><span>${esc(shortName(l.name))}</span><input name="q${i}" type="number" inputmode="numeric" min="1" step="1" value="${l.qty}" required></label>`).join("");
        foot += `<form class="fixform" data-fix><p class="fix-note">Change what’s wrong. Nothing is saved until you confirm.</p>${qtys}
          ${isSale ? `<label><span>Amount ₹</span><input name="amount" type="number" inputmode="decimal" min="0" step="0.5" value="${state.total}" required></label>` : ""}
          <div class="acts"><button class="go">Update</button><button type="button" data-fix-back>Back</button></div></form>`;
      } else if (state.mismatch) {
        foot += `<div class="acts"><button class="pick" data-total="${state.mismatch.calc}">${rs(state.mismatch.calc)} (item total)</button><button class="pick" data-total="${state.mismatch.said}">${rs(state.mismatch.said)} (spoken total)</button><button data-cancel>Cancel</button></div>`;
      } else {
        foot += `<div class="acts"><button class="go" data-save>${state.failed ? "Try again" : `Confirm ${isSale ? "sale" : "stock"}`}</button><button data-correct>Correct</button><button data-cancel>Cancel</button></div>`;
      }
    } else {
      foot = '<div class="acts"><button data-cancel>Cancel</button></div>';
    }
    const box = el.querySelector("[data-state]");
    const kept = box ? box.innerHTML : "";
    el.innerHTML = `<span class="tag">${isSale ? "Sale · not saved yet" : "Stock · not saved yet"}</span>
      <div class="reply">${esc(out.reply || "")}</div>
      <div class="table-wrap"><table class="lines">${head}${rows}</table></div>${foot}<div class="state" role="status" data-state></div>`;
    if (kept) el.querySelector("[data-state]").innerHTML = kept;
    if (ready && state.fixed) el.querySelector(".reply").textContent = readBack().en;
    confirmation.yes = ready && !state.mismatch && !state.editing ? save : null;
    confirmation.failed = state.failed;
    const unknown = state.lines.findIndex((l) => l.status === "unknown");
    confirmation.addNew = unknown < 0 ? null : () => {
      el.querySelector(`[data-new][data-line="${unknown}"]`)?.click();
      const l = state.lines[unknown];
      if (l.ask_price) speak(l.ask_price, out.lang, l.ask_price_en);
    };
    confirmation.correct = ready && !state.mismatch ? correct : null;
    renderNeeds();
  };
  const correct = () => {
    if (phase !== "draft" || correcting || !allMatched()) return;
    state.editing = true;
    render();
    el.querySelector(".fixform input")?.focus();
  };
  const closeDraft = (label) => {
    phase = "done";
    closeWaiting(confirmation);
    if (el.contains(document.activeElement)) el.focus({ preventScroll: true });
    el.querySelector(".tag").textContent = label;
    el.querySelector(".reply").remove();
    el.querySelectorAll(".acts, .newform").forEach((controls) => controls.remove());
  };
  const save = async () => {
    if (phase !== "draft" || correcting || state.editing || !confirmation.yes) return;
    phase = "saving";
    const body = { client_id: clientId, kind: out.intent, payment: state.payment, total: out.intent === "sale" ? state.total : undefined, heard: out.heard, lang: out.lang, source: out.source || "voice",
      lines: state.lines.map((l) => ({ product_id: l.product_id, qty: l.qty, unit_price: l.unit_price, unit_cost: l.unit_cost })) };
    const box = el.querySelector("[data-state]");
    if (!navigator.onLine) {
      if (queue(body)) {
        closeDraft(isSale ? "Sale kept on this phone" : "Stock kept on this phone");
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
      state.failed = false;
      closeDraft(isSale ? "Sale recorded" : "Stock recorded");
      el.querySelector(".tag").classList.add("is-done");
      toast(isSale ? `Sale recorded · ${rs(res.total)}` : "Stock recorded");
      el.querySelector("[data-total-display]").textContent = rs(res.total);
      const stock = Object.entries(res.stock).map(([n, s]) => `${n}: ${s}`).join(" · ");
      box.innerHTML = `${esc(res.reply)} <button data-undo>Undo (${UNDO_SECONDS})</button><span class="hint">Stock now ${esc(stock)}</span>`;
      speak(res.reply, out.lang, res.reply_en);
      undoTimer(box, res.entry_id, out.lang);
      refreshDashboard();
    } catch (e) {
      phase = "draft";
      const known = e.status && e.status < 500;   // the server said what's wrong with it
      state.failed = !known;
      box.innerHTML = `<span class="warn"><b>Not saved.</b> ${esc(known ? e.message : "Picoq couldn’t reach the shop’s records.")}</span>`
        + (known ? "" : '<span class="hint">Try again is safe: this sale is only ever counted once.</span>');
      render();
      setPending(confirmation);
      refreshDashboard();
    }
  };
  const cancel = () => {
    if (phase !== "draft" || correcting) return;
    closeDraft("Cancelled");
    el.querySelector("[data-state]").textContent = "No changes were made to stock.";
  };
  const confirmation = { yes: null, no: cancel, el, title: "Confirm transaction", readBack: () => (isSale && allMatched() ? readBack() : null),
    summary: () => allMatched()
      ? `${isSale ? "Sale" : "Stock in"} · ${items()}${usesCost() ? "" : ` · ${rs(state.total)}`}`
      : `Check “${state.lines.find((l) => l.status !== "matched")?.heard || "item"}” first` };
  // a price said while the new-product form is open fills it in and adds the product
  confirmation.price = (n) => {
    const f = el.querySelector("form.newform");
    if (!f || !(n > 0)) return false;
    f.querySelector('[name="price"]').value = n;
    f.requestSubmit();
    return true;
  };
  el.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b || phase !== "draft" || correcting) return;
    if (b.hasAttribute("data-save")) return save();
    if (b.hasAttribute("data-correct")) return correct();
    if (b.hasAttribute("data-fix-back")) { state.editing = false; render(); return el.querySelector("[data-save]")?.focus(); }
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
        Object.assign(l, { status: "matched", product_id: p.id, name: p.name, unit_price: p.price, unit_cost: l.unit_cost ?? undefined, score: 1 });   // no cost said: the server uses the current one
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
  el.addEventListener("input", (ev) => {   // a new quantity moves the amount with it, until the amount is typed
    const f = ev.target.form;
    if (!f?.hasAttribute("data-fix")) return;
    if (ev.target.name === "amount") { f.dataset.amountTyped = "1"; return; }
    if (!isSale || f.dataset.amountTyped) return;
    const sum = state.lines.reduce((s, l, i) => s + (Number(f.elements[`q${i}`].value) || 0) * unitOf(l), 0);
    f.elements.amount.value = Math.round(sum * 100) / 100;
  });
  el.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (phase !== "draft" || correcting) return;
    if (ev.target.hasAttribute("data-fix")) {   // the corrected draft: shown again and read back, still not saved
      const f = ev.target;
      state.lines.forEach((l, i) => { l.qty = Math.max(1, Math.round(Number(f.elements[`q${i}`].value) || l.qty)); });
      if (isSale) {
        const amount = Number(f.elements.amount.value);
        state.chosenTotal = Math.abs(amount - itemTotal()) > 0.001 ? amount : undefined;
      }
      state.editing = false; state.fixed = true; state.mismatch = null;
      render();
      setPending(confirmation);
      const r = readBack();
      speak(r.text, out.lang, r.en);
      return (el.querySelector("[data-save]") || el).focus();
    }
    const f = ev.target, l = state.lines[f.dataset.newform];
    const d = Object.fromEntries(new FormData(f));
    const button = f.querySelector("button");
    correcting = button.disabled = true;
    try {
      const p = await api("/api/products", { name: d.name, price: Number(d.price), cost: d.cost ? Number(d.cost) : null, heard: l.heard });
      Object.assign(l, { status: "matched", product_id: p.id, name: p.name, unit_price: Number(d.price), score: 1,
        unit_cost: out.intent === "stock_in" ? (l.unit_cost || Number(d.cost) || null) : undefined });
      toast(`Added ${p.name}`); state.fixed = true; render();
      if (confirmation.yes) {   // all items known now: read it back, so "haudu" saves it
        const r = readBack();
        speak(r.text, out.lang, r.en);
      }
      (el.querySelector("[data-save]") || el).focus();
      refreshDashboard();
    } catch (e) { toast(e.message); }
    finally { correcting = button.disabled = false; }
  });
  render();
  setPending(confirmation);
  if (confirmation.yes) { const r = readBack(); speak(r.text, out.lang, r.en); }
  else speak(out.reply, out.lang, out.reply_en);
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

// The phone's location, only once the person taps "Use my location" (for "shops near me"); kept for this visit only.
let here = null;
function useLocation(text, lang) {
  if (!navigator.geolocation) return toast("This browser can’t share its location.");
  toast("Finding your location…");
  navigator.geolocation.getCurrentPosition(
    (p) => { here = { lat: p.coords.latitude, lng: p.coords.longitude }; heard(text, 1, "talk", lang); },
    () => toast("Location not shared. Distances stay from Gandhi Circle."),
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
}

function tableCard(out) {
  const cols = out.columns || Object.keys(out.table?.[0] || {});
  const money = new Set(["sales", "profit", "locked", "profit_30d", "price", "taxable", "gst"]);
  const cell = (c, v) => c === "map" ? (/^https:\/\/maps\.google\.com\//.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener" style="white-space:nowrap">📍 Map</a>` : "")
    : money.has(c) ? rs(v) : esc(v);
  const label = { kind: "Type", dist: "Away", map: "", name: "Item", qty: "Sold", sales: "Sales", profit: "Profit", stock: "Stock", locked: "Cash stuck", unsold_days: "Days unsold",
    days_left: "Days left", order: "Order", profit_30d: "Profit 30d", bills: "Bills", price: "Price", cost: "Cost",
    rate: "GST rate", taxable: "Taxable", gst: "GST" };
  if (out.intent === "ask_near") label.name = "Shop";
  const rows = (out.table || []).map((r) => `<tr>${cols.map((c) => `<td class="${c === "name" ? "" : "n"}"${c === "dist" ? ' style="white-space:nowrap"' : ""}>${cell(c, r[c])}</td>`).join("")}</tr>`).join("");
  const el = bot(`<div class="reply">${esc(out.reply)}</div>${rows ? `<div class="table-wrap"><table class="lines"><tr>${cols.map((c) => `<th class="${c === "name" ? "" : "n"}">${esc(label[c] || c)}</th>`).join("")}</tr>${rows}</table></div>` : ""}
    ${out.note ? `<span class="hint">${esc(out.note)}</span>` : ""}${out.total_locked ? `<div class="total"><span>Total stuck</span><span>${rs(out.total_locked)}</span></div>` : ""}
    ${out.intent === "ask_near" && out.from_centre ? '<div class="acts"><button class="go" data-here>📍 Use my location</button></div>' : ""}`);
  el.querySelector("[data-here]")?.addEventListener("click", (ev) => { ev.target.disabled = true; useLocation(out.heard, out.lang); });
  speak(out.reply, out.lang, out.reply_en);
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
    closeWaiting(confirmation);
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
      box.textContent = r.reply;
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
  const confirmation = { yes: () => publish(false), no: cancel, el, title: "Confirm deal", summary: () => `Publish ${d.name} at ${rs(d.price)}` };
  setPending(confirmation);
  speak(out.reply, out.lang, out.reply_en);
}

// A price change ("Lux price 40") or a new product ("new item Vim bar price 10"): saved only on a tap or a spoken yes.
function productCard(out) {
  const isPrice = out.intent === "price";
  const el = bot(`<div class="reply">${esc(out.reply)}</div>
    <div class="table-wrap"><table class="lines"><tr><th>Item</th><th class="n">${isPrice ? "Was" : "Price"}</th>${isPrice ? '<th class="n">Now</th>' : ""}</tr>
    <tr><td>${esc(out.name)}${isPrice && out.new <= out.cost ? `<span class="hint warn">below cost ${rs(out.cost)}</span>` : ""}</td>
    <td class="n">${rs(isPrice ? out.old : out.price)}</td>${isPrice ? `<td class="n"><b>${rs(out.new)}</b></td>` : ""}</tr></table></div>
    <div class="acts"><button class="go" data-save>${isPrice ? `Change to ${rs(out.new)}` : "Add product"}</button><button data-cancel>Cancel</button></div><div class="state" data-state></div>`);
  let busy = false;
  const box = el.querySelector("[data-state]"), controls = el.querySelector(".acts");
  const close = () => { closeWaiting(confirmation); controls.remove(); };
  const save = async () => {
    if (busy || !controls.isConnected) return;
    busy = true;
    controls.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    try {
      const r = isPrice
        ? await api(`/api/products/${out.product_id}/price`, { price: out.new, lang: out.lang })
        : await api("/api/products", { name: out.name, price: out.price, heard: out.heard || "", lang: out.lang });
      close();
      box.textContent = r.reply;
      speak(r.reply, out.lang, r.reply_en);
      refreshDashboard();
    } catch (e) {
      box.innerHTML = `<span class="warn">Couldn’t save: ${esc(e.message)}</span>`;
      controls.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    } finally { busy = false; }
  };
  const cancel = () => { if (busy || !controls.isConnected) return; close(); box.textContent = "Not changed."; };
  el.querySelector("[data-save]").onclick = save;
  el.querySelector("[data-cancel]").onclick = cancel;
  const confirmation = { yes: save, no: cancel, el, title: isPrice ? "Confirm price change" : "Confirm new product",
    summary: () => isPrice ? `${shortName(out.name)}: ${rs(out.old)} → ${rs(out.new)}` : `${out.name} at ${rs(out.price)}` };
  setPending(confirmation);
  speak(out.reply, out.lang, out.reply_en);
}

// --- what needs the shopkeeper --------------------------------------------------------------------------------------
// Every draft waits here until it is confirmed or cancelled: nothing is saved on silence. The one being asked about
// shows in the amber row under the mic; the rest (put off with "Later", or not saved) are listed under "Needs you".
const waiting = new Set();
let attentionItems = [];
function setPending(c) {
  if (c) waiting.add(c);
  pending = c;
  renderNeeds();
}
function closeWaiting(c) {
  waiting.delete(c);
  if (pending === c) pending = null;
  renderNeeds();
}
function review(c) {
  workspace.hidden = false;
  viewResults.hidden = true;
  setPending(c);
  c.el.scrollIntoView({ block: "center", behavior: "smooth" });
  c.el.focus({ preventScroll: true });
}
function renderNeeds() {
  const c = pending && waiting.has(pending) ? pending : null;
  for (const id of ["vs-confirm", "dock-confirm"]) {
    const box = $(id);
    if (!box) continue;
    box.hidden = !c;
    if (!c) continue;
    box.querySelector("strong").textContent = c.failed ? "Not saved: try again" : c.title || "Confirm transaction";
    box.querySelector("[id$=confirm-text]").textContent = c.summary();
    box.querySelector('[data-needs="correct"]').hidden = !c.correct;
    const go = box.querySelector('[data-needs="confirm"]');
    go.lastChild.textContent = c.yes ? (c.failed ? "Try again" : "Confirm") : "Review";
  }
  document.body.classList.toggle("needs-confirm", !!c);
  attentionItems = [...waiting].filter((w) => w !== c);
  const rows = attentionItems.map((w, i) => `<li class="${w.failed ? "is-failed" : ""}"><span><strong>${w.failed ? "Not saved" : "Waiting for you"}</strong>${esc(w.summary())}</span><button type="button" data-review="${i}">Review</button></li>`);
  const q = queued().length;
  if (q) rows.push(`<li class="is-queued"><span><strong>Kept on this phone</strong>${q} ${q === 1 ? "entry syncs" : "entries sync"} when you’re back online</span></li>`);
  $("attention-list").innerHTML = rows.join("") || '<li class="attention-empty">Nothing needs you right now.</li>';
}
document.addEventListener("click", (e) => {
  const r = e.target.closest("[data-review]");
  if (r) return review(attentionItems[Number(r.dataset.review)]);
  const b = e.target.closest("[data-needs]");
  const c = pending;
  if (!b || !c) return;
  const act = b.dataset.needs;
  if (act === "confirm") return c.yes ? c.yes() : review(c);
  if (act === "correct") { review(c); return c.correct?.(); }
  if (act === "cancel") return c.no?.();
  if (act === "later") { pending = null; renderNeeds(); toast("Kept under Needs you. Nothing saved yet."); }
});

// --- offline queue ---------------------------------------------------------------------------------------------------
const QUEUE_KEY = "picoq-queue";
let flushing = false;
const queued = () => { try { return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]"); } catch { return []; } };
function queue(body) {
  try {
    localStorage.setItem(QUEUE_KEY, JSON.stringify([...queued(), body]));
    renderNeeds();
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
    renderNeeds();
    if (synced) { refreshDashboard(); toast(`${synced} saved ${synced === 1 ? "entry" : "entries"} synced`); }
  }
}

// --- listening -------------------------------------------------------------------------------------------------------
// Tap the mic once: it keeps listening in the chosen language, shows the words as they come, and sends each sentence
// when the speaker pauses. A longer pause ends the turn. Tap again to finish early. It pauses while Picoq is speaking, so it doesn't hear itself.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const mic = $("mic");
let listening = false, rec = null, counterRec = null, speaking = false, media = null;

function live(text) {
  const el = $("live"); el.hidden = !text; el.textContent = text || "";
  const d = $("dock-live"); if (d) { d.hidden = !text; d.textContent = text || ""; }
}

// What the page says in each language the mic listens in. English shows English only; the others show the
// local words big with English small underneath, so a helper reading over the owner's shoulder still follows.
const WORDS = {
  hero: { kn: "ಇವತ್ತು ಅಂಗಡಿಯಲ್ಲಿ ಏನಾಯ್ತು?", te: "ఈరోజు షాపులో ఏం జరిగింది?", hi: "आज दुकान में क्या हुआ?", en: "What happened at the shop today?" },
  say: { kn: "ಮಾರಾಟ, ಬಂದ ಸ್ಟಾಕ್ ಅಥವಾ ಪ್ರಶ್ನೆ ಹೇಳಿ: ಕನ್ನಡ, ತೆಲುಗು, ಹಿಂದಿ ಅಥವಾ ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ.",
         te: "అమ్మకం, వచ్చిన సరుకు లేదా ప్రశ్న చెప్పండి: తెలుగు, కన్నడ, హిందీ లేదా ఇంగ్లీష్‌లో.",
         hi: "बिक्री, आया हुआ माल या कोई सवाल बोलिए: हिंदी, कन्नड़, तेलुगु या अंग्रेज़ी में.",
         en: "Say a sale, a delivery or a question, in Kannada, Telugu, Hindi or English." },
  needs: { kn: "ನಿಮ್ಮ ಗಮನ ಬೇಕು", te: "మీ దృష్టి కావాలి", hi: "आपका ध्यान चाहिए", en: "Needs you" },
  try: { kn: "ಉದಾಹರಣೆ ಹೇಳಿ ನೋಡಿ", te: "ఉదాహరణ ప్రయత్నించండి", hi: "उदाहरण आज़माइए", en: "Try an example" },
  sales: { kn: "ದಿನದ ವಹಿವಾಟು", te: "రోజువారీ లావాదేవీలు", hi: "रोज़ का लेन-देन", en: "Daily transactions" },
  stock: { kn: "ಸ್ಟಾಕ್", te: "స్టాక్", hi: "स्टॉक", en: "Inventory" },
  insights: { kn: "ಅಂಗಡಿ ಹೇಗೆ ನಡೀತಿದೆ", te: "షాప్ ఎలా నడుస్తోంది", hi: "दुकान कैसी चल रही है", en: "Store insights" },
  sourcing: { kn: "ಏನು ತರಿಸಬೇಕು", te: "ఏం తెప్పించాలి", hi: "क्या मंगवाना है", en: "Sourcing" },
  gst: { kn: "ಜಿಎಸ್ಟಿ", te: "జీఎస్టీ", hi: "जीएसटी", en: "GST" },
  listen: { kn: "ನನ್ನ ಮಾತು ಕೇಳಿ", te: "నా మాట వినండి", hi: "मेरी बात सुनो", en: "Hey, listen to me" },
  banner: { kn: "Picoq ಕೇಳ್ತಿದೆ", te: "Picoq వింటోంది", hi: "Picoq सुन रहा है", en: "Picoq is listening" },
  stop: { kn: "ನಿಲ್ಲಿಸಲು ಒತ್ತಿ", te: "ఆపడానికి నొక్కండి", hi: "रोकने के लिए दबाएँ", en: "Tap to stop" },
  listening: { kn: "ಕೇಳ್ತಿದ್ದೀನಿ…", te: "వింటున్నాను…", hi: "सुन रहा हूँ…", en: "I'm listening…" },
};

// The status line says only what the microphone is really doing: "Listening" appears once capture has started
// (the browser's onstart, or the stream granted for Sarvam), never just because the button was tapped.
let micBusy = "", capturing = false, micProblem = "", micErrorText = "", micLater = 0;
const MIC_TEXT = {
  off: ["i-mic-off", "Microphone off", "Tap the yellow button and talk, or type below."],
  starting: ["i-mic", "Starting microphone…", "If your browser asks, allow the microphone."],
  listening: ["i-mic", "Listening", "Pause for a moment for a reply. The mic stays on: tap to turn it off."],
  counter: ["i-mic", "Listening for sales", "Each sale waits for you to confirm it."],
  paused: ["i-mic", "Paused while Picoq speaks", "Listening comes back when it finishes."],
  blocked: ["i-alert", "Microphone blocked", "Tap the lock by the web address, set Microphone to Allow, then tap Try again."],
  offline: ["i-alert", "Offline: voice needs internet", "You can still type. Sales wait on this phone and sync later."],
  error: ["i-alert", "Microphone not available", "Check no other app is using it, then tap Try again."],
  unsupported: ["i-alert", "Voice doesn’t work in this browser", "Use Chrome, or type below."],
};
function micMode() {
  if (micProblem) return micProblem;
  if (!listening && !counterRec) return "off";
  if (speaking) return "paused";
  if (!capturing) return "starting";
  return listening ? "listening" : "counter";
}
function setMicState(busy = "") { micBusy = busy; renderMic(); }
function renderMic() {
  clearTimeout(micLater);
  const mode = micMode();
  const [icon, label, detail] = MIC_TEXT[mode];
  $("voice-status").dataset.mic = mode;
  $("vs-icon").setAttribute("href", "#" + icon);
  $("vs-label").textContent = label;
  $("vs-detail").textContent = mode === "error" && micErrorText ? micErrorText
    : mode === "listening" && micBusy === "thinking" ? "Working out what you said…" : detail;
  const on = listening || !!counterRec;
  const word = (key) => WORDS[key][listenLang] || WORDS[key].en;
  const heard = on && ["listening", "counter"].includes(mode);
  const action = ["blocked", "error"].includes(mode) ? "Try again" : heard ? word("listening") : on ? label : word("listen");
  for (const b of [mic, $("dock-mic")]) {
    if (!b) continue;
    b.classList.toggle("on", on && capturing);
    b.dataset.state = micBusy || mode;
    b.setAttribute("aria-pressed", String(on));
    b.title = on ? "Tap to stop listening" : "";
  }
  $("micnote").textContent = action;
  const dn = $("dock-note"); if (dn) dn.textContent = action;
  $("dock")?.setAttribute("data-mic", mode);
  // Privacy: whenever the mic is really capturing, the whole screen lights up and a banner says so, with a stop
  // button. It goes the moment capture stops, so nobody near the phone is recorded without seeing it.
  document.body.classList.toggle("is-listening", heard);
  const banner = $("listen-banner");
  if (banner) {
    banner.hidden = !heard;
    $("listen-banner-text").textContent = word("banner");
    $("listen-banner-stop").textContent = word("stop");
  }
}
// after a pause Chrome ends and restarts recognition: hold the label for a moment so it doesn't flicker
function renderMicSoon() { clearTimeout(micLater); micLater = setTimeout(renderMic, 900); }
function micFail(kind, text = "") {
  handsFree = false;
  stopListening();
  stopCounter();
  micProblem = kind;
  micErrorText = text;
  renderMic();
}
// Only the main mic ends a turn on silence. Counter mode stays on.
const TURN_PAUSE_MS = 1400;
const PIECE_PAUSE_MS = 800;
function finishAfterPause(s, delay = TURN_PAUSE_MS) {
  if (!s || s !== session || !listening || s.closing) return;
  clearTimeout(s.pauseTimer);
  s.pauseTimer = setTimeout(() => {
    if (listening && session === s && !s.closing) stopListening();
  }, delay);
}

function browserRec(mode) {
  const turn = mode === "session" ? session : null;
  const r = new Recognition();
  r.lang = BCP[listenLang];
  r.interimResults = true;
  r.continuous = true;
  r.maxAlternatives = 1;
  r.onresult = (ev) => {
    if (turn && turn !== session) return;
    if (turn) finishAfterPause(turn);
    let interim = "";
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      const res = ev.results[i];
      if (res.isFinal) { live(""); heard(res[0].transcript, res[0].confidence || 0.9, mode, listenLang); }
      else interim += res[0].transcript;
    }
    if (interim) live(interim);
  };
  r.onstart = () => {
    if (r !== rec && r !== counterRec) return;
    capturing = true;
    renderMic();
  };
  r.onerror = (ev) => {
    if (ev.error === "aborted" || ev.error === "no-speech") return;
    if (["not-allowed", "service-not-allowed"].includes(ev.error)) micFail("blocked");
    else if (ev.error === "network") micFail(navigator.onLine ? "error" : "offline", "Voice needs internet: Chrome sends speech to Google to turn it into text.");
    else if (ev.error === "audio-capture") micFail("error", "No microphone found. Check it’s connected and not used by another app.");
    else if (ev.error === "language-not-supported") micFail("error", "This browser can’t listen in that language. Use Chrome.");
  };
  r.onend = () => {   // Chrome stops after a silence: keep going while the mic is on
    if (r !== rec && r !== counterRec) return;
    capturing = false;
    const keep = (r === rec && listening) || (r === counterRec && $("counter").checked);
    if (keep && !speaking) {
      renderMicSoon();
      try { r.start(); } catch (e) { /* already starting */ }
    } else renderMic();
  };
  r.start();
  return r;
}

// With SARVAM_API_KEY: record, cut at each pause (1.2 s of quiet after speech), and send each piece for text.
async function sarvamListen() {
  const turn = session;
  // Start Web Audio during the tap, before waiting for mic permission.
  const ctx = new AudioContext(), an = ctx.createAnalyser();
  if (ctx.state === "suspended") ctx.resume().catch(() => {});
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (err) { ctx.close(); throw err; }
  const release = () => { stream.getTracks().forEach((t) => t.stop()); ctx.close(); };
  if (!listening || session !== turn) { release(); return; }
  ctx.createMediaStreamSource(stream).connect(an);
  an.fftSize = 1024;
  const buf = new Float32Array(an.fftSize);
  let floor = 0.0005, manual = false;
  const deadline = setTimeout(() => {
    if (listening && session === turn) stopListening(true);
  }, 15000);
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
    if (listening && turn === session) startPiece();
    if (turn !== session || !blob.size || (!wasVoiced && !manual)) return;
    live("…");
    const form = new FormData(); form.append("audio", blob, "speech.webm"); form.append("lang_code", listenLang);
    const s = session;
    if (s) s.stt += 1;
    try {
      const result = await api("/api/stt", null, form);
      if (turn !== session) return;
      live(listening ? result.text || "No speech detected" : "");
      if (result.text) heard(result.text, 0.9, s ? "session" : "talk", result.lang || listenLang);
    } catch {
      if (turn !== session) return;
      toast("Transcription failed. Check your connection and try again.");
      live("");
      if (s) s.lost += 1;                    // said during the session: counted in the read-back, not shouted now
      else toast("Speech service unavailable. Try again or type your entry.");
    } finally { if (s) s.stt -= 1; }
  };
  const tick = () => {
    if (!listening || session !== turn) return;
    an.getFloatTimeDomainData(buf);
    let sum = 0; for (const v of buf) sum += v * v;
    const level = Math.sqrt(sum / buf.length);
    // Follow steady background noise slowly and recover quickly in quiet rooms.
    floor += (level - floor) * (level < floor ? 0.2 : 0.008);
    const loud = level > Math.max(0.0015, floor * 2.5) && !speaking && !currentAudio;
    const now = performance.now();
    if (loud) { clearTimeout(turn.pauseTimer); voiced = true; quietSince = 0; live("Listening…"); }
    else if (voiced) {
      quietSince = quietSince || now;
      if (now - quietSince > PIECE_PAUSE_MS && recorder.state === "recording") {
        recorder.stop();
        finishAfterPause(turn, TURN_PAUSE_MS - PIECE_PAUSE_MS);
      }
    }
    requestAnimationFrame(tick);
  };
  media = { stop: (force) => {
    clearTimeout(deadline);
    // A second tap can submit quiet speech even when the detector missed it.
    manual = force && !turn.next && !turn.stt;
    try { if (recorder?.state === "recording") recorder.stop(); } catch {}
    release();
  } };
  startPiece(); tick();
}

async function startListening() {
  if (listening) return;
  if (counterRec) stopCounter();
  micProblem = "";
  micErrorText = "";
  if (!navigator.onLine) { micProblem = "offline"; return renderMic(); }
  const useSarvam = keys.sarvam && window.MediaRecorder && navigator.mediaDevices?.getUserMedia;
  if (!useSarvam && !Recognition) { micProblem = "unsupported"; return renderMic(); }
  listening = true;
  capturing = false;
  window.speechSynthesis?.cancel();          // Picoq goes quiet before the mic opens, so it never hears itself
  if (currentAudio) { try { currentAudio.pause(); } catch {} currentAudio = null; speakingNow(false); }
  startSession();
  renderMic();
  try {
    if (useSarvam) {
      await sarvamListen();
      if (!listening) { media?.stop(); media = null; return; }   // stopped while the browser was asking
      capturing = true;
      renderMic();
    } else rec = browserRec("session");
  } catch (e) {
    micFail(["NotAllowedError", "SecurityError"].includes(e?.name) ? "blocked" : "error");
  }
}

function stopListening(force = false) {
  clearTimeout(session?.pauseTimer);
  listening = false;
  if (!counterRec) capturing = false;
  live("");
  if (rec) { const r = rec; rec = null; try { r.stop(); } catch {} }
  if (media) { media.stop(force); media = null; }
  renderMic();
  if (session && !session.closing) endSession().finally(resumeHandsFree);
}

async function resumeHandsFree() {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  await wait(400);                                 // a reply may be about to start
  const until = Date.now() + 30000;
  while ((speaking || currentAudio || ttsLoading) && Date.now() < until) await wait(150);   // never hear Picoq itself
  await wait(250);
  if (handsFree && !listening && !counterRec && !micProblem) startListening();
}

// --- one listening session -------------------------------------------------------------------------------------------
// From "Hey, listen to me" until stop, Picoq only listens. Each sentence becomes lines on a quiet list under the mic:
// nothing is said, nothing pops up, nothing is saved, and talk that isn't about the shop is dropped without a word.
// On stop the whole order is shown as a numbered list (with the questions for unclear lines) to correct, remove a
// line, or cancel, and it is saved only when the shopkeeper confirms.
let session = null;
const NO_ITEMS = { en: "No items heard.", kn: "ಯಾವ ಐಟಂ ಕೇಳಿಸಲಿಲ್ಲ.", te: "ఏ ఐటమ్ వినబడలేదు.", hi: "कोई आइटम नहीं सुना." };
const ORDER_READ = { en: "{n}, {total}. Check the list and confirm.", kn: "{n}, {total}. ಲಿಸ್ಟ್ ನೋಡಿ ಕನ್ಫರ್ಮ್ ಮಾಡಿ.",
  te: "{n}, {total}. లిస్ట్ చూసి కన్ఫర్మ్ చేయండి.", hi: "{n}, {total}. लिस्ट देखकर कन्फ़र्म कीजिए." };
const ORDER_CHECK = { en: "{n}. {q} to answer before saving.", kn: "{n}. ಸೇವ್ ಮಾಡುವ ಮೊದಲು {q} ಉತ್ತರಿಸಿ.",
  te: "{n}. సేవ్ చేసే ముందు {q} కి జవాబు ఇవ్వండి.", hi: "{n}. सेव करने से पहले {q} का जवाब दीजिए." };
const ITEMS = { en: (n) => `${n} ${n === 1 ? "item" : "items"}`, kn: (n) => `${n} ಐಟಂ`, te: (n) => `${n} ఐటమ్స్`, hi: (n) => `${n} आइटम` };
const MEASURE = { kg: ["g", 1000], g: ["g", 1], l: ["ml", 1000], ml: ["ml", 1] };
const sizeOf = (name) => {
  const m = /(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b/i.exec(name || "");
  if (!m) return null;
  const [dim, f] = MEASURE[m[2].toLowerCase()];
  return [dim, Number(m[1]) * f];
};
// "2 kg" of "Tata Salt 1kg" is 2 packets; "500 g" of "Sugar 1kg" is 0.5; tomatoes sold by the kilo take the kilos
function qtyIn(p, value, unit) {
  const f = MEASURE[unit];
  if (!f) return value;
  if (["kg", "l"].includes(p.unit)) return +(value * f[1] / 1000).toFixed(3);
  const s = sizeOf(p.name);
  return s && s[0] === f[0] ? +(value * f[1] / s[1]).toFixed(3) : value;
}
const heardText = (l) => (l.said && l.said !== l.heard ? `${l.said} ${l.heard}` : l.said || `${number.format(l.qty)} ${l.heard}`);

function startSession() {
  session = { pieces: [], next: 0, inflight: new Set(), stt: 0, lost: 0, closing: false, lang: listenLang };
  renderSessionList();
}
function sessionHeard(text, code) {
  const s = session;
  if (!s) return;                                  // a sentence that arrived after the session was read back
  const seq = s.next++;
  const body = { text, lang: code || listenLang };
  const p = api("/api/session", body)
    .then((r) => { s.pieces[seq] = r; })
    .catch(() => { s.pieces[seq] = { lines: [], retry: body }; })   // tried again at the end, never an error now
    .finally(() => { s.inflight.delete(p); if (session === s) renderSessionList(); });
  s.inflight.add(p);
}
const sessionLines = (s) => s.pieces.flatMap((p) => (p && p.lines) || []);
function renderSessionList() {
  const lines = session ? sessionLines(session) : [];
  const box = $("session-list");
  box.hidden = !lines.length;
  box.innerHTML = lines.map((l) => (l.status === "ok"
    ? `<li>${esc(l.said || number.format(l.qty))} ${esc(shortName(l.name))}</li>`
    : `<li class="is-ask">${esc(heardText(l))} <b aria-label="needs an answer">?</b></li>`)).join("");
  const c = $("listen-banner-count");
  if (c) { c.hidden = !lines.length; c.textContent = ITEMS.en(lines.length); }
}
async function endSession() {
  const s = session;
  if (!s || s.closing) return;
  s.closing = true;
  // the browser hands over the last sentence just after the mic stops, and the speech service may still be busy
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = Date.now() + 32000;
  await wait(s.stt ? 150 : 350);                  // the last piece is already with the speech service: no need to sit and wait
  while ((s.inflight.size || s.stt) && Date.now() < until) await wait(150);
  if (session === s) session = null;
  renderSessionList();
  for (const [i, p] of s.pieces.entries()) {       // a piece the server couldn't take: one more try now
    if (!p?.retry) continue;
    try { s.pieces[i] = await api("/api/session", p.retry); } catch { s.lost += 1; s.pieces[i] = { lines: [] }; }
  }
  const got = s.pieces.filter(Boolean);
  const lines = sessionLines(s).map((l) => ({ ...l }));
  const questions = got.map((p) => p.question).filter(Boolean);
  const control = got.map((p) => p.control).filter(Boolean).pop();
  const code = got.find((p) => p.lang)?.lang || s.lang;
  // what was said for the shop opens the results (talk that was dropped isn't written out on screen)
  const kept = got.filter((p) => p.lines?.length || p.question || p.control).map((p) => p.heard);
  if (handsFree && !kept.length && !s.lost) return;   // hands-free and nothing said: keep listening quietly
  if (lines.length || !questions.length) me(kept.length ? kept.join(" · ") : "Listening session", !kept.length);
  if (lines.length) {
    orderCard(lines, { lang: code, lost: s.lost, payment: got.map((p) => p.payment).filter(Boolean).pop() || "",
      heard: kept.join(" · ").slice(0, 1000) });
  } else if (control && !questions.length && pending?.[control]) {
    return pending[control]();                     // "haudu" said to the order already on screen
  } else if (!questions.length) {
    const said = NO_ITEMS[code] || NO_ITEMS.en;    // a quiet note, not an error and not spoken
    bot(`<div class="reply muted">${esc(said)}${code === "en" ? "" : `<span class="hint">${NO_ITEMS.en}</span>`}</div><span class="hint">${s.lost ? "Some speech couldn’t be heard clearly. " : ""}Nothing was saved.</span>`);
  }
  for (const [i, q] of questions.entries()) {      // questions asked during the session, answered now, in order
    const loud = !lines.length && i === questions.length - 1;
    if (!loud) hush += 1;
    try { await heard(q, 1, "talk", code); } finally { if (!loud) hush -= 1; }
  }
}

function orderCard(lines, meta) {
  const el = bot("");
  lines.forEach((l) => { l.heardAs = heardText(l); });   // what was said, kept when the line is corrected
  const ids = { sale: newId(), stock_in: newId() };   // one id per kind: a retried save is counted once
  let phase = "draft", editing = -1, products = null;
  const isAsk = (l) => l.status === "ask";
  const unitOf = (l) => (l.kind === "stock_in" ? l.unit_cost ?? null : l.unit_price);
  const amount = (l) => (isAsk(l) || unitOf(l) == null ? null : l.qty * unitOf(l));
  const sales = () => lines.filter((l) => !isAsk(l) && l.kind === "sale");
  const saleTotal = () => sales().reduce((t, l) => t + amount(l), 0);
  const asks = () => lines.filter(isAsk).length;
  const ready = () => lines.length > 0 && !asks() && editing < 0;
  const fill = (map, code) => (map[code] || map.en).replace("{n}", (ITEMS[code] || ITEMS.en)(lines.length))
    .replace("{total}", rs(saleTotal())).replace("{q}", asks());
  const header = (code = meta.lang) => fill(asks() ? ORDER_CHECK : ORDER_READ, code);
  const summary = () => {
    const named = lines.filter((l) => !isAsk(l)).map((l) => `${number.format(l.qty)} ${shortName(l.name)}`);
    const items = named.length > 2 ? `${named.slice(0, 2).join(", ")} + ${named.length - 2} more` : named.join(", ");
    return [items, sales().length ? rs(saleTotal()) : "", asks() ? `${asks()} to answer` : ""].filter(Boolean).join(" · ");
  };
  const render = () => {
    const rows = lines.map((l, i) => {
      const n = `<span class="o-n">${i + 1}</span>`;
      const del = `<button type="button" class="o-del" data-del="${i}" aria-label="Remove line ${i + 1}" title="Remove this line">×</button>`;
      if (isAsk(l)) {
        const opts = (l.options || []).map((o) => `<button type="button" class="pick" data-line="${i}" data-pick="${o.id}">${esc(o.name)}</button>`).join("");
        const en = meta.lang !== "en" && l.question_en ? `<span class="hint">${esc(l.question_en)}</span>` : "";
        return `<li class="o-line is-ask">${n}<div class="o-body"><b class="warn">${esc(l.question || l.question_en)}</b>${en}
          <span class="hint">heard “${esc(l.heardAs)}”</span>
          <div class="acts">${opts}<button type="button" data-choose="${i}">Choose item…</button></div><div data-chooser="${i}"></div></div>${del}</li>`;
      }
      const unit = unitOf(l), amt = amount(l);
      const qty = editing === i
        ? `<input class="o-qty" data-qty="${i}" type="number" inputmode="decimal" min="0.001" step="any" value="${l.qty}" aria-label="How many ${esc(l.name)}">`
        : `${number.format(l.qty)}${unit == null ? "" : ` × ${rs(unit)}`}`;
      const hint = l.heardAs ? `<span class="hint">heard “${esc(l.heardAs)}”</span>` : "";
      return `<li class="o-line">${n}<div class="o-body"><b>${esc(l.name)}</b>${l.kind === "stock_in" ? ' <span class="o-kind">stock in</span>' : ""}${hint}</div>
        <span class="o-qty-cell">${qty}</span><span class="o-amt">${amt == null ? "—" : rs(amt)}</span>
        <button type="button" class="o-edit" data-edit="${i}">${editing === i ? "Done" : "Edit"}</button>${del}</li>`;
    }).join("");
    const q = asks(), stockLines = lines.filter((l) => !isAsk(l) && l.kind === "stock_in").length;
    el.innerHTML = `<span class="tag">Order · not saved yet</span>
      <div class="reply">${esc(header())}</div>
      <ol class="o-lines">${rows}</ol>
      ${sales().length ? `<div class="total"><span>Total${` · ${esc(meta.payment || "cash")}`}</span><span>${rs(saleTotal())}</span></div>` : ""}
      ${stockLines ? `<p class="hint">${stockLines} stock ${stockLines === 1 ? "line" : "lines"} add to the shelf when saved.</p>` : ""}
      ${meta.lost ? `<p class="hint">Some speech couldn’t be heard clearly. Say or type anything that’s missing.</p>` : ""}
      <div class="acts"><button type="button" class="go" data-save ${ready() ? "" : "disabled"}>${q ? `Answer ${q} ${q === 1 ? "question" : "questions"} first` : editing >= 0 ? "Finish editing first" : "Confirm and save"}</button><button type="button" data-cancel>Cancel all</button></div>
      <div class="state" role="status" data-state></div>`;
    confirmation.yes = ready() ? save : null;
    renderNeeds();
  };
  const finish = (label, note) => {
    phase = "done";
    closeWaiting(confirmation);
    el.querySelector(".tag").textContent = label;
    el.querySelector(".reply")?.remove();
    el.querySelectorAll(".acts, .o-edit, .o-del, [data-chooser]").forEach((x) => x.remove());
    el.querySelector("[data-state]").innerHTML = note;
  };
  const cancel = () => { if (phase === "draft") finish("Cancelled", "Nothing was saved."); };
  const setProduct = (l, p) => {
    Object.assign(l, { status: "ok", product_id: p.id, name: p.name, unit_price: p.price, qty: qtyIn(p, l.qty, l.unit) });
    delete l.question; delete l.question_en;
  };
  const productList = async () => (products = products || (await api("/api/products")).products);
  const save = async () => {
    if (phase !== "draft" || !ready()) return;
    phase = "saving";
    el.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    el.querySelector("[data-state]").textContent = "Saving…";
    const done = [];
    try {
      for (const kind of ["sale", "stock_in"]) {
        const group = lines.filter((l) => l.kind === kind);
        if (!group.length) continue;
        const body = { client_id: ids[kind], kind, payment: kind === "sale" ? meta.payment || "cash" : "", heard: meta.heard, lang: meta.lang, source: "voice",
          lines: group.map((l) => ({ product_id: l.product_id, qty: l.qty, unit_price: l.unit_price, unit_cost: kind === "stock_in" ? l.unit_cost ?? null : null })) };
        if (!navigator.onLine) {
          if (!queue(body)) throw new Error("Couldn’t keep it on this phone.");
          done.push({ queued: true });
        } else done.push({ res: await api("/api/save", body) });
      }
    } catch (e) {
      phase = "draft";                             // anything already saved keeps its id: trying again counts it once
      render();
      el.querySelector("[data-state]").innerHTML = `<span class="warn"><b>Not saved.</b> ${esc(e.message || "Picoq couldn’t reach the shop’s records.")}</span><span class="hint">Try again is safe: nothing is counted twice.</span>`;
      return;
    }
    const saved = done.filter((d) => d.res);
    finish(saved.length ? "Order recorded" : "Order kept on this phone",
      done.map((d, i) => (d.res ? `<div data-saved="${i}">${esc(d.res.reply)} <button data-undo>Undo (${UNDO_SECONDS})</button></div>` : "<div>Queued to sync when you’re back online.</div>")).join(""));
    el.querySelector(".tag").classList.add("is-done");
    done.forEach((d, i) => { if (d.res) undoTimer(el.querySelector(`[data-saved="${i}"]`), d.res.entry_id, meta.lang); });
    toast(sales().length ? `Order recorded · ${rs(saleTotal())}` : "Stock recorded");
    if (saved[0]) speak(saved[0].res.reply, meta.lang, saved[0].res.reply_en);
    refreshDashboard();
  };
  const doneEditing = () => {
    const input = el.querySelector("[data-qty]");
    const v = Number(input?.value);
    if (input && v > 0) lines[editing].qty = v;
    editing = -1;
    render();
  };
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b || phase !== "draft") return;
    if (b.dataset.del != null) {
      lines.splice(Number(b.dataset.del), 1);
      editing = -1;
      if (!lines.length) return finish("Cancelled", "Every line was removed. Nothing was saved.");
      return render();
    }
    if (b.dataset.edit != null) {
      if (editing === Number(b.dataset.edit)) return doneEditing();
      editing = Number(b.dataset.edit);
      render();
      return el.querySelector("[data-qty]")?.focus();
    }
    if (b.dataset.pick) {
      const p = (await productList()).find((x) => x.id === Number(b.dataset.pick));
      if (p) { setProduct(lines[Number(b.dataset.line)], p); render(); }
      return;
    }
    if (b.dataset.choose != null) {
      const i = Number(b.dataset.choose), list = await productList();
      const box = el.querySelector(`[data-chooser="${i}"]`);
      box.innerHTML = `<select data-select="${i}" aria-label="Which item is line ${i + 1}?"><option value="">Choose the item…</option>${list.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select>`;
      return box.querySelector("select").focus();
    }
    if (b.hasAttribute("data-save")) return save();
    if (b.hasAttribute("data-cancel")) return cancel();
  });
  el.addEventListener("change", (e) => {
    const sel = e.target.closest("[data-select]");
    const p = sel && products?.find((x) => x.id === Number(sel.value));
    if (p) { setProduct(lines[Number(sel.dataset.select)], p); render(); }
  });
  el.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches("[data-qty]")) { e.preventDefault(); doneEditing(); } });
  const confirmation = { yes: null, no: cancel, el, title: "Confirm order", summary };
  confirmation.correct = () => {                 // "Correct" under the mic: edit the first line's quantity
    const i = lines.findIndex((l) => !isAsk(l));
    if (phase !== "draft" || i < 0) return;
    editing = i;
    render();
    el.querySelector("[data-qty]")?.focus();
  };
  render();
  setPending(confirmation);
  // Read the actual clarification, e.g. which item is missing from the catalogue.
  const first = lines.find(isAsk);
  speak(first?.question || header(), meta.lang, first?.question_en || header("en"));
}

// pause the mic while Picoq speaks, then pick up again
function speakingNow(on) {
  speaking = on;
  setMicState(on ? "speaking" : "");
  for (const r of [rec, counterRec]) {
    if (!r) continue;
    if (on) { try { r.abort(); } catch {} }
    else { try { r.start(); } catch {} }
  }
}

// The mic button is a coin: tapping it flips the coin and strikes it, like dropping a coin on the counter.
// The sound is made here (Web Audio), so there's no file to load; the owner can turn it off in Voice settings.
let coinAudio = null, coinSoundOn = true;
try { coinSoundOn = localStorage.getItem("picoq-coin-sound") !== "off"; } catch (e) { /* storage blocked */ }
$("coin-sound").checked = coinSoundOn;
$("coin-sound").addEventListener("change", (e) => {
  coinSoundOn = e.target.checked;
  try { localStorage.setItem("picoq-coin-sound", coinSoundOn ? "on" : "off"); } catch (err) { /* storage blocked */ }
  if (coinSoundOn) coinStrike(true);
});
function coinStrike(start) {
  if (!coinSoundOn) return;
  try {
    coinAudio = coinAudio || new (window.AudioContext || window.webkitAudioContext)();
    const ctx = coinAudio, now = ctx.currentTime;
    if (ctx.state === "suspended") ctx.resume();
    const out = ctx.createGain();
    out.gain.value = 0.22;
    out.connect(ctx.destination);
    // A struck metal disc rings at a few inharmonic partials; a start taps twice (strike and a small bounce).
    const base = start ? 1480 : 1180;
    const hits = start ? [[0, 1], [0.11, 0.35]] : [[0, 0.6]];
    for (const [at, level] of hits) {
      for (const [ratio, gain, decay] of [[1, 0.5, 0.45], [1.59, 0.28, 0.3], [2.14, 0.2, 0.22], [2.65, 0.12, 0.16]]) {
        const osc = ctx.createOscillator(), env = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = base * ratio;
        env.gain.setValueAtTime(0.0001, now + at);
        env.gain.exponentialRampToValueAtTime(gain * level, now + at + 0.004);
        env.gain.exponentialRampToValueAtTime(0.0001, now + at + decay);
        osc.connect(env).connect(out);
        osc.start(now + at);
        osc.stop(now + at + decay + 0.05);
      }
    }
  } catch (e) { /* no audio: the button still works */ }
}
function coinFlip() {
  for (const b of [mic, $("dock-mic")]) {
    const coin = b?.querySelector(".coin");
    if (!coin) continue;
    coin.classList.remove("flip");
    void coin.offsetWidth;   // restart the animation
    coin.classList.add("flip");
  }
}
mic.addEventListener("click", () => {
  const starting = !(listening || counterRec || handsFree);   // hands-free between turns still counts as on
  coinStrike(starting);
  if (starting) coinFlip();
  handsFree = starting;
  return starting ? startListening() : (stopListening(true), stopCounter());
});

// if the microphone permission is taken away while listening, stop and say so
navigator.permissions?.query({ name: "microphone" }).then((p) => {
  if (p.state === "denied") { micProblem = "blocked"; renderMic(); }
  p.onchange = () => {
    if (p.state === "denied") micFail("blocked");
    else if (micProblem === "blocked") { micProblem = ""; renderMic(); }
  };
}).catch(() => { /* this browser can't report it: errors from the mic say it instead */ });

// on a phone the hero scrolls away once results appear: a mic docked at the bottom stays in reach
const dock = $("dock");
$("dock-mic").addEventListener("click", () => mic.click());
$("listen-banner").addEventListener("click", () => { if (listening || counterRec) mic.click(); });
$("dock-type").addEventListener("click", () => { $("composer").scrollIntoView({ behavior: "smooth", block: "start" }); $("text").focus({ preventScroll: true }); });
if ("IntersectionObserver" in window) {
  new IntersectionObserver(([e]) => { dock.hidden = e.isIntersecting; }, { rootMargin: "-60px 0px 0px 0px" })
    .observe(document.querySelector(".composer-controls"));
}

function stopCounter() {
  $("counter").checked = false;
  $("countertag").textContent = "";
  if (counterRec) { const r = counterRec; counterRec = null; try { r.stop(); } catch {} }
  if (!listening) capturing = false;
  renderMic();
}

$("counter").addEventListener("change", (e) => {
  if (!e.target.checked) return stopCounter();
  if (!Recognition) { stopCounter(); return toast("Counter listening needs Chrome."); }
  handsFree = false;
  stopListening();
  micProblem = "";
  if (!navigator.onLine) { stopCounter(); micProblem = "offline"; return renderMic(); }
  try {
    counterRec = browserRec("counter");
    renderMic();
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
function pageLanguage(code) {
  const say = (key) => WORDS[key][code] || WORDS[key].en;
  const local = $("voice-title").querySelector(".local");
  local.textContent = say("hero");
  local.lang = code;
  $("voice-title").querySelector(".en").hidden = code === "en";
  for (const el of document.querySelectorAll("[data-t]")) { el.textContent = say(el.dataset.t); el.lang = code; }
  for (const el of document.querySelectorAll("[data-name]")) {
    const en = WORDS[el.dataset.name].en;
    if (code === "en") { el.textContent = en; el.removeAttribute("lang"); continue; }
    el.textContent = say(el.dataset.name);
    el.lang = code;
    const small = document.createElement(el.tagName === "H2" ? "span" : "small");
    small.lang = "en";
    small.textContent = en;
    el.append(small);
  }
}

function setLanguage(button, announce = false) {
  for (const option of languageButtons) {
    option.setAttribute("aria-pressed", option === button);
  }
  listenLang = button.dataset.lang || "kn";
  lastLang = listenLang;
  try { localStorage.setItem("picoq-lang", listenLang); } catch (e) { /* storage blocked */ }
  pageLanguage(listenLang);
  if (announce) refreshCloseDay();      // the briefing in the new language (not on first load: the dashboard fetches it)
  const current = $("lang-current");
  current.textContent = button.textContent;
  current.lang = listenLang;
  $("lang-menu").open = false;
  renderMic();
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
// The language menu sits by the main menu, on every page width; it closes on a tap outside it or Escape.
document.addEventListener("click", (e) => { if (!e.target.closest("#lang-menu")) $("lang-menu").open = false; });
$("lang-menu").addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $("lang-menu").open) { $("lang-menu").open = false; $("lang-menu").querySelector("summary").focus(); }
});

const QUESTIONS = { profit: "What made me the most money this month?", stuck: "What's stuck?", reorder: "What should I reorder?", today: "How much did I sell today?", gst: "How much GST do I pay?" };
function renderExamples() {
  $("examples").innerHTML = EXAMPLES.map(([label, text]) => `<button type="button" data-say="${esc(text)}" title="${esc(text)}">${esc(label)}</button>`).join("");
}
renderExamples();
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

function renderStock(low = [], updated = null) {
  const at = updated ? new Date(updated) : null;
  $("stock-updated").textContent = !at ? "No stock entries yet"
    : `Inventory updated ${shopDay.format(at) === shopDay.format(new Date()) ? `today ${salesTime.format(at)}` : salesDate.format(at)}`;
  $("low-stock").innerHTML = low.map((p) => `<li><strong>${esc(p.name)}</strong><span>${number.format(p.stock)} left</span>
    <small class="${p.days_left <= 3 ? "is-urgent" : ""}">${p.days_left == null ? "" : `about ${number.format(Math.max(0, Math.round(p.days_left)))} ${Math.round(p.days_left) === 1 ? "day" : "days"}`}</small></li>`).join("")
    || '<li class="panel-placeholder">Nothing running low.</li>';
}

let dashboardRequest = 0;
let dashboardLoaded = false;
// --- close the day: today against a usual day, what spoils tonight, tomorrow's order, what ordering this way saves ---
const UNIT = { kg: ["kg", "kg"], bunch: ["bunch", "bunches"], dozen: ["dozen", "dozen"], piece: ["", ""] };
function qtyUnit(q, unit) {
  const u = UNIT[unit];
  return u ? `${number.format(q)}${u[0] ? " " + (q === 1 ? u[0] : u[1]) : ""}` : `× ${number.format(q)}`;
}
let closeBrief = null, closeRequest = 0;
async function refreshCloseDay() {
  const request = ++closeRequest;
  try {
    const b = await api(`/api/insights/close?lang_code=${listenLang}`);
    if (request !== closeRequest) return;
    closeBrief = b;
    renderCloseDay(b);
  } catch { /* the briefing waits for the next refresh */ }
}
function renderCloseDay(b) {
  const panel = $("closeday");
  panel.hidden = !b.perishables && !b.low.length;
  if (panel.hidden) return;
  const t = b.today;
  $("cd-today").textContent = rs(Math.round(t.revenue));
  $("cd-today-note").textContent = !t.bills ? "No sales recorded yet today."
    : t.pct == null || Math.abs(t.pct) < 5 ? `${plural(t.bills, "bill")}: about the same as a usual ${dayName(b.date)} by now.`
    : `${plural(t.bills, "bill")}: ${Math.abs(t.pct)}% ${t.pct > 0 ? "more" : "less"} than a usual ${dayName(b.date)} by now (${rs(t.usual)}).`;
  $("cd-top").innerHTML = t.top.map((r) => `<li><span>${esc(r.name)}</span><small>${esc(qtyUnit(r.qty, r.unit))} · ${rs(r.sales)}</small></li>`).join("");
  // spoils tonight
  $("cd-spoil-col").hidden = !b.perishables;
  $("cd-spoil-total").textContent = b.spoil.length ? `${rs(b.spoil_value)} at cost` : "Nothing";
  $("cd-spoil").innerHTML = b.spoil.slice(0, 5).map((r) => `<li><span><b>${esc(qtyUnit(r.qty, r.unit))}</b> ${esc(r.name)}</span>
      <small>sell at ${rs(r.sell_at)}</small><button type="button" data-throw="${r.product_id}" data-qty="${r.qty}" title="Write it off: out of stock, into the waste book">Thrown</button></li>`).join("")
    || '<li class="cd-empty">Everything left is still good tomorrow.</li>';
  // tomorrow's order: perishables for one day, plus packaged goods about to run out
  $("cd-tomorrow").textContent = b.tomorrow_name;
  const lines = [...b.order.map((r) => ({ name: r.name, qty: qtyUnit(r.qty, r.unit), cost: r.cost })),
                 ...b.low.map((r) => ({ name: r.name, qty: `× ${number.format(r.qty)}`, note: "running low" }))];
  $("cd-order-total").textContent = b.order.length ? `≈ ${rs(b.order_total)}` : b.low.length ? plural(b.low.length, "item") : "Nothing";
  $("cd-order").innerHTML = lines.slice(0, 7).map((r) => `<li><span><b>${esc(r.qty)}</b> ${esc(r.name)}</span><small>${r.cost ? rs(r.cost) : esc(r.note)}</small></li>`).join("")
    || '<li class="cd-empty">Enough on the shelf for tomorrow.</li>';
  const send = $("cd-send");
  send.hidden = !lines.length;
  if (lines.length) {
    const msg = `Order for ${$("shop-name").textContent}, Gowribidanur, for ${b.tomorrow_name} morning:\n${lines.map((r) => `• ${r.qty} ${r.name}`).join("\n")}\nPlease confirm price and delivery time.`;
    send.href = `https://wa.me/?text=${encodeURIComponent(msg)}`;
  }
  // the outcome: the last 4 weeks again, ordering this way
  const o = b.outcome;
  $("cd-outcome").hidden = !(o && o.saved_month > 0);
  if (o && o.saved_month > 0) {
    $("cd-saved").textContent = rs(o.saved_month);
    $("cd-outcome-text").textContent = `In the last ${o.days} days ${rs(o.waste_actual)} of stock was thrown away. Ordering what Picoq suggests, `
      + `against the same sales, it would have been ${rs(o.waste_picoq)}. That's after counting the ${rs(o.missed_profit)} of profit a smaller order would have missed.`;
  }
}
function dayName(iso) {
  return new Intl.DateTimeFormat("en-IN", { weekday: "long", timeZone: "UTC" }).format(new Date(iso + "T00:00:00Z"));
}
$("cd-spoil").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-throw]");
  if (!btn) return;
  btn.disabled = true;
  try {
    const r = await api("/api/waste", { product_id: Number(btn.dataset.throw), qty: Number(btn.dataset.qty) });
    toast(`Written off: ${r.qty} ${r.name} (${rs(r.value)} at cost)`);
    refreshDashboard();
  } catch (err) { btn.disabled = false; toast("Couldn't save that. Try again."); }
});
$("closeday-hear").addEventListener("click", async () => {
  const btn = $("closeday-hear");
  btn.setAttribute("aria-busy", "true");
  try {
    const b = await api(`/api/insights/close?lang_code=${listenLang}`);
    const en = listenLang === "en" ? "" : (await api("/api/insights/close?lang_code=en")).reply;
    renderCloseDay(b);
    await speak(b.reply, listenLang, en);
  } catch { toast("Couldn't load today's briefing."); }
  finally { btn.removeAttribute("aria-busy"); }
});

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
    renderStock(data.areas ? data.areas.inventory.low_list : data.low_stock, data.stock_updated);
    if (data.areas) renderAreas(data);
    refreshHealth();
    refreshGst();
    refreshCloseDay();
    dashboardLoaded = true;
    setConnection("Synced", true);
  } catch {
    if (request !== dashboardRequest) return;
    setConnection(navigator.onLine ? "Can't reach Picoq" : "No internet", false);
    if (!dashboardLoaded) {
      for (const id of ["revenue", "bills", "items", "profit"]) {
        $(`trend-${id}`).textContent = "Unavailable";
      }
      $("chart").querySelector(".panel-placeholder").textContent = "Sales trend unavailable.";
      $("activity").querySelector(".panel-placeholder").textContent = "Shop activity unavailable.";
      $("low-stock").innerHTML = '<li class="panel-placeholder">Stock unavailable. It will load when Picoq is reachable.</li>';
      $("stock-updated").textContent = "Couldn’t check stock";
    }
  }
}

// --- the four areas: daily transactions, inventory, store insights (occupancy), sourcing ----------------------------
const hourName = (h) => `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`;
const hourSpan = (h) => `${h % 12 || 12}–${(h + 1) % 12 || 12} ${h + 1 < 12 ? "am" : "pm"}`;
const plural = (n, one, many = one + "s") => `${number.format(n)} ${n === 1 ? one : many}`;
const tile = (key, big, note) => { $(`tile-${key}`).textContent = big; $(`tile-${key}-note`).textContent = note; };

function renderAreas(data) {
  const { occupancy: occ, inventory: inv, sourcing: src } = data.areas;
  const { today, previous } = data;
  // daily transactions
  tile("sales", rs(today.revenue), today.bills
    ? `${plural(today.bills, "bill")} today · yesterday ${rs(previous.revenue)}`
    : `No sales yet today · yesterday ${rs(previous.revenue)}`);
  // inventory
  tile("stock", inv.low ? `${number.format(inv.low)} running low` : "Stock is fine",
    `${rs(inv.value)} on the shelf${inv.stuck ? ` · ${number.format(inv.stuck)} not moving` : ""}`);
  $("stock-facts").innerHTML = [
    ["Items on the shelf", number.format(inv.items), ""],
    ["Stock value (at cost)", rs(inv.value), ""],
    ["Running low", number.format(inv.low), inv.low ? "is-bad" : ""],
    ["Not moving (3 weeks)", inv.stuck ? `${number.format(inv.stuck)} · ${rs(inv.locked)}` : "0", inv.stuck ? "is-bad" : ""],
  ].map(([label, value, cls]) => `<div><span>${label}</span><strong class="${cls}">${value}</strong></div>`).join("");
  // store insights: occupancy
  const chairs = occ.unit === "services";
  if (chairs) {
    const pct = occ.today ? occ.today_pct : occ.typical_pct;
    tile("insights", `${pct}% chairs full`, `${occ.today ? "Today so far" : "On a typical day"}${occ.peak != null ? ` · busiest ${hourName(occ.peak)}` : ""}`);
  } else {
    tile("insights", occ.peak != null ? `Rush ${hourSpan(occ.peak)}` : "Not enough sales yet",
      occ.quiet != null ? `Quiet ${hourSpan(occ.quiet)} · about ${plural(occ.typical_day, "bill")} a day` : "Record sales to see busy hours");
  }
  $("busy-title").textContent = chairs ? "Chair occupancy" : "Occupancy: busy hours";
  $("busy-sub").textContent = chairs
    ? `${plural(occ.chairs, "chair")}, ${occ.per_hour} services an hour when full. A typical day uses ${occ.typical_pct}%.`
    : "Bills each hour on a typical day (last 4 weeks), and today so far.";
  const tips = [];
  if (occ.peak != null) tips.push(`Busiest ${hourSpan(occ.peak)}: ${chairs ? "keep both chairs staffed" : "have change and stock ready"}`);
  if (occ.quiet != null) tips.push(`Quietest ${hourSpan(occ.quiet)}: ${chairs ? "offer walk-in discounts" : "take deliveries then"}`);
  if (chairs) tips.push(`Today: ${plural(occ.today, "service")} of ${occ.per_day}`);
  $("busy-headline").innerHTML = tips.map((t) => `<span>${esc(t)}</span>`).join("");
  const top = chairs ? occ.per_hour : Math.max(1, ...occ.hours.map((h) => Math.max(h.typical, h.today)));
  const nowHour = Number(new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", hourCycle: "h23" }).format(new Date()));
  $("busy").innerHTML = occ.hours.map((h) => {
    const pct = (v) => `${Math.min(100, v / top * 100)}%`;
    const showToday = h.hour <= nowHour && occ.today > 0;
    const label = `${hourName(h.hour)}: usually ${h.typical} ${occ.unit}${chairs ? ` (${Math.round(h.typical / top * 100)}% full)` : ""}${showToday ? `, today ${h.today}` : ""}`;
    return `<li class="${h.hour === occ.peak ? "is-peak" : ""}" aria-label="${esc(label)}" title="${esc(label)}">
      <div class="track" aria-hidden="true"><span class="bar" style="--h:${pct(h.typical)}"></span>${showToday ? `<span class="now" style="--t:${pct(h.today)}"></span>` : ""}</div>
      <small aria-hidden="true">${h.hour % 12 || 12}${h.hour < 12 ? "a" : "p"}</small></li>`;
  }).join("");
  // sourcing
  const forTomorrow = src.buy.filter((b) => b.days_left === "tomorrow");
  tile("sourcing", src.buy.length ? `${plural(src.buy.length, "item")} to order` : "Nothing to order",
    forTomorrow.length ? `About ${rs(forTomorrow.reduce((n, b) => n + b.cost, 0))} for tomorrow morning`
    : src.buy.length ? `About ${rs(src.total)} for the next 2 weeks` : "Everything lasts more than a week");
  $("buy-sub").textContent = src.buy.length
    ? "Enough for 14 days of what sells, for items that will run out within a week."
    : "Nothing runs out this week. Picoq checks again after every sale.";
  $("buy-total").textContent = src.buy.length ? rs(src.total) : "";
  $("buy-list").innerHTML = src.buy.map((b) => `<li><strong>${esc(b.name)}</strong><span class="qty">${esc(b.unit ? qtyUnit(b.qty, b.unit) : "× " + number.format(b.qty))}</span>
    <small>${b.days_left === "tomorrow" ? "For tomorrow: fresh stock, bought daily" : `Runs out in about ${plural(Math.max(0, Math.round(b.days_left)), "day")}`}</small><span class="cost">≈ ${rs(b.cost)}</span></li>`).join("")
    || '<li class="panel-placeholder">Nothing to buy right now.</li>';
  const send = $("buy-send");
  send.hidden = !src.buy.length;
  if (src.buy.length) {
    const lines = src.buy.map((b) => `• ${b.unit ? qtyUnit(b.qty, b.unit) : number.format(b.qty) + " ×"} ${b.name}`).join("\n");
    send.href = `https://wa.me/?text=${encodeURIComponent(`Order for ${$("shop-name").textContent}, Gowribidanur:\n${lines}\nPlease confirm price and delivery time.`)}`;
  }
  $("deliveries").innerHTML = src.deliveries.map((d) => {
    const at = new Date(d.at);
    const items = d.items.map((i) => `${number.format(i.qty)} ${i.name}`).join(", ");
    return `<li class="activity-row"><span class="activity-icon activity-stock" aria-hidden="true"><svg class="icon"><use href="#i-box"></use></svg></span>
      <div class="activity-copy"><strong title="${esc(items)}">${esc(items)}</strong><small>${shopDay.format(at) === shopDay.format(new Date()) ? `Today ${salesTime.format(at)}` : salesDate.format(at)}</small></div>
      <strong class="activity-total">${rs(d.total)}</strong></li>`;
  }).join("") || '<li class="activity-empty">Say “received 20 Colgate at 82” when stock arrives and it shows here.</li>';
}

// "Add stock" / "Record a delivery": start the sentence in the box, ready to finish by voice or typing
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-fill]");
  if (!b) return;
  $("composer").scrollIntoView({ behavior: "smooth", block: "start" });
  const input = $("text");
  input.value = b.dataset.fill;
  input.focus({ preventScroll: true });
  input.setSelectionRange(input.value.length, input.value.length);
});

$("dashboard-date").textContent = shopDate.format(new Date());
window.addEventListener("online", () => {
  refreshDashboard(); flush(); loadShop();
  if (micProblem === "offline") { micProblem = ""; renderMic(); }
});
window.addEventListener("offline", () => {
  dashboardRequest += 1; setConnection("Offline", false);
  if (listening || counterRec) micFail("offline"); else { micProblem = "offline"; renderMic(); }
});
if (!navigator.onLine) micProblem = "offline";
renderMic();
renderNeeds();
refreshDashboard();

// Shop open / closed: kept by Picoq's server for this shop. Customers don't see it yet, and the page says so.
const shopButton = $("shop-open");
function renderShop(open) {
  shopButton.setAttribute("aria-pressed", String(open));
  shopButton.dataset.open = String(open);
  $("shop-open-label").textContent = open ? "Shop open" : "Shop closed";
}
async function loadShop() {
  try {
    const s = await api("/api/shop");
    renderShop(s.open);
    if (s.name) $("shop-name").textContent = s.name;
    if (s.page) { $("store-link").href = s.page; $("store-link").textContent = s.page.replace(/^https?:\/\//, ""); }
  } catch { /* keeps the last state shown */ }
}
shopButton.addEventListener("click", async () => {
  const next = shopButton.dataset.open !== "true";
  shopButton.disabled = true;
  try {
    renderShop((await api("/api/shop", { open: next })).open);
    toast(next ? "Marked open" : "Marked closed");
  } catch {
    toast("Couldn’t change it. Check your connection and try again.");
  } finally { shopButton.disabled = false; }
});
renderShop(true);
loadShop();

(async () => {
  try {
    const s = await api("/api/status");
    keys = s.keys;
    if (!Recognition && !(keys.sarvam && window.MediaRecorder)) { micProblem = "unsupported"; renderMic(); }
    $("keys").textContent = `Speech: ${keys.sarvam ? "Sarvam AI" : Recognition ? "browser" : "unsupported in this browser"} · Bill photos: ${keys.anthropic ? "enabled" : "key not set"}`;
  } catch (e) { $("keys").textContent = "Server not reachable."; }
  flush();
})();

// --- the demo's three businesses ------------------------------------------------------------------------------------
document.querySelectorAll("#store-switch [data-store]").forEach((b) => {
  b.setAttribute("aria-pressed", String(b.dataset.store === store));
  b.addEventListener("click", () => {
    if (b.dataset.store === store) return;
    try { localStorage.setItem("picoq-store", b.dataset.store); } catch (e) { /* storage blocked */ }
    location.reload();   // every panel, chart and conversation starts fresh for the other shop
  });
});

function renderOnline(o, kind) {
  const panel = $("online");
  panel.hidden = !o;
  if (!o) return;
  $("online-title").textContent = kind === "bakery" ? "Cake orders on WhatsApp" : "Slot bookings on WhatsApp";
  $("online-sub").textContent = kind === "bakery"
    ? "Customers order a cake and pay an advance; the bakery starts once it's paid."
    : "Customers pick a time and pay an advance; the barber hears once it's paid.";
  $("online-policy").innerHTML = o.policy.map((line) => `<li>${esc(line)}</li>`).join("");
  let live = "";
  if (o.open_times.length) live = `<h3>Open times at ${esc(o.shop)}</h3><div class="online-chips">${o.open_times.map((t) => `<span>${esc(t)}</span>`).join("")}</div>`;
  else if (o.cakes.length) live = `<h3>Cakes at ${esc(o.shop)} (per kg)</h3><div class="online-chips">${o.cakes.map((c) => `<span>${esc(c.name)} ${rs(c.price_per_kg)}</span>`).join("")}</div>`;
  else live = `<h3>How it works</h3><p>${kind === "bakery"
    ? "Customer types <b>cake</b> on WhatsApp → picks flavour and size → bakery taps Accept → customer pays the advance → bakery is told to start."
    : "Customer types <b>haircut</b> on WhatsApp → taps a time → pays the advance → the barber gets the booking."}</p>`;
  $("online-live").innerHTML = live;
  const book = $("online-book");
  book.textContent = "";
  book.insertAdjacentHTML("afterbegin", `${o.book_url.includes("wa.me") ? "Book on WhatsApp" : kind === "bakery" ? "Order a cake online" : "Book online"} <svg class="icon" aria-hidden="true"><use href="#i-up-right"/></svg>`);
  book.hidden = !o.book_url;
  if (o.book_url) book.href = o.book_url;
  $("online-note").textContent = o.live ? "Live from Picoq Local. AI assistants see the same times and prices." : "Sample policy. Each shop sets its own.";
}

(async () => {
  try {
    const s = await api("/api/stores");
    store = s.current;
    document.querySelectorAll("#store-switch [data-store]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.store === store)));
    $("shop-name").textContent = s.name;
    $("side-shop-name").textContent = s.name;
    document.title = `Picoq · ${s.name}`;
    EXAMPLES = s.examples;
    renderExamples();
    $("text").placeholder = s.placeholder;
    const scene = $("shop-scene");
    scene.dataset.store = s.key || store;
    if (store !== "kirana") scene.dataset.emoji = s.emoji; else delete scene.dataset.emoji;
    renderOnline(s.online, s.kind);
    if (store !== "kirana") $("ask-clear").dataset.say = "Make a clearance deal";
    if (s.kind === "barber" || s.kind === "bakery") $("shop-open-note").textContent = `Tap to change. AI assistants see ${s.kind === "bakery" ? "the cake prices" : "the open times"} and booking policy through Picoq's connector.`;
    else if (s.kind === "fresh") $("shop-open-note").textContent = "Tap to change. AI assistants see whether you're open, with today's prices.";
  } catch { /* the kirana page stays as it is */ }
})();


// --- stock health: the dark-store way of running stock, for one counter -----------------------------------------------
const lakh = (n) => (n >= 100000 ? `₹${number.format(Math.round(n / 1000) / 100)} L` : rs(n));
const dayShort = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
async function refreshHealth() {
  let h;
  try { h = await api("/api/stock/health"); } catch { return; }
  if (!h.items) { $("health").hidden = true; return; }
  $("health").hidden = false;
  const kpi = (label, value, note, bad) => `<div class="${bad ? "is-bad" : ""}"><span>${label}</span><strong>${value}</strong><small>${note}</small></div>`;
  $("health-kpis").innerHTML = [
    kpi("Stock-outs", `${h.stockout_rate}%`, `of selling items are empty · keep under ${h.stockout_limit}%`, h.stockout_rate > h.stockout_limit),
    kpi("Fill rate", `${h.fill_rate}%`, "of daily demand is on the shelf", h.fill_rate < 97),
    kpi("Days of cover", h.days_cover == null ? "—" : `${h.days_cover} days`, `stock turns ${h.turns}× a year`, h.days_cover > 45),
    kpi("Dead stock", lakh(h.dead_value), `${plural(h.dead.length, "item")} unsold in 30 days`, h.dead_value > 0),
    kpi("Shrinkage", `${h.shrink.pct}%`, h.shrink.counts ? `${rs(h.shrink.missing)} missing in ${plural(h.shrink.counts, "count")} · plan ${h.shrink.plan_pct}%` : "count a few items to measure it", h.shrink.pct > h.shrink.plan_pct),
  ].join("");
  const tips = [];
  tips.push(`<b>${h.a_count} of ${h.items} items make 80% of your sales.</b> Never let these run out: ${esc(h.a_items.slice(0, 5).map(shortName).join(", "))}${h.a_items.length > 5 ? "…" : ""}`);
  if (h.days_cover > 45) tips.push(`<b>${lakh(h.value)} of stock lasts about ${h.days_cover} days.</b> Dark stores keep days, not months: order smaller and more often, and that money is free for the shop.`);
  if (h.near_counter.length) tips.push(`<b>Keep near the counter:</b> ${esc(h.near_counter.map(shortName).join(", "))}, your fastest sellers, within reach.`);
  for (const f of h.festivals) tips.push(`<b>${esc(f.name)} ${f.days === 0 ? "today" : `in ${plural(f.days, "day")}`}:</b> stock up on ${esc(f.items.map(shortName).join(", "))} (about ${f.lift}× usual).`);
  $("health-tips").innerHTML = tips.map((t) => `<li>${t}</li>`).join("");
  $("health-reorder").innerHTML = h.reorder.length
    ? h.reorder.slice(0, 6).map((r) => `<li><span><b>${esc(shortName(r.name))}</b> <i class="abc abc-${r.class}">${r.class}</i><small>${number.format(r.stock)} left · reorder at ${number.format(r.reorder_at)}${r.festival ? ` · ${esc(r.festival)}` : ""}</small></span><strong>${number.format(r.order)}${r.unit ? " " + esc(r.unit) : ""}</strong></li>`).join("")
    : `<li class="panel-placeholder">Everything is above its reorder point (${h.lead_days}-day supplier lead time plus safety stock).</li>`;
  $("health-dead").innerHTML = h.dead.length
    ? h.dead.slice(0, 5).map((r) => `<li><span><b>${esc(shortName(r.name))}</b><small>${number.format(r.stock)} on the shelf</small></span><strong>${rs(r.value)}</strong></li>`).join("")
    : '<li class="panel-placeholder">No dead stock: everything sold in the last 30 days.</li>';
  $("health-count").innerHTML = h.to_count.map((r) => `<li><form class="count-form" data-count="${r.id}"><label><b>${esc(shortName(r.name))}</b><small>records say ${number.format(r.stock)}</small></label>
    <input name="n" type="number" inputmode="decimal" min="0" step="any" required aria-label="Counted ${esc(r.name)}" placeholder="${number.format(r.stock)}"><button class="go">Save</button></form></li>`).join("")
    + h.shrink.last.slice(0, 2).map((c) => `<li class="counted"><span><b>${esc(shortName(c.name))}</b><small>counted ${number.format(c.counted)} of ${number.format(c.expected)} · ${dayShort(c.at.slice(0, 10))}</small></span><strong class="${c.counted < c.expected ? "is-bad" : ""}">${c.counted < c.expected ? `−${number.format(c.expected - c.counted)}` : "✓"}</strong></li>`).join("");
}
$("health-count").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target.closest("[data-count]");
  const n = Number(f.elements.n.value);
  if (!(n >= 0)) return;
  f.querySelector("button").disabled = true;
  try {
    const r = await api("/api/stock/count", { product_id: Number(f.dataset.count), counted: n });
    toast(r.reply);
    refreshDashboard();
  } catch (err) { toast(`Couldn’t save the count: ${err.message}`); f.querySelector("button").disabled = false; }
});

// --- GST: returns prepared from what's recorded; the owner files on the portal ------------------------------------------
let gstPeriod = "";
const FORM_WHAT = { "GSTR-1": "Sales return", "GSTR-3B": "Monthly / quarterly tax", "CMP-08": "Composition tax", "GSTR-4": "Yearly composition return" };
async function refreshGst() {
  let g;
  try { g = await api(`/api/gst${gstPeriod ? `?period=${gstPeriod}` : ""}`); } catch { return; }
  $("gst-scheme").value = g.scheme;
  $("gst-filing").value = g.filing;
  $("gst-filing-wrap").hidden = g.scheme !== "regular";
  if (!$("gst-period").value) $("gst-period").value = g.start.slice(0, 7);
  if (document.activeElement !== $("gst-ca")) $("gst-ca").value = g.ca_fee || "";
  $("gst-period-label").textContent = `${g.period}${g.complete ? "" : " · so far"}`;
  const y = g.year;
  const facts = [
    ["Sales in " + g.period, rs(g.turnover), ""],
    g.scheme === "none" ? ["GST to pay", "₹0", ""] : ["GST to pay", rs(g.payable), g.payable ? "is-bad" : ""],
    g.scheme === "regular" ? ["Input credit (estimate)", rs(g.itc), ""] : ["Tax-free sales", rs(g.nil_rated), ""],
    [g.scheme === "composition" ? "Composition limit used" : "Registration limit used", `${y.share}%`, y.share > 80 ? "is-bad" : ""],
  ];
  $("gst-facts").innerHTML = facts.map(([l, v, c]) => `<div><span>${esc(l)}</span><strong class="${c}">${v}</strong></div>`).join("");
  const today = new Date().toISOString().slice(0, 10);
  $("gst-returns").innerHTML = g.returns.length ? g.returns.map((r) => {
    const days = Math.round((new Date(r.due) - new Date(today)) / 86400000);
    return `<li><span class="gst-form">${esc(r.form)}</span><span><b>${esc(FORM_WHAT[r.form] || r.form)}</b><small>${esc(r.what)}</small></span>
      <span class="gst-due ${days <= 7 ? "is-soon" : ""}">Due ${dayShort(r.due)}<small>${days < 0 ? "past due" : days === 0 ? "today" : `in ${plural(days, "day")}`}</small></span>
      <strong>${r.amount == null ? "" : rs(r.amount)}</strong></li>`;
  }).join("") : `<li class="gst-limit"><div class="gst-bar" style="--w:${Math.min(100, y.share)}%"><span></span></div>
      <small>${lakh(y.turnover)} sold since ${dayShort(y.from)} · limit ${lakh(y.limit)} for ${y.kind}${y.cross_on ? ` · at this pace you cross it around ${dayShort(y.cross_on)}` : ""}</small></li>`;
  const notes = [...g.notes];
  if (g.saving_year) notes.unshift(`You pay your CA about ${rs(g.saving_year)} a year for returns. With Picoq preparing them, keep the CA for a once-a-year check.`);
  if (g.unrated.length) notes.push(`No HSN code yet for: ${g.unrated.join(", ")}. Add it below.`);
  $("gst-notes").innerHTML = notes.map((n) => `<li>${esc(n)}</li>`).join("");
  $("gst-rates").innerHTML = `<tr><th>GST rate</th><th class="n">Sales incl. GST</th><th class="n">Taxable value</th><th class="n">CGST</th><th class="n">SGST</th></tr>`
    + (g.rates.map((r) => `<tr><td>${r.rate}%</td><td class="n">${rs(r.value)}</td><td class="n">${rs(r.taxable)}</td><td class="n">${rs(r.cgst)}</td><td class="n">${rs(r.sgst)}</td></tr>`).join("")
    || '<tr><td colspan="5" class="panel-placeholder">No sales in this period.</td></tr>');
  $("gst-hsn-panel").hidden = !g.hsn;
  if (g.hsn) $("gst-hsn").innerHTML = `<tr><th>HSN</th><th class="n">Rate</th><th class="n">Qty</th><th class="n">Taxable</th><th class="n">Tax</th></tr>`
    + g.hsn.map((h) => `<tr><td>${esc(h.hsn)}<span class="hint">${esc(h.items)}</span></td><td class="n">${h.rate}%</td><td class="n">${number.format(h.qty)} ${esc(h.uqc)}</td><td class="n">${rs(h.taxable)}</td><td class="n">${rs(h.cgst + h.sgst)}</td></tr>`).join("");
  const RATES = [0, 5, 18, 40];
  $("gst-products").innerHTML = `<tr><th>Item</th><th class="n">GST</th><th class="n">HSN</th></tr>` + g.products.map((p) => `<tr data-gst="${p.id}"><td>${esc(p.name)}</td>
    <td class="n"><select aria-label="GST rate for ${esc(p.name)}">${RATES.map((r) => `<option value="${r}" ${r === p.rate ? "selected" : ""}>${r}%</option>`).join("")}</select></td>
    <td class="n"><input value="${esc(p.hsn || "")}" inputmode="numeric" maxlength="8" size="7" aria-label="HSN for ${esc(p.name)}"></td></tr>`).join("");
  // the tile on the overview
  tile("gst", g.scheme === "none" ? "Below the limit" : g.payable ? `${rs(g.payable)} to pay` : "Nothing to pay",
    g.scheme === "none" ? `${lakh(y.turnover)} of ${lakh(y.limit)} this year`
    : g.returns[0] ? `${g.returns.find((r) => r.amount != null)?.form || g.returns[0].form} due ${dayShort((g.returns.find((r) => r.amount != null) || g.returns[0]).due)}` : g.period);
}
const saveGst = async (body) => {
  try { await api("/api/gst/settings", body); refreshGst(); } catch (e) { toast(`Couldn’t save: ${e.message}`); }
};
$("gst-scheme").addEventListener("change", (e) => saveGst({ gst_scheme: e.target.value }));
$("gst-filing").addEventListener("change", (e) => saveGst({ gst_filing: e.target.value }));
$("gst-ca").addEventListener("change", (e) => saveGst({ ca_fee: Number(e.target.value) || 0 }));
$("gst-period").addEventListener("change", (e) => { gstPeriod = e.target.value; refreshGst(); });
$("gst-setup").addEventListener("submit", (e) => e.preventDefault());
$("gst-products").addEventListener("change", async (e) => {
  const row = e.target.closest("[data-gst]");
  if (!row) return;
  const rate = Number(row.querySelector("select").value), hsn = row.querySelector("input").value.replace(/\D/g, "");
  try { await api(`/api/products/${row.dataset.gst}/gst`, { rate, hsn }); toast("GST rate saved"); refreshGst(); }
  catch (err) { toast(`Couldn’t save: ${err.message}`); }
});
$("gst-sheet").addEventListener("click", async () => {
  try {
    const res = await fetch(`/api/gst/sheet.csv${gstPeriod ? `?period=${gstPeriod}` : ""}`, { headers: { "X-Picoq-Store": store } });
    if (!res.ok) throw new Error(res.statusText);
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url; a.download = `picoq-gst-${gstPeriod || $("gst-period").value || "period"}.csv`;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) { toast(`Couldn’t make the sheet: ${e.message}`); }
});
