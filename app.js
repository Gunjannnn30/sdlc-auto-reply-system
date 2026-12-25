/* Kelvin Support · Read-only Production Operations Workbench (XSS-safe DOM APIs only) */
const state = {
  items: [],
  summary: null,
  reportText: "",
  view: "inbox",
  filter: "all",
  intent: "all",
  risk: "all",
  language: "all",
  lookup: "all",
  sort: "id_asc",
  query: "",
  selected: "",
  multiThreadsOnly: false,
};

const VIEW_META = {
  inbox: {
    crumb: "INBOX QUEUE",
    title: "Reply workbench",
    subtitle: "Traceable decisions grounded in the ticket export. Routine replies suppress duplicates; risky cases route to a person.",
  },
  threads: {
    crumb: "THREADS",
    title: "Grouped ticket threads",
    subtitle: "Multiple follow-ups referencing the same ticket share one consistent reply and suppress duplicate sends.",
  },
  analytics: {
    crumb: "ANALYTICS & POLICY",
    title: "Guardrail analytics",
    subtitle: "Live breakdown of route decisions, intents, languages, lookup outcomes, and safety validations.",
  },
  report: {
    crumb: "REPORT & EXPORTS",
    title: "Run report & exports",
    subtitle: "Inspect the plain-text run report or export sanitized CSV / JSON records for operational review.",
  },
};

const routeLabels = { auto_reply: "Reply ready", review: "Agent review", hand_off: "Hand-off" };
const routeClass = { auto_reply: "auto", review: "review", hand_off: "hand" };
const riskWeight = { high: 3, medium: 2, low: 1 };
const $ = (selector) => document.querySelector(selector);

let toastTimer = null;
function showToast(message) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
}

function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== "") node.textContent = text;
  return node;
}

function formatStamp(value) {
  if (!value) return "Not available";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Kolkata",
  }).format(date) + " IST";
}

function formatAgeDelta(received, exported) {
  if (!received || !exported) return "—";
  const a = new Date(received).getTime();
  const b = new Date(exported).getTime();
  if (Number.isNaN(a) || Number.isNaN(b)) return "—";
  const mins = Math.round((a - b) / 60000);
  const abs = Math.abs(mins);
  const h = Math.floor(abs / 60);
  const m = abs % 60;
  const label = h > 0 ? `${h}h ${m}m` : `${m}m`;
  return mins >= 0 ? `+${label} after export` : `${label} before export`;
}

function makePill(route) {
  const pill = el("span", `decision-pill ${routeClass[route] || "hand"}`, routeLabels[route] || route.replaceAll("_", " "));
  return pill;
}

function hasActiveFilters() {
  return (
    state.filter !== "all" ||
    state.intent !== "all" ||
    state.risk !== "all" ||
    state.language !== "all" ||
    state.lookup !== "all" ||
    state.query !== ""
  );
}

function filteredItems() {
  const q = state.query.toLowerCase();
  const list = state.items.filter((item) => {
    if (state.filter !== "all" && item.route !== state.filter) return false;
    if (state.intent !== "all" && item.intent !== state.intent) return false;
    if (state.risk !== "all" && item.risk !== state.risk) return false;
    if (state.language !== "all" && item.language !== state.language) return false;
    if (state.lookup !== "all" && item.ticket_lookup !== state.lookup) return false;
    if (!q) return true;
    const haystack = [
      item.message_id,
      item.thread,
      item.intent,
      item.language,
      item.ticket_reference,
      ...(item.order_references || []),
      ...(item.products || []),
      ...(item.personal_data_flags || []),
      item.reason,
      item.reply_text,
    ].join(" ").toLowerCase();
    return haystack.includes(q);
  });

  list.sort((a, b) => {
    if (state.sort === "received_desc") return new Date(b.received) - new Date(a.received);
    if (state.sort === "received_asc") return new Date(a.received) - new Date(b.received);
    if (state.sort === "risk_desc") {
      return (riskWeight[b.risk] || 0) - (riskWeight[a.risk] || 0) || a.message_id.localeCompare(b.message_id);
    }
    return a.message_id.localeCompare(b.message_id);
  });
  return list;
}

