const state = { items: [], filter: "all", query: "", selected: "" };
const routeLabels = { auto_reply: "Reply ready", review: "Agent review", hand_off: "Hand-off" };
const routeClass = { auto_reply: "auto", review: "review", hand_off: "hand" };
const $ = (selector) => document.querySelector(selector);
const formatStamp = (value) => {
  if (!value) return "Not available";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(date) + " IST";
};
const pill = (route) => {
  const el = document.createElement("span");
  el.className = `decision-pill ${routeClass[route] || "hand"}`;
  el.textContent = routeLabels[route] || route.replaceAll("_", " ");
  return el;
};
function filteredItems() {
  return state.items.filter((item) => {
    if (state.filter !== "all" && item.route !== state.filter) return false;
    const haystack = [item.message_id, item.intent, item.ticket_reference, item.reason, item.reply_text].join(" ").toLowerCase();
    return haystack.includes(state.query.toLowerCase());
  });
}
function renderList() {
  const list = $("#message-list");
  list.replaceChildren();
  const items = filteredItems();
  $("#visible-count").textContent = `${items.length} of ${state.items.length} messages`;
  if (!items.length) {
    const empty = document.createElement("div"); empty.className = "no-results"; empty.textContent = "No messages match this view."; list.append(empty); return;
  }
  for (const item of items) {
    const row = document.createElement("button");
    row.className = `message-row${item.message_id === state.selected ? " selected" : ""}`;
    row.type = "button"; row.setAttribute("aria-pressed", String(item.message_id === state.selected));
    const id = document.createElement("span"); id.className = "message-id"; id.textContent = item.message_id;
    const copy = document.createElement("span"); copy.className = "message-copy";
    const title = document.createElement("span"); title.className = "message-title"; title.textContent = item.reason;
    const sub = document.createElement("span"); sub.className = "message-sub";
    const intent = document.createElement("span"); intent.className = "intent"; intent.textContent = item.intent.replaceAll("_", " ");
    const ticket = document.createElement("span"); ticket.textContent = item.ticket_reference || "No ticket reference";
    sub.append(intent, ticket); copy.append(title, sub);
    row.append(id, copy, pill(item.route));
    row.addEventListener("click", () => { state.selected = item.message_id; renderList(); renderDetail(); });
    list.append(row);
  }
}
function addDetailSection(parent, label, content, className = "") {
  const section = document.createElement("section"); section.className = `detail-section ${className}`;
  const heading = document.createElement("div"); heading.className = "section-label"; heading.textContent = label;
  section.append(heading, content); parent.append(section); return section;
}
function renderDetail() {
  const panel = $("#detail-panel"); panel.replaceChildren();
  const item = state.items.find((entry) => entry.message_id === state.selected);
  if (!item) { const empty = document.createElement("div"); empty.className = "empty-state"; empty.textContent = "Choose a message to inspect its decision."; panel.append(empty); return; }
  const top = document.createElement("div"); top.className = "detail-top";
  const titleBlock = document.createElement("div");
  const title = document.createElement("h2"); title.className = "detail-title"; title.textContent = item.message_id;
  const ref = document.createElement("div"); ref.className = "detail-ref"; ref.textContent = item.ticket_reference ? `SERVICE REQUEST  ${item.ticket_reference}` : "NO SERVICE REQUEST REFERENCE";
  titleBlock.append(title, ref); top.append(titleBlock, pill(item.route)); panel.append(top);
  const meta = document.createElement("div"); meta.className = "detail-meta";
  const chips = [
    ["Intent", item.intent.replaceAll("_", " ")],
    ["Risk", item.risk],
    ["Lookup", item.ticket_lookup],
    ["Language", item.language || "—"],
    ["Validation", item.validation || "—"],
    ["Received", formatStamp(item.received)],
  ];
  if (item.order_references?.length) chips.push(["Orders", item.order_references.join(", ")]);
  if (item.products?.length) chips.push(["Product", item.products.join(", ")]);
  if (item.personal_data_flags?.length) chips.push(["Redacted", item.personal_data_flags.join(", ")]);
  for (const [label, value] of chips) {
    const chip = document.createElement("span"); chip.className = "meta-chip";
    const b = document.createElement("b"); b.textContent = `${label}: `; chip.append(b, document.createTextNode(value || "—")); meta.append(chip);
  }
  panel.append(meta);
  const reason = document.createElement("p"); reason.className = "reason"; reason.textContent = item.reason;
  addDetailSection(panel, "Why this decision", reason);
  if (item.source_ticket) {
    const record = document.createElement("div"); record.className = "record-box";
    const cells = [["Matched record", item.source_ticket], ["Ticket export", formatStamp(item.ticket_export_time)]];
    for (const [label, value] of cells) { const cell = document.createElement("div"); const small = document.createElement("span"); small.textContent = label; const strong = document.createElement("strong"); strong.textContent = value; cell.append(small, strong); record.append(cell); }
    addDetailSection(panel, "Source record", record);
  } else if (item.ticket_candidates?.length) {
    const candidates = document.createElement("p"); candidates.className = "reason"; candidates.textContent = `Possible records: ${item.ticket_candidates.join(", ")}.`;
    addDetailSection(panel, "Lookup candidates", candidates);
  }
  if (item.reply_text) {
    const wrapper = document.createElement("div");
    const head = document.createElement("div"); head.className = "reply-head";
    const label = document.createElement("span"); label.className = "section-label"; label.textContent = item.route === "review" ? "Draft for agent review" : "Reply draft";
    const copy = document.createElement("button"); copy.className = "copy-btn"; copy.type = "button"; copy.textContent = "Copy draft";
    copy.addEventListener("click", async () => { try { await navigator.clipboard.writeText(item.reply_text); copy.textContent = "Copied"; setTimeout(() => copy.textContent = "Copy draft", 1400); } catch { copy.textContent = "Clipboard unavailable"; } });
    head.append(label, copy); const box = document.createElement("div"); box.className = "reply-box"; box.textContent = item.reply_text; wrapper.append(head, box); addDetailSection(panel, "", wrapper);
  }
  const action = document.createElement("div"); action.className = "meta-chip";
  action.textContent = item.send_action === "suppress_duplicate" ? "Duplicate send suppressed · grouped with the earlier ticket reply" : item.send_action === "send_once" ? "One reply for this ticket thread" : "No automatic send";
  addDetailSection(panel, "Delivery action", action);
}
function setCounts() {
  const counts = { auto_reply: 0, review: 0, hand_off: 0 };
  for (const item of state.items) counts[item.route] = (counts[item.route] || 0) + 1;
  $("#metric-total").textContent = String(state.items.length).padStart(2, "0");
  $("#metric-auto").textContent = String(counts.auto_reply || 0).padStart(2, "0");
  $("#metric-review").textContent = String(counts.review || 0).padStart(2, "0");
  $("#metric-handoff").textContent = String(counts.hand_off || 0).padStart(2, "0");
  $("#nav-total").textContent = String(state.items.length);
  $("#count-all").textContent = String(state.items.length);
  $("#count-auto").textContent = String(counts.auto_reply || 0);
  $("#count-review").textContent = String(counts.review || 0);
  $("#count-handoff").textContent = String(counts.hand_off || 0);
}
async function start() {
  try {
    const response = await fetch(new URL("output/decisions.json", document.baseURI));
    if (!response.ok) throw new Error(`Decision file returned ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data.messages) || !data.messages.length) throw new Error("No decision rows were found.");
    state.items = data.messages; state.selected = state.items[0].message_id;
    $("#snapshot-time").textContent = formatStamp(state.items.find((x) => x.ticket_export_time)?.ticket_export_time);
    setCounts(); renderList(); renderDetail();
  } catch (error) {
    const message = document.createElement("div"); message.className = "error"; message.textContent = `The decision file could not be loaded. ${error.message}`; $("#message-list").replaceChildren(message);
  }
}
document.querySelectorAll(".filter").forEach((button) => button.addEventListener("click", () => {
  document.querySelectorAll(".filter").forEach((item) => item.classList.toggle("active", item === button));
  state.filter = button.dataset.filter; renderList();
}));
$("#search").addEventListener("input", (event) => { state.query = event.target.value.trim(); renderList(); });
start();