function buildSafetyChecks(item) {
  const hasDraft = Boolean(item.reply_text);
  const lengthOk = !hasDraft || item.reply_text.length <= 500;
  const piiOk = !(item.personal_data_flags?.length && hasDraft && /\d{10,}/.test(item.reply_text));
  const groundedOk = item.validation === "passed";
  const tsOk = !item.source_ticket || !hasDraft || item.reply_text.includes(item.ticket_export_time || "");
  const langOk = item.language !== "hinglish" || !hasDraft || /\b(namaste|mein|hai|karein|dhanyavaad)\b/i.test(item.reply_text);
  const promiseOk = item.validation === "passed";
  return [
    { label: "No PII echoed", status: piiOk ? "ok" : "warn" },
    { label: "Grounded refs", status: groundedOk ? "ok" : "warn" },
    { label: hasDraft && item.source_ticket ? "Export time quoted" : "No quote needed", status: tsOk ? (hasDraft && item.source_ticket ? "ok" : "neutral") : "warn" },
    { label: "No promises", status: promiseOk ? "ok" : "warn" },
    { label: "Language matched", status: hasDraft ? (langOk ? "ok" : "warn") : "neutral" },
    { label: hasDraft ? `${item.reply_text.length}/500 chars` : "No auto draft", status: lengthOk ? (hasDraft ? "ok" : "neutral") : "warn" },
  ];
}

function setCounts() {
  const counts = { auto_reply: 0, review: 0, hand_off: 0 };
  let uniqueSends = 0;
  let suppressed = 0;
  let piiCount = 0;
  const threads = new Set();

  for (const item of state.items) {
    counts[item.route] = (counts[item.route] || 0) + 1;
    if (item.send_action === "send_once") uniqueSends += 1;
    if (item.send_action === "suppress_duplicate") suppressed += 1;
    if (item.personal_data_flags?.length) piiCount += 1;
    threads.add(item.thread || item.message_id);
  }

  $("#metric-total").textContent = String(state.items.length).padStart(2, "0");
  $("#metric-auto").textContent = String(counts.auto_reply || 0).padStart(2, "0");
  $("#metric-auto-sub").textContent = `${uniqueSends} unique send${uniqueSends === 1 ? "" : "s"} · ${suppressed} suppressed`;
  $("#metric-review").textContent = String(counts.review || 0).padStart(2, "0");
  $("#metric-handoff").textContent = String(counts.hand_off || 0).padStart(2, "0");
  $("#metric-handoff-sub").textContent = `${piiCount} PII redacted · actionable reasons`;

  $("#nav-total").textContent = String(state.items.length);
  $("#nav-threads").textContent = String(threads.size);
  $("#count-all").textContent = String(state.items.length);
  $("#count-auto").textContent = String(counts.auto_reply || 0);
  $("#count-review").textContent = String(counts.review || 0);
  $("#count-handoff").textContent = String(counts.hand_off || 0);
}

function populateIntentFilter() {
  const select = $("#filter-intent");
  const intents = [...new Set(state.items.map((x) => x.intent))].sort();
  select.replaceChildren(el("option", "", "All intents"));
  select.firstChild.value = "all";
  for (const intent of intents) {
    const opt = el("option", "", intent.replaceAll("_", " "));
    opt.value = intent;
    select.append(opt);
  }
}

function renderList() {
  const list = $("#message-list");
  list.replaceChildren();
  const items = filteredItems();
  $("#btn-reset-filters").hidden = !hasActiveFilters();
  $("#search-clear").hidden = !state.query;
  $("#visible-count").textContent = `${items.length} of ${state.items.length} messages`;

  if (!items.length) {
    const empty = el("div", "no-results");
    empty.append(el("p", "", "No messages match the current filters."));
    const reset = el("button", "btn-secondary", "Reset all filters");
    reset.type = "button";
    reset.addEventListener("click", resetFilters);
    empty.append(reset);
    list.append(empty);
    return;
  }

  for (const item of items) {
    const row = el("button", `message-row${item.message_id === state.selected ? " selected" : ""}`);
    row.type = "button";
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", String(item.message_id === state.selected));

    const id = el("span", "message-id", item.message_id);
    const copy = el("span", "message-copy");
    const title = el("span", "message-title", item.reason);
    const sub = el("span", "message-sub");

    sub.append(el("span", "mini-tag", item.intent.replaceAll("_", " ")));
    if (item.ticket_reference) {
      sub.append(el("span", "", item.ticket_reference));
    } else if (item.order_references?.length) {
      sub.append(el("span", "", item.order_references[0]));
    }
    if (item.language === "hinglish") sub.append(el("span", "mini-tag hinglish", "Hinglish"));
    if (item.personal_data_flags?.length) sub.append(el("span", "mini-tag pii", "PII"));
    if (item.send_action === "suppress_duplicate") sub.append(el("span", "mini-tag dup", "Dedup"));

    copy.append(title, sub);
    row.append(id, copy, makePill(item.route));
    row.addEventListener("click", () => selectMessage(item.message_id));
    list.append(row);
  }
}

function addDetailSection(parent, label, content) {
  const section = el("section", "detail-section");
  if (label) section.append(el("div", "section-label", label));
  section.append(content);
  parent.append(section);
  return section;
}

function renderDetail() {
  const panel = $("#detail-panel");
  panel.replaceChildren();
  const visible = filteredItems();
  const item = state.items.find((entry) => entry.message_id === state.selected);

  if (!item) {
    panel.append(el("div", "empty-state", "Choose a message to inspect its decision, traceability, and safety checks."));
    return;
  }

  // Prev / Next navigation bar
  const idx = visible.findIndex((entry) => entry.message_id === item.message_id);
  const navBar = el("div", "detail-nav-bar");
  const posText = idx >= 0 ? `Message ${idx + 1} of ${visible.length} (filtered)` : `Viewing ${item.message_id}`;
  navBar.append(el("span", "detail-nav-pos", posText));

  const navBtns = el("div", "detail-nav-btns");
  const prevBtn = el("button", "icon-btn", "← Prev");
  prevBtn.type = "button";
  prevBtn.disabled = idx <= 0;
  prevBtn.addEventListener("click", () => { if (idx > 0) selectMessage(visible[idx - 1].message_id); });

  const nextBtn = el("button", "icon-btn", "Next →");
  nextBtn.type = "button";
  nextBtn.disabled = idx < 0 || idx >= visible.length - 1;
  nextBtn.addEventListener("click", () => { if (idx >= 0 && idx < visible.length - 1) selectMessage(visible[idx + 1].message_id); });

  navBtns.append(prevBtn, nextBtn);
  navBar.append(navBtns);
  panel.append(navBar);

  // Header
  const top = el("div", "detail-top");
  const titleBlock = el("div");
  titleBlock.append(el("h2", "detail-title", item.message_id));
  const refText = item.ticket_reference
    ? `SERVICE REQUEST · ${item.ticket_reference}`
    : item.order_references?.length
      ? `ORDER REF · ${item.order_references.join(", ")}`
      : "NO TICKET REFERENCE";
  titleBlock.append(el("div", "detail-ref", refText));

  const badges = el("div", "detail-badges");
  badges.append(el("span", `risk-badge ${item.risk}`, `${item.risk} risk`), makePill(item.route));
  top.append(titleBlock, badges);
  panel.append(top);

  // Rationale card
  panel.append(el("div", `reason-card ${routeClass[item.route] || "hand"}`, item.reason));

  // Metadata grid
  const meta = el("div", "detail-meta");
  const cells = [
    ["Intent", item.intent.replaceAll("_", " ")],
    ["Lookup", item.ticket_lookup],
    ["Language", item.language || "—"],
    ["Validation", item.validation || "—"],
    ["Received", formatStamp(item.received)],
    ["Sender", item.sender || "(not in sample export)"],
  ];
  if (item.order_references?.length) cells.push(["Orders", item.order_references.join(", ")]);
  if (item.products?.length) cells.push(["Products", item.products.join(", ")]);
  if (item.personal_data_flags?.length) cells.push(["Redacted PII", item.personal_data_flags.join(", ")]);
  cells.push([
    "Delivery action",
    item.send_action === "suppress_duplicate"
      ? "Duplicate suppressed"
      : item.send_action === "send_once"
        ? "Send once (thread lead)"
        : "No automatic send",
  ]);
  for (const [label, value] of cells) {
    const cell = el("div", "meta-cell");
    cell.append(el("span", "", label), el("strong", "", value || "—"));
    meta.append(cell);
  }
  panel.append(meta);

  // Source record traceability
  if (item.source_ticket) {
    const record = el("div", "record-box");
    const recCells = [
      ["Matched ticket", item.source_ticket],
      ["Snapshot export", formatStamp(item.ticket_export_time)],
      ["Snapshot age", formatAgeDelta(item.received, item.ticket_export_time)],
    ];
    for (const [label, value] of recCells) {
      const cell = el("div");
      cell.append(el("span", "", label), el("strong", "", value));
      record.append(cell);
    }
    addDetailSection(panel, "Source record traceability", record);
  } else if (item.ticket_candidates?.length) {
    const wrap = el("div", "candidates-row");
    for (const cand of item.ticket_candidates) wrap.append(el("span", "candidate-chip", cand));
    wrap.append(el("span", "char-count", "Partial reference — never guessed"));
    addDetailSection(panel, "Ambiguous lookup candidates", wrap);
  }

  // Thread siblings
  const siblings = state.items.filter((x) => x.thread === item.thread);
  if (siblings.length > 1) {
    const list = el("div", "sibling-list");
    for (const sib of siblings) {
      const btn = el("button", `sibling-btn${sib.message_id === item.message_id ? " current" : ""}`);
      btn.type = "button";
      const tag = sib.send_action === "send_once" ? "lead" : sib.send_action === "suppress_duplicate" ? "dup" : sib.route;
      btn.textContent = `${sib.message_id} · ${tag}`;
      btn.addEventListener("click", () => selectMessage(sib.message_id));
      list.append(btn);
    }
    addDetailSection(panel, `Conversation thread (${item.thread} · ${siblings.length} emails)`, list);
  }

  // Draft reply
  const draftWrap = el("div");
  if (item.reply_text) {
    const head = el("div", "reply-head");
    const label = el("span", "section-label", item.route === "review" ? "Draft for agent review" : "Verified reply draft");
    label.style.marginBottom = "0";
    const tools = el("div", "reply-tools");
    tools.append(el("span", "char-count", `${item.reply_text.length} / 500 chars`));
    const copy = el("button", "copy-btn", "Copy draft");
    copy.type = "button";
    copy.addEventListener("click", () => copyText(item.reply_text, "Reply draft copied to clipboard"));
    tools.append(copy);
    head.append(label, tools);
    draftWrap.append(head, el("div", "reply-box", item.reply_text));
  } else {
    draftWrap.append(
      el(
        "div",
        "no-reply-note",
        "No automatic reply composed. This message is routed directly to a human owner with the reason recorded above."
      )
    );
  }
  addDetailSection(panel, item.reply_text ? "" : "Draft reply", draftWrap);

  // 6-point safety checks
  const checks = el("div", "checks-grid");
  for (const check of buildSafetyChecks(item)) {
    const badge = el("div", `check-item ${check.status === "ok" ? "" : check.status}`);
    badge.append(el("span", "", check.status === "ok" ? "✓" : check.status === "warn" ? "!" : "·"), el("span", "", check.label));
    checks.append(badge);
  }
  addDetailSection(panel, "Automated safety checks", checks);
}

function renderThreads() {
  const grid = $("#thread-grid");
  grid.replaceChildren();
  const byThread = new Map();
  for (const item of state.items) {
    const key = item.thread || item.message_id;
    if (!byThread.has(key)) byThread.set(key, []);
    byThread.get(key).push(item);
  }

  let groups = [...byThread.entries()].map(([id, messages]) => ({ id, messages }));
  groups.sort((a, b) => b.messages.length - a.messages.length || a.id.localeCompare(b.id));
  if (state.multiThreadsOnly) groups = groups.filter((g) => g.messages.length > 1);

  if (!groups.length) {
    grid.append(el("div", "empty-state", "No threads match this filter."));
    return;
  }

  for (const group of groups) {
    const lead = group.messages[0];
    const suppressed = group.messages.filter((m) => m.send_action === "suppress_duplicate").length;
    const card = el("article", `thread-card${group.messages.length > 1 ? " multi" : ""}`);

    const head = el("div", "thread-card-head");
    const left = el("div");
    left.append(el("div", "thread-card-title", group.id));
    left.append(
      el(
        "div",
        "thread-card-meta",
        `${group.messages.length} email${group.messages.length === 1 ? "" : "s"} · ${suppressed} duplicate${suppressed === 1 ? "" : "s"} suppressed`
      )
    );
    head.append(left, makePill(lead.route));
    card.append(head);

    if (lead.reply_text) {
      card.append(el("div", "thread-preview", lead.reply_text));
    } else {
      card.append(el("div", "thread-preview", lead.reason));
    }

    const itemsWrap = el("div", "thread-items");
    for (const msg of group.messages) {
      const btn = el("button", "thread-msg-btn");
      btn.type = "button";
      const leftPart = el("span");
      leftPart.append(el("span", "thread-msg-id", msg.message_id), document.createTextNode(` · ${msg.intent.replaceAll("_", " ")}`));
      const rightPart = el("span", "char-count", msg.send_action === "suppress_duplicate" ? "duplicate suppressed" : msg.send_action === "send_once" ? "send once" : msg.route);
      btn.append(leftPart, rightPart);
      btn.addEventListener("click", () => {
        switchView("inbox");
        selectMessage(msg.message_id);
      });
      itemsWrap.append(btn);
    }
    card.append(itemsWrap);
    grid.append(card);
  }
}

function renderBarCard(title, counts, total, colorFn) {
  const card = el("article", "chart-card");
  card.append(el("h3", "", title));
  const list = el("div", "bar-list");
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));

  for (const [key, value] of entries) {
    const pct = total ? Math.round((value / total) * 100) : 0;
    const row = el("div", "bar-row");
    row.append(el("span", "bar-label", key.replaceAll("_", " ")));
    const track = el("div", "bar-track");
    const fill = el("div", `bar-fill ${colorFn ? colorFn(key) : ""}`);
    fill.style.width = `${Math.max(pct, value > 0 ? 4 : 0)}%`;
    track.append(fill);
    row.append(track, el("span", "bar-value", `${value} (${pct}%)`));
    list.append(row);
  }
  card.append(list);
  return card;
}

function renderAnalytics() {
  const total = state.items.length;
  const countBy = (fn) => state.items.reduce((acc, item) => {
    const k = fn(item);
    acc[k] = (acc[k] || 0) + 1;
    return acc;
  }, {});

  const passed = state.items.filter((x) => x.validation === "passed").length;
  const uniqueSends = state.items.filter((x) => x.send_action === "send_once").length;
  const suppressed = state.items.filter((x) => x.send_action === "suppress_duplicate").length;
  const pii = state.items.filter((x) => x.personal_data_flags?.length).length;

  const kpis = $("#analytics-kpis");
  kpis.replaceChildren();
  for (const [label, value, sub] of [
    ["Validation pass rate", total ? `${Math.round((passed / total) * 100)}%` : "—", `${passed} of ${total} drafts/decisions passed`],
    ["Unique outbound sends", String(uniqueSends), `${suppressed} follow-up duplicates suppressed`],
    ["PII redacted emails", String(pii), "Zero raw digits stored or echoed"],
    ["LLM API cost", "$0.00", "Deterministic Python stdlib only"],
  ]) {
    const card = el("article", "kpi-card");
    card.append(el("span", "", label), el("strong", "", value), el("small", "", sub));
    kpis.append(card);
  }

  const grid = $("#analytics-grid");
  grid.replaceChildren(
    renderBarCard("Route decisions", countBy((x) => x.route), total, (k) => k === "hand_off" ? "red" : k === "review" ? "amber" : ""),
    renderBarCard("Intent breakdown", countBy((x) => x.intent), total, (k) => ["safety", "legal", "refund", "complaint"].includes(k) ? "red" : ["cancellation", "new_booking"].includes(k) ? "amber" : "slate"),
    renderBarCard("Risk profile", countBy((x) => x.risk), total, (k) => k === "high" ? "red" : k === "medium" ? "amber" : ""),
    renderBarCard("Lookup & language", {
      ...countBy((x) => `lookup: ${x.ticket_lookup}`),
      ...countBy((x) => `lang: ${x.language}`),
    }, total, (k) => k.includes("ambiguous") ? "amber" : k.includes("missing") ? "slate" : ""),
  );
}

function renderReport() {
  const pre = $("#report-content");
  pre.textContent = state.reportText || "Run report file (output/run-report.txt) could not be loaded.";
}

function selectMessage(messageId) {
  state.selected = messageId;
  renderList();
  renderDetail();
}

function switchView(view) {
  if (!VIEW_META[view]) return;
  state.view = view;
  const meta = VIEW_META[view];
  $("#breadcrumb-view").textContent = meta.crumb;
  $("#page-title").textContent = meta.title;
  $("#page-subtitle").textContent = meta.subtitle;

  document.querySelectorAll(".view-pane").forEach((pane) => {
    const active = pane.id === `view-${view}`;
    pane.hidden = !active;
    pane.classList.toggle("active", active);
  });
  document.querySelectorAll(".nav-item").forEach((btn) => {
    const active = btn.dataset.view === view;
    btn.classList.toggle("active", active);
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  document.querySelectorAll(".mobile-tab").forEach((tab) => {
    const active = tab.dataset.view === view;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });

  if (view === "threads") renderThreads();
  if (view === "analytics") renderAnalytics();
  if (view === "report") renderReport();
}

function resetFilters() {
  state.filter = "all";
  state.intent = "all";
  state.risk = "all";
  state.language = "all";
  state.lookup = "all";
  state.sort = "id_asc";
  state.query = "";
  $("#filter-intent").value = "all";
  $("#filter-risk").value = "all";
  $("#filter-language").value = "all";
  $("#filter-lookup").value = "all";
  $("#sort-by").value = "id_asc";
  $("#search").value = "";
  document.querySelectorAll(".filter").forEach((btn) => btn.classList.toggle("active", btn.dataset.filter === "all"));
  renderList();
  renderDetail();
}

async function copyText(text, successMsg) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(successMsg);
  } catch {
    showToast("Clipboard unavailable in this browser context");
  }
}

function csvCell(value) {
  const s = Array.isArray(value) ? value.join("; ") : String(value ?? "");
  return `"${s.replaceAll('"', '""')}"`;
}

function downloadBlob(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  showToast(`Downloaded ${filename}`);
}

function exportCsv() {
  if (!state.items.length) return;
  const cols = [
    "message_id", "received", "thread", "language", "intent", "risk",
    "ticket_reference", "order_references", "products", "personal_data_flags",
    "ticket_lookup", "ticket_candidates", "route", "send_action", "validation",
    "source_ticket", "ticket_export_time", "reason", "reply_text",
  ];
  const lines = [cols.join(",")];
  for (const item of state.items) {
    lines.push(cols.map((c) => csvCell(item[c])).join(","));
  }
  downloadBlob("kelvin-decisions.csv", lines.join("\n") + "\n", "text/csv;charset=utf-8");
}

function toggleShortcuts(force) {
  const modal = $("#shortcuts-modal");
  const show = typeof force === "boolean" ? force : modal.hidden;
  modal.hidden = !show;
}

async function loadData() {
  $("#error-banner").hidden = true;
  try {
    const [decRes, repRes] = await Promise.all([
      fetch(new URL("output/decisions.json", document.baseURI)),
      fetch(new URL("output/run-report.txt", document.baseURI)),
    ]);
    if (!decRes.ok) throw new Error(`decisions.json returned HTTP ${decRes.status}`);
    const data = await decRes.json();
    if (!Array.isArray(data.messages) || !data.messages.length) {
      throw new Error("No decision rows were found in output/decisions.json.");
    }
    state.items = data.messages;
    state.summary = data.summary || null;
    state.selected = state.items[0].message_id;
    state.reportText = repRes.ok ? await repRes.text() : "";

    const snapshot = state.summary?.ticket_export_time || state.items.find((x) => x.ticket_export_time)?.ticket_export_time;
    $("#snapshot-time").textContent = formatStamp(snapshot);

    setCounts();
    populateIntentFilter();
    renderList();
    renderDetail();
    renderThreads();
    renderAnalytics();
    renderReport();
  } catch (error) {
    $("#error-message").textContent = `${error.message} Make sure you serve this folder over HTTP (e.g. python -m http.server 8000).`;
    $("#error-banner").hidden = false;
    $("#message-list").replaceChildren(el("div", "no-results", "Could not load decision data."));
  }
}

// Bind events
document.querySelectorAll("[data-view]").forEach((btn) =>
  btn.addEventListener("click", () => switchView(btn.dataset.view))
);
document.querySelectorAll(".filter").forEach((btn) =>
  btn.addEventListener("click", () => {
    document.querySelectorAll(".filter").forEach((x) => x.classList.toggle("active", x === btn));
    state.filter = btn.dataset.filter;
    renderList();
    renderDetail();
  })
);
$("#search").addEventListener("input", (e) => {
  state.query = e.target.value.trim();
  renderList();
  renderDetail();
});
$("#search-clear").addEventListener("click", () => {
  state.query = "";
  $("#search").value = "";
  renderList();
  renderDetail();
  $("#search").focus();
});
$("#filter-intent").addEventListener("change", (e) => { state.intent = e.target.value; renderList(); renderDetail(); });
$("#filter-risk").addEventListener("change", (e) => { state.risk = e.target.value; renderList(); renderDetail(); });
$("#filter-language").addEventListener("change", (e) => { state.language = e.target.value; renderList(); renderDetail(); });
$("#filter-lookup").addEventListener("change", (e) => { state.lookup = e.target.value; renderList(); renderDetail(); });
$("#sort-by").addEventListener("change", (e) => { state.sort = e.target.value; renderList(); renderDetail(); });
$("#btn-reset-filters").addEventListener("click", resetFilters);
$("#threads-multi-only").addEventListener("change", (e) => { state.multiThreadsOnly = e.target.checked; renderThreads(); });

$("#btn-export-csv").addEventListener("click", exportCsv);
$("#btn-download-csv").addEventListener("click", exportCsv);
$("#btn-download-json").addEventListener("click", () =>
  downloadBlob("decisions.json", JSON.stringify({ summary: state.summary, messages: state.items }, null, 2) + "\n", "application/json")
);
$("#btn-download-report").addEventListener("click", () =>
  downloadBlob("run-report.txt", state.reportText, "text/plain;charset=utf-8")
);
$("#btn-copy-report").addEventListener("click", () => copyText(state.reportText, "Run report copied to clipboard"));
$("#btn-retry").addEventListener("click", loadData);

$("#open-shortcuts").addEventListener("click", () => toggleShortcuts(true));
$("#close-shortcuts").addEventListener("click", () => toggleShortcuts(false));
$("#shortcuts-modal").addEventListener("click", (e) => { if (e.target.id === "shortcuts-modal") toggleShortcuts(false); });

// Keyboard shortcuts
document.addEventListener("keydown", (e) => {
  const tag = (e.target.tagName || "").toLowerCase();
  const typing = tag === "input" || tag === "textarea" || tag === "select";

  if (e.key === "Escape") {
    if (!$("#shortcuts-modal").hidden) { toggleShortcuts(false); return; }
    if (typing) { e.target.blur(); return; }
  }
  if (typing) return;

  if (e.key === "?") { e.preventDefault(); toggleShortcuts(); return; }
  if (e.key === "/") {
    e.preventDefault();
    if (state.view !== "inbox") switchView("inbox");
    $("#search").focus();
    return;
  }
  if (state.view === "inbox" && (e.key === "j" || e.key === "ArrowDown" || e.key === "k" || e.key === "ArrowUp")) {
    e.preventDefault();
    const visible = filteredItems();
    if (!visible.length) return;
    const idx = visible.findIndex((x) => x.message_id === state.selected);
    const delta = e.key === "j" || e.key === "ArrowDown" ? 1 : -1;
    const next = idx < 0 ? 0 : Math.min(Math.max(idx + delta, 0), visible.length - 1);
    selectMessage(visible[next].message_id);
    return;
  }
  if (e.key === "c" && state.view === "inbox") {
    const current = state.items.find((x) => x.message_id === state.selected);
    if (current?.reply_text) copyText(current.reply_text, "Reply draft copied to clipboard");
  }
});

loadData();
