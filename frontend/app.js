/* Giao diện web cho Dietary Recommendation Agent (JavaScript thuần, không thư viện ngoài). */
"use strict";

const MEAL_LABEL = { breakfast: "Bữa sáng", lunch: "Bữa trưa", dinner: "Bữa tối", snack: "Bữa phụ" };
const MED_LABEL = {
  metformin: "Metformin", sulfonylurea: "Sulfonylurea", insulin: "Insulin", sglt2: "Ức chế SGLT2",
  dpp4: "Ức chế DPP-4", glp1: "Đồng vận GLP-1", other: "Khác",
};
const SAMPLE_FOODS = [
  "F_COM_TRANG", "F_COM_GAO_LUT", "F_BUN_TUOI", "F_BANH_PHO", "F_KHOAI_LANG", "F_BANH_MI_TRANG",
  "F_UC_GA_LUOC", "F_THIT_LON_NAC_LUOC", "F_CA_BASA_HAP", "F_DAU_PHU_SOT_CA", "F_TRUNG_LUOC",
  "F_RAU_MUONG_LUOC", "F_SUP_LO_XANH", "F_CANH_BI_XANH", "F_DUA_HAU", "F_OI",
];

const SIDE = {
  today: {
    title: "Hôm nay",
    desc: "Theo dõi năng lượng đã nạp và những bữa ăn đang chờ bạn nhập đường huyết sau ăn.",
    tip: "Nhập đường huyết sau ăn đều đặn giúp dự báo của trợ lý chính xác hơn mỗi ngày.",
  },
  chat: {
    title: "Trợ lý AI",
    desc: "Trao đổi về sức khỏe, dinh dưỡng và kiến trúc dự án trong một cuộc hội thoại.",
    tip: "Mở nguồn tham khảo dưới câu trả lời để đối chiếu. Vấn đề điều trị cá nhân cần trao đổi với bác sĩ.",
  },
  recommend: {
    title: "Gợi ý bữa ăn",
    desc: "Nhập đường huyết trước bữa ăn để nhận mâm cơm vừa ngon miệng vừa giữ đường huyết ổn định.",
    tip: "Bạn có thể hỏi tự nhiên, ví dụ: “Trưa nay muốn ăn bún thì ăn kèm gì cho đỡ tăng đường?”",
  },
  feedback: {
    title: "Phản hồi sau ăn",
    desc: "Cho trợ lý biết đường huyết sau ăn và cảm nhận của bạn để các gợi ý sau phù hợp hơn.",
    tip: "Đo đường huyết khoảng 2 giờ sau khi bắt đầu ăn để kết quả so sánh chính xác.",
  },
  history: {
    title: "Lịch sử",
    desc: "Xem lại các bữa đã ăn, so sánh đường huyết dự báo với chỉ số thực tế.",
    tip: "Khoảng cách giữa dự báo và thực tế sẽ thu hẹp dần khi trợ lý học thêm từ dữ liệu của bạn.",
  },
  profile: {
    title: "Hồ sơ cá nhân",
    desc: "Cung cấp thông tin của bạn để nhận gợi ý dinh dưỡng phù hợp, an toàn và hiệu quả hơn mỗi ngày.",
    tip: "Thông tin chính xác giúp AI đưa ra gợi ý bữa ăn phù hợp với tình trạng sức khỏe của bạn.",
  },
};
const ALLERGEN_EMOJI = { hai_san: "🦐", ca: "🐟", trung: "🥚", sua: "🥛", dau_nanh: "🫘", dau_phong: "🥜", hat: "🌰", gluten: "🌾" };
const COOKING_EMOJI = { luoc: "🍲", hap: "♨️", nau: "🥣", xao: "🍳", chien: "🍤", nuong: "🔥", kho: "🍯", ap_chao: "🥘", song: "🥗" };
const TAG_EMOJI = { truyen_thong: "🍚", nguyen_hat: "🌾", chay: "🥬", hien_dai: "🍽️" };
const NOTICE_ICON = { info: "info", warning: "info", danger: "shield" };

const state = { userId: null, meta: null, foods: [], foodById: {}, user: null, report: null, ratings: {}, chatHistory: [] };

// ------------------------------------------------------------------ tiện ích
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 0) => (n === null || n === undefined || Number.isNaN(n) ? "–" : Number(n).toFixed(d));

function store(key, value) {
  try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch (_) { return null; }
  return null;
}

function toast(msg, type = "info") {
  UI.toast(msg, type);
}

async function api(path, opts = {}) {
  const token = store("accessToken");
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    ...opts,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch (_) { /* không có body */ }
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`;
    if (data?.message) msg = data.message;
    else if (typeof data?.detail === "string") msg = data.detail;
    else if (Array.isArray(data?.detail)) msg = data.detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
    throw new Error(msg);
  }
  return data;
}

function formToObject(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name || el.disabled) continue;
    if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.type === "radio") { if (el.checked) out[el.name] = el.value; }
    else if (el.multiple) out[el.name] = Array.from(el.selectedOptions).map((o) => o.value);
    else out[el.name] = el.value;
  }
  return out;
}

// ------------------------------------------------------------------ tab
function showTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".panel").forEach((p) => { p.hidden = p.id !== `tab-${name}`; });
  const side = SIDE[name] || SIDE.today;
  $("#sideTitle").textContent = side.title;
  $("#sideDesc").textContent = side.desc;
  $("#sideTip").textContent = side.tip;
  store("tab", name);
  if (name === "today") renderToday();
  if (name === "feedback") renderPending();
  if (name === "history") renderHistory();
}

function savedAccounts() {
  try { return JSON.parse(store("accounts") || "[]"); } catch (_) { return []; }
}

function rememberAccount(user) {
  const accounts = savedAccounts().filter((account) => account.id !== user.id);
  accounts.push({ id: user.id, display_name: user.display_name, access_token: user.access_token });
  store("accounts", JSON.stringify(accounts));
  store("accessToken", user.access_token);
  store("userId", String(user.id));
}

// ------------------------------------------------------------------ Trợ lý AI
let chatRequest = null;
let chatGeneration = 0;
let chatSession = null;
let chatPlanVersion = null;

function chatInline(text, parent) {
  String(text).split(/(`[^`\n]+`)/g).forEach((part) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      const code = document.createElement("code");
      code.textContent = part.slice(1, -1);
      parent.append(code);
    } else {
      parent.append(document.createTextNode(part));
    }
  });
}

function chatBody(text, parent) {
  const parts = String(text).split(/```[^\n]*\n([\s\S]*?)```/g);
  parts.forEach((part, index) => {
    if (index % 2) {
      const pre = document.createElement("pre");
      pre.className = "chat-code";
      const code = document.createElement("code");
      code.textContent = part.trimEnd();
      pre.append(code);
      parent.append(pre);
    } else if (part) {
      const paragraph = document.createElement("p");
      chatInline(part, paragraph);
      parent.append(paragraph);
    }
  });
}

function appendChatMessage(role, answer, sources = [], references = []) {
  const area = $("#chatMessages");
  const item = document.createElement("div");
  item.className = `chat-message ${role}`;
  item.innerHTML = `<div class="chat-message-label"><span class="chat-avatar">${icon(role === "user" ? "user" : "message")}</span><b>${role === "user" ? "Bạn" : "Trợ lý AI"}</b></div>`;
  const body = document.createElement("div");
  body.className = "chat-body";
  // API kỹ thuật có mã riêng trong references; tránh hiển thị hai bản mã giống nhau.
  const messageText = references.length ? String(answer).split("\n", 1)[0] : answer;
  chatBody(messageText, body);
  item.append(body);
  if (references.length) {
    const list = document.createElement("div");
    list.className = "chat-references";
    references.forEach((ref) => {
      if (!ref || typeof ref.file !== "string") return;
      const block = document.createElement("div");
      block.className = "chat-reference";
      const path = document.createElement("code");
      path.className = "chat-file-path";
      path.textContent = `${ref.file}${Number.isInteger(ref.line) ? `:${ref.line}` : ""}`;
      block.append(path);
      if (typeof ref.code === "string" && ref.code) chatBody(`\`\`\`\n${ref.code}\n\`\`\``, block);
      list.append(block);
    });
    item.append(list);
  }
  const validSources = Array.isArray(sources) ? sources.filter((s) => {
    try { return s && ["http:", "https:"].includes(new URL(s.url).protocol); } catch (_) { return false; }
  }) : [];
  if (validSources.length) {
    const list = document.createElement("div");
    list.className = "chat-sources";
    const title = document.createElement("b");
    title.textContent = "Nguồn tham khảo";
    list.append(title);
    validSources.forEach((source) => {
      const link = document.createElement("a");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = [source.publisher, source.title].filter(Boolean).join(" · ") || source.url;
      list.append(link);
    });
    item.append(list);
  }
  area.append(item);
  $("#chatWelcome").hidden = true;
  area.scrollTop = area.scrollHeight;
  return item;
}

async function sendChat(message, retryItem = null, reportId = null) {
  if (chatRequest) return;
  const input = $("#chatInput");
  const history = state.chatHistory.slice(-8);
  if (retryItem) retryItem.remove();
  else appendChatMessage("user", message);
  const button = $('#chatForm button[type="submit"]');
  button.disabled = true;
  const loading = appendChatMessage("assistant", "Đang trả lời…");
  loading.querySelector(".chat-body").innerHTML = '<div class="chat-loading" aria-label="Đang trả lời"><span></span><span></span><span></span></div>';
  const controller = new AbortController();
  chatRequest = controller;
  const generation = chatGeneration;
  try {
    const body = { message, history };
    if (state.meta?.chatbot_offline) {
      const reading = $("#chatGlucose").value;
      Object.assign(body, {
        user_id: state.userId, conversation_id: chatSession, plan_version: chatPlanVersion,
        meal_type: $("#chatMealType").value, report_id: reportId,
      });
      if (reading !== "") body.g_pre = Number(reading);
    }
    const result = await api("/api/chat", { method: "POST", body, signal: controller.signal });
    if (generation !== chatGeneration) return;
    if (typeof result?.answer !== "string") throw new Error("Invalid chat response");
    loading.remove();
    appendChatMessage("assistant", result.answer, result.sources, result.references || []);
    if (body.g_pre != null && $("#chatGlucose").value === String(body.g_pre)) $("#chatGlucose").value = "";
    if (state.meta?.chatbot_offline) {
      chatSession = result.conversation_id || chatSession;
      chatPlanVersion = result.plan_version ?? chatPlanVersion;
      if (result.status === "conversation_unavailable") {
        chatSession = null;
        chatPlanVersion = null;
      }
    }
    state.chatHistory.push({ role: "user", content: message }, { role: "assistant", content: result.answer });
    state.chatHistory = state.chatHistory.slice(-8);
  } catch (err) {
    if (generation !== chatGeneration) return;
    loading.remove();
    const failed = appendChatMessage("assistant", "Chưa gửi được câu hỏi. Vui lòng thử lại.");
    failed.classList.add("error");
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "btn outline small-btn chat-retry";
    retry.textContent = "Gửi lại";
    retry.addEventListener("click", () => sendChat(message, failed, reportId));
    failed.append(retry);
  } finally {
    if (generation === chatGeneration) {
      chatRequest = null;
      button.disabled = false;
      input.focus();
    }
  }
}

function submitChat(e) {
  e.preventDefault();
  const input = $("#chatInput");
  const message = input.value.trim();
  if (message.length < 2 || chatRequest) return;
  input.value = "";
  sendChat(message);
}

function newChat(focus = true) {
  chatGeneration += 1;
  chatRequest?.abort();
  chatRequest = null;
  state.chatHistory = [];
  chatSession = null;
  chatPlanVersion = null;
  $("#chatGlucose").value = "";
  $("#chatMessages").replaceChildren();
  $("#chatWelcome").hidden = false;
  $("#chatInput").value = "";
  $('#chatForm button[type="submit"]').disabled = false;
  if (focus) $("#chatInput").focus();
}

// ------------------------------------------------------------------ người dùng
async function loadUsers(selectId) {
  let accounts = savedAccounts();
  if (!accounts.length && store("accessToken")) {
    const users = await api("/api/users");
    if (users.length) rememberAccount({ ...users[0], access_token: store("accessToken") });
    accounts = savedAccounts();
  }
  if (!accounts.length) {
    const u = await api("/api/users", { method: "POST", body: { display_name: "Người dùng 1" } });
    rememberAccount(u);
    accounts = savedAccounts();
  }
  const sel = $("#userSelect");
  sel.innerHTML = accounts.map((u) => `<option value="${u.id}">${esc(u.display_name)} (#${u.id})</option>`).join("");
  const wanted = selectId ?? Number(store("userId")) ?? accounts[0].id;
  state.userId = accounts.some((u) => u.id === wanted) ? wanted : accounts[0].id;
  store("accessToken", accounts.find((u) => u.id === state.userId).access_token);
  sel.value = String(state.userId);
  await loadUser();
}

async function loadUser() {
  newChat(false);
  state.report = null;
  $("#chatUseReport").disabled = true;
  store("userId", String(state.userId));
  state.user = await api(`/api/users/${state.userId}`);
  fillProfileForm();
  fillPrefForm();
  $("#reportArea").innerHTML = "";
  $("#fbResult").innerHTML = "";
  const tab = $(".tab.active")?.dataset.tab || "today";
  showTab(tab);
  if (!state.user.profile) toast("Hãy hoàn tất hồ sơ trước khi xin gợi ý.");
}

// ------------------------------------------------------------------ hồ sơ
function renderStaticChips() {
  const m = state.meta;
  const chip = (name, k, label, emoji, cls = "") =>
    `<label class="check-chip ${cls}"><input type="checkbox" name="${name}" value="${k}">${emoji ? `<span class="chip-emoji" aria-hidden="true">${emoji}</span>` : ""}${esc(label)}</label>`;
  $("#medChips").innerHTML = Object.entries(MED_LABEL).map(([k, v]) => chip("med", k, v, "")).join("");
  $("#allergenChips").innerHTML = Object.entries(m.allergens).map(([k, v]) => chip("allergen", k, v, ALLERGEN_EMOJI[k], "small")).join("");
  $("#cookingChips").innerHTML = Object.entries(m.cooking).map(([k, v]) => chip("cooking", k, v, COOKING_EMOJI[k], "small")).join("");
  $("#tagChips").innerHTML = Object.entries(m.tags).map(([k, v]) => chip("tag", k, v, TAG_EMOJI[k], "small")).join("");
  $("#excludedSelect").innerHTML = state.foods
    .map((f) => `<option value="${f.id}">${esc(f.name)}</option>`).join("");
  $("#disclaimerToday").textContent = m.data_quality || "";
  $("#chatMealContext").hidden = !m.chatbot_offline;
}

function fillProfileForm() {
  const f = $("#profileForm");
  const p = state.user.profile || { age: "", sex: "female", weight_kg: "", height_cm: "", diabetes_type: "type2",
    uses_insulin: false, medications: [], cmax_kcal: 1800, target_low: 80, target_high: 180 };
  for (const k of ["age", "sex", "weight_kg", "height_cm", "diabetes_type", "cmax_kcal", "target_low", "target_high"]) {
    f.elements[k].value = p[k] ?? "";
  }
  f.elements.uses_insulin.checked = !!p.uses_insulin;
  $$('input[name="med"]', f).forEach((c) => { c.checked = (p.medications || []).includes(c.value); });
  $("#bmiInfo").textContent = state.user.bmi ? `BMI: ${state.user.bmi} (${state.user.bmi_category})` : "";
  $("#insulinField").hidden = !(p.uses_insulin || p.diabetes_type === "type1");
}

function fillPrefForm() {
  const pr = state.user.preferences || { allergens: [], excluded_foods: [], liked_foods: [], preferred_cooking: [], cuisine_tags: [], ratings: {} };
  $$('input[name="allergen"]').forEach((c) => { c.checked = pr.allergens.includes(c.value); });
  $$('input[name="cooking"]').forEach((c) => { c.checked = pr.preferred_cooking.includes(c.value); });
  $$('input[name="tag"]').forEach((c) => { c.checked = pr.cuisine_tags.includes(c.value); });
  $$("#excludedSelect option").forEach((o) => { o.selected = pr.excluded_foods.includes(o.value); });
  state.ratings = { ...(pr.ratings || {}) };
  renderRateList();
  UI.refreshAll();
}

function renderRateList() {
  $("#rateList").innerHTML = SAMPLE_FOODS.filter((id) => state.foodById[id]).map((id) => {
    const r = state.ratings[id] ?? 0;
    return `<div class="rate-row" data-id="${id}"><span>${esc(state.foodById[id].name)}</span>
      <span class="btns">
        <button type="button" data-v="1" class="${r === 1 ? "sel" : ""}" title="Thích">👍</button>
        <button type="button" data-v="0" class="${r === 0 ? "sel" : ""}" title="Bình thường">😐</button>
        <button type="button" data-v="-1" class="${r === -1 ? "sel" : ""}" title="Không thích">👎</button>
      </span></div>`;
  }).join("");
}

async function saveProfile(ev) {
  ev.preventDefault();
  const f = ev.target;
  const o = formToObject(f);
  const body = {
    age: Number(o.age), sex: o.sex, weight_kg: Number(o.weight_kg), height_cm: Number(o.height_cm),
    diabetes_type: o.diabetes_type, uses_insulin: o.uses_insulin,
    medications: $$('input[name="med"]:checked', f).map((c) => c.value),
    cmax_kcal: Number(o.cmax_kcal), target_low: Number(o.target_low), target_high: Number(o.target_high),
  };
  try {
    const res = await api(`/api/users/${state.userId}/profile`, { method: "PUT", body });
    toast(`Đã lưu hồ sơ. BMI ${res.bmi} (${res.bmi_category}).`, "success");
    state.user = await api(`/api/users/${state.userId}`);
    fillProfileForm();
  } catch (e) { toast(e.message, "error"); }
}

async function savePrefs(ev) {
  ev.preventDefault();
  const body = {
    allergens: $$('input[name="allergen"]:checked').map((c) => c.value),
    preferred_cooking: $$('input[name="cooking"]:checked').map((c) => c.value),
    cuisine_tags: $$('input[name="tag"]:checked').map((c) => c.value),
    excluded_foods: Array.from($("#excludedSelect").selectedOptions).map((o) => o.value),
    liked_foods: Object.entries(state.ratings).filter(([, v]) => v > 0).map(([k]) => k),
    ratings: state.ratings,
  };
  try {
    await api(`/api/users/${state.userId}/preferences`, { method: "PUT", body });
    toast("Đã lưu khẩu vị.", "success");
    state.user = await api(`/api/users/${state.userId}`);
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ hôm nay
function calorieBar(consumed, thisMeal, cmax) {
  const used = Math.min(100, (consumed / cmax) * 100);
  const meal = Math.min(100 - used, (thisMeal / cmax) * 100);
  const remaining = cmax - consumed - thisMeal;
  return `<div class="cal-bar" role="img" aria-label="Đã nạp ${fmt(consumed)} trên ${cmax} kcal">
      <span class="used" style="width:${used}%"></span>
      <span class="meal" style="left:${used}%;width:${meal}%"></span>
    </div>
    <div class="cal-legend">
      <span>Đã nạp: <b>${fmt(consumed)}</b> kcal</span>
      ${thisMeal ? `<span>Mâm này: <b>${fmt(thisMeal)}</b> kcal</span>` : ""}
      <span>Còn lại: <b>${fmt(remaining)}</b> / ${cmax} kcal</span>
    </div>`;
}

async function renderToday() {
  if (!state.user?.profile) {
    $("#todayCalories").innerHTML = "Chưa có hồ sơ. Vào tab <b>Hồ sơ</b> để bắt đầu.";
    $("#todayPending").textContent = "–";
    return;
  }
  try {
    const led = await api(`/api/users/${state.userId}/calories/today`);
    $("#todayCalories").innerHTML = calorieBar(led.consumed, 0, led.cmax) +
      (led.meals.length ? `<p class="small muted">${led.meals.map((m) => `${MEAL_LABEL[m.meal_type]}: ${fmt(m.kcal)} kcal`).join(" · ")}</p>` : "");
    const pend = await api(`/api/users/${state.userId}/pending-feedback`);
    $("#todayPending").innerHTML = pend.length
      ? pend.map((p) => `<div class="pending-item"><span>${MEAL_LABEL[p.meal_type]} · ${esc(p.eaten_at.slice(11, 16))}<br><span class="small muted">${esc(p.items.map((i) => i.name).join(", "))}</span></span>
          <button class="btn small-btn" data-goto-fb="${p.meal_log_id}">Nhập</button></div>`).join("")
      : "Không có bữa nào đang chờ.";
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ gợi ý
async function submitRecommendation(ev, confirmUnusual = false) {
  ev?.preventDefault();
  const f = $("#recForm");
  const o = formToObject(f);
  const body = {
    meal_type: o.meal_type,
    g_pre: o.g_pre ? Number(o.g_pre) : null,
    g_pre_unit: o.g_pre_unit,
    use_cgm: o.use_cgm,
    question: o.question?.trim() || null,
    insulin_units: o.insulin_units ? Number(o.insulin_units) : null,
    confirm_unusual: confirmUnusual,
  };
  const btn = $('button[type="submit"]', f);
  const label = $(".btn-text", btn);
  btn.disabled = true;
  label.textContent = "Đang phân tích…";
  try {
    state.report = await api(`/api/users/${state.userId}/recommendations`, { method: "POST", body });
    renderReport(state.report);
    $("#reportArea").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) {
    toast(e.message, "error");
  } finally {
    btn.disabled = false;
    label.textContent = "Gợi ý cho tôi";
  }
}

function noticesHtml(list) {
  return (list || []).map((n) => `<div class="notice ${n.level}">${icon(NOTICE_ICON[n.level] || "info")}<div><b>${esc(n.title)}</b>${esc(n.message)}</div></div>`).join("");
}

function gaugeSvg(pred) {
  const W = 620, H = 74, lo = 40, hi = 320;
  const x = (v) => 20 + ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (W - 40);
  const [tl, th] = pred.target;
  const [il, ih] = pred.interval_80 || [null, null];
  const ticks = [70, 100, 140, 180, 250, 300];
  return `<svg class="gauge" viewBox="0 0 ${W} ${H}" role="img" aria-label="Dự báo ${fmt(pred.g_post_mean)} mg/dL${il === null ? '' : `, khoảng ${fmt(il)}–${fmt(ih)}`}">
    <rect x="20" y="26" width="${W - 40}" height="14" rx="7" fill="var(--surface-2)" stroke="var(--border)"/>
    <rect x="${x(tl)}" y="26" width="${x(th) - x(tl)}" height="14" fill="var(--band)"/>
    ${il === null ? '' : `<rect x="${x(il)}" y="29" width="${Math.max(2, x(ih) - x(il))}" height="8" rx="4" fill="var(--primary)" opacity=".35"/>`}
    <line x1="${x(pred.g_pre)}" x2="${x(pred.g_pre)}" y1="20" y2="46" stroke="var(--muted)" stroke-dasharray="3 2"/>
    <circle cx="${x(pred.g_post_mean)}" cy="33" r="6" fill="var(--primary)" stroke="var(--surface)" stroke-width="2"/>
    <text class="mean" x="${x(pred.g_post_mean)}" y="16" text-anchor="middle">${fmt(pred.g_post_mean)} mg/dL</text>
    <text x="${x(pred.g_pre)}" y="58" text-anchor="middle">trước ăn ${fmt(pred.g_pre)}</text>
    ${ticks.map((t) => `<text x="${x(t)}" y="70" text-anchor="middle">${t}</text>`).join("")}
  </svg>`;
}

const STATUS_VI = { IN_RANGE: "Trong ngưỡng", NEAR_LIMIT: "Sát ngưỡng", ABOVE_RANGE: "Có thể vượt ngưỡng", BELOW_RANGE: "Có thể thấp" };

const sectionTitle = (ic, text) => `<h3 class="section-title">${icon(ic)}${text}</h3>`;

function optionHtml(opt, idx) {
  const c = opt.candidate, p = opt.prediction, ex = opt.explanation || {};
  const rows = c.items.map((it) => `<tr><td>${esc(it.name)}</td><td class="num">${fmt(it.grams)} g</td><td class="num">${fmt(it.kcal)}</td><td class="num">${fmt(it.carb_g, 1)}</td></tr>`).join("");
  const paths = (ex.kg_paths || []).map((kp) => `<div class="kg-path ${kp.polarity}">${kp.nodes.map((n, i) =>
    `${i ? '<span class="kg-arrow">→</span>' : ""}<span class="kg-node ${i === 0 ? "first" : ""}">${esc(n)}</span>`).join("")}</div>`).join("");
  const evid = (ex.evidence || []).map((e) => `<div class="evidence"><div><b>${esc(e.title)}</b> · ${esc(e.section)}</div>
      <div>${esc(e.quote_short)}</div><div class="src">Nguồn: ${esc(e.source)} · [${esc(e.chunk_id)}] · tóm tắt diễn giải</div></div>`).join("")
    || '<p class="small muted">Chưa có trích dẫn phù hợp.</p>';
  const notes = (ex.notes || []).map((n) => `<p class="small">⚠️ ${esc(n)}</p>`).join("");
  return `<div class="option" data-idx="${idx}">
    <table class="meal-items"><thead><tr><th>Món</th><th class="num">Khối lượng</th><th class="num">kcal</th><th class="num">Carb (g)</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="totals"><span>Tổng <b>${fmt(c.totals.kcal)}</b> kcal</span><span>Carb khả dụng <b>${fmt(c.totals.avail_carb_g, 1)}</b> g</span>
      <span>Chất xơ <b>${fmt(c.totals.fiber_g, 1)}</b> g</span><span>Đạm <b>${fmt(c.totals.protein_g, 1)}</b> g</span><span>GL <b>${fmt(c.totals.gl, 1)}</b></span>
      <span>Hợp khẩu vị dự kiến <b>${fmt(opt.satisfaction_estimate * 100)}%</b></span></div>
    ${sectionTitle("activity", "Dự báo đường huyết 2 giờ sau ăn")}
    <p class="pred-head"><b>${fmt(p.g_post_mean)} mg/dL</b> ${p.interval_80 ? `(khoảng ${fmt(p.interval_80[0])}–${fmt(p.interval_80[1])})` : '(chưa có khoảng dự báo được hiệu chỉnh)'} · ${STATUS_VI[p.status]} · độ tin cậy ${esc(p.confidence)}</p>
    ${gaugeSvg(p)}
    <p class="small muted">Mô hình ${esc(p.model_version)} · đã học từ ${p.n_personal_obs} bữa có phản hồi.</p>
    ${sectionTitle("sparkle", "Vì sao chọn mâm này?")}${paths || '<p class="small muted">–</p>'}${notes}
    ${sectionTitle("bulb", "Bằng chứng")}${evid}
    <div class="actions" style="margin-top:18px">
      <button class="btn primary" data-eat="${idx}">${icon("check")}Tôi sẽ ăn mâm này${icon("arrowRight")}</button>
      <button class="btn outline" data-eat-other>${icon("utensils")}Tôi ăn món khác</button>
    </div>
  </div>`;
}

function reportHead(r) {
  const meal = MEAL_LABEL[r.meal_type] || "";
  return `<div class="card-head"><span class="icon-tile">${icon("sparkle")}</span>
    <div><h2>Gợi ý cho ${esc(meal.toLowerCase())}</h2><p>Mâm cơm, dự báo đường huyết và lý do lựa chọn.</p></div></div>`;
}

function renderReport(r) {
  $("#chatUseReport").disabled = !r.options?.length;
  const area = $("#reportArea");
  let html = `<div class="card">${reportHead(r)}${noticesHtml(r.safety_notices)}`;
  if (r.status === "NEED_CONFIRMATION") {
    html += `<div class="actions"><button class="btn primary" id="confirmUnusual">${icon("check")}Giá trị đúng, tiếp tục</button></div></div>`;
    area.innerHTML = html;
    $("#confirmUnusual").onclick = () => submitRecommendation(null, true);
    return;
  }
  html += `<div class="narrative">${esc(r.narrative)}</div>
    <p class="meta-line">Lời văn: ${r.narrative_source === "llm" ? "LLM viết lại (đã kiểm tra số liệu)" : "mẫu câu của hệ thống"}
    ${r.intent ? ` · Câu hỏi được hiểu bằng: ${r.intent.source === "llm" ? "LLM" : "luật"}` : ""}</p>`;
  if (r.notes?.length) html += r.notes.map((n) => `<p class="meta-line">ℹ️ ${esc(n)}</p>`).join("");
  if (r.options?.length) {
    html += `<div class="option-tabs">${r.options.map((o, i) => `<button data-opt="${i}" class="${i === 0 ? "active" : ""}">${esc(o.label)}</button>`).join("")}</div>
      <div id="optionDetail">${optionHtml(r.options[0], 0)}</div>`;
  }
  if (r.advice?.length) {
    html += `${sectionTitle("heart", "Lời khuyên")}<ul class="advice-list">${r.advice.map((a) => `<li>${icon("leaf")}<span>${esc(a.text)}${a.evidence_chunk_id ? ` <span class="small muted">[${esc(a.evidence_chunk_id)}]</span>` : ""}</span></li>`).join("")}</ul>`;
  }
  if (r.calories) html += `${sectionTitle("flame", "Năng lượng trong ngày")}${calorieBar(r.calories.consumed_today, r.calories.this_meal, r.calories.cmax)}`;
  html += `<p class="small muted" style="margin-top:16px">${esc(r.disclaimer)}</p></div>`;
  area.innerHTML = html;
  $$("[data-opt]", area).forEach((b) => b.addEventListener("click", () => {
    $$("[data-opt]", area).forEach((x) => x.classList.toggle("active", x === b));
    $("#optionDetail").innerHTML = optionHtml(r.options[Number(b.dataset.opt)], Number(b.dataset.opt));
  }));
}

async function eatOption(idx) {
  try {
    const body = { adherence: idx === 0 ? "FOLLOWED" : "ALTERNATIVE", option_index: idx };
    const res = await api(`/api/recommendations/${state.report.report_id}/meal-log`, { method: "POST", body });
    const opt = state.report.options[idx];
    const dishes = opt.candidate.items.map((i) => `<li>${esc(i.name)}<span class="muted">${fmt(i.grams)} g</span></li>`).join("");
    const r = await UI.modal({
      tone: "success",
      title: "Đã ghi nhận bữa ăn",
      message: `Chúc bạn ngon miệng! Mâm này khoảng ${fmt(res.kcal)} kcal, hôm nay bạn còn ${fmt(res.ledger.remaining)} kcal.`,
      html: `<ul class="modal-list">${dishes}</ul><p class="modal-note">${icon("clock")}<span>Khoảng 2 giờ sau khi bắt đầu ăn, hãy đo đường huyết và nhập vào tab <b>Phản hồi sau ăn</b>.</span></p>`,
      confirmText: "Xem bữa chờ phản hồi",
      cancelText: "Đóng",
    });
    if (r.ok) showTab("feedback");
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ món khác
function addOtherRow() {
  const row = document.createElement("div");
  row.className = "other-row";
  row.innerHTML = `<select>${state.foods.map((f) => `<option value="${f.id}">${esc(f.name)}</option>`).join("")}</select>
    <input type="number" min="1" step="1" value="150" aria-label="gram"><button type="button" class="btn outline small-btn" aria-label="Xoá">✕</button>`;
  $("button", row).onclick = () => row.remove();
  $("#otherRows").appendChild(row);
  UI.enhanceAll(row);
}

function openOtherDialog() {
  $("#otherRows").innerHTML = "";
  addOtherRow();
  UI.openDialog($("#otherMealDialog"));
}

async function submitOther(ev) {
  if (ev.submitter?.value !== "ok") return;
  ev.preventDefault();
  const items = $$("#otherRows .other-row").map((r) => ({ food_id: $("select", r).value, grams: Number($("input", r).value) }));
  try {
    const res = await api(`/api/recommendations/${state.report.report_id}/meal-log`, { method: "POST", body: { adherence: "OTHER", items } });
    $("#otherMealDialog").close();
    toast(`Đã ghi nhận món bạn ăn (${fmt(res.kcal)} kcal).`, "success");
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ phản hồi
async function renderPending(selectId) {
  if (!state.userId) return;
  try {
    const pend = await api(`/api/users/${state.userId}/pending-feedback`);
    $("#pendingList").innerHTML = pend.length
      ? pend.map((p) => `<div class="pending-item"><span>${MEAL_LABEL[p.meal_type]} · ${esc(p.eaten_at.replace("T", " ").slice(0, 16))}<br>
          <span class="small muted">${esc(p.items.map((i) => `${i.name} ${fmt(i.grams)} g`).join(", "))}</span></span>
          <button class="btn small-btn" data-fb="${p.meal_log_id}" data-label="${esc(MEAL_LABEL[p.meal_type])}">Chọn</button></div>`).join("")
      : "Không có bữa nào đang chờ.";
    $("#fbForm").hidden = true;
    if (selectId) selectFeedback(selectId, "");
  } catch (e) { toast(e.message, "error"); }
}

function selectFeedback(id, label) {
  const f = $("#fbForm");
  f.hidden = false;
  f.reset();
  f.elements.meal_log_id.value = id;
  $("#fbMealLabel").textContent = label ? `· ${label}` : "";
  f.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function submitFeedback(ev) {
  ev.preventDefault();
  const o = formToObject(ev.target);
  const body = { g_post: Number(o.g_post), g_post_unit: o.g_post_unit, rating_type: o.rating_type, stars: o.rating_type === "stars" ? Number(o.stars) : null };
  try {
    const res = await api(`/api/meal-logs/${o.meal_log_id}/feedback`, { method: "POST", body });
    const err = res.prediction_error;
    $("#fbResult").innerHTML = `<div class="card">
      <div class="card-head"><span class="icon-tile">${icon("check")}</span><div><h2>Cảm ơn bạn!</h2><p>Phản hồi đã được ghi nhận.</p></div></div>
      ${noticesHtml(res.notices)}
      <p>Đường huyết sau ăn: <b>${fmt(res.g_post)} mg/dL</b>${res.predicted_mean != null ? ` · dự báo trước đó ${fmt(res.predicted_mean)} mg/dL (chênh ${err > 0 ? "+" : ""}${fmt(err)})` : ""}.</p>
      <p class="small muted">${res.predictor_update ? `Mô hình dự báo đã cập nhật (đã học ${res.predictor_update.n_obs} bữa).` : "Bữa này không dùng để cập nhật mô hình dự báo."}
      ${res.bandit_update ? ` Mô hình khẩu vị đã cập nhật.` : ""}${res.reward != null ? ` Điểm phần thưởng: ${fmt(res.reward, 2)}.` : ""}</p></div>`;
    renderPending();
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ lịch sử
async function renderHistory() {
  if (!state.userId) return;
  try {
    const rows = await api(`/api/users/${state.userId}/history`);
    const p = state.user?.profile || { target_low: 80, target_high: 180 };
    $("#historyTable").innerHTML = rows.length ? `<table class="history"><thead><tr><th>Thời gian</th><th>Bữa</th><th>Món</th><th>kcal</th><th>Trước ăn</th><th>Dự báo</th><th>Thực tế</th><th>Đánh giá</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td>${esc(r.eaten_at.replace("T", " ").slice(0, 16))}</td><td>${MEAL_LABEL[r.meal_type]}</td>
        <td>${esc(r.items.map((i) => i.name).join(", "))}</td><td>${fmt(r.totals.kcal)}</td><td>${fmt(r.g_pre)}</td>
        <td>${fmt(r.predicted_mean)}</td><td>${fmt(r.g_post)}</td>
        <td>${r.rating_type === "stars" ? "⭐".repeat(r.stars) : ({ heart: "❤️", abandoned: "Bỏ dở", nausea: "🤢" }[r.rating_type] || "–")}</td></tr>`).join("")}
      </tbody></table>` : '<p class="muted">Chưa có bữa ăn nào.</p>';
    const pts = rows.filter((r) => r.g_post != null || r.predicted_mean != null).reverse();
    if (!pts.length) { $("#historyChart").innerHTML = '<p class="muted">Chưa đủ dữ liệu để vẽ biểu đồ.</p>'; return; }
    const W = 640, H = 220, pad = 34, lo = 60, hi = 280;
    const x = (i) => pad + (pts.length === 1 ? (W - 2 * pad) / 2 : (i / (pts.length - 1)) * (W - 2 * pad));
    const y = (v) => H - pad - ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (H - 2 * pad);
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Biểu đồ đường huyết dự báo và thực tế">
      <rect x="${pad}" y="${y(p.target_high)}" width="${W - 2 * pad}" height="${y(p.target_low) - y(p.target_high)}" fill="var(--band)"/>`;
    for (const t of [80, 140, 180, 250]) svg += `<line x1="${pad}" x2="${W - pad}" y1="${y(t)}" y2="${y(t)}" stroke="var(--border)"/><text x="4" y="${y(t) + 4}">${t}</text>`;
    pts.forEach((r, i) => {
      if (r.predicted_mean != null) svg += `<circle cx="${x(i)}" cy="${y(r.predicted_mean)}" r="5" fill="none" stroke="var(--primary)" stroke-width="2"><title>Dự báo ${fmt(r.predicted_mean)}</title></circle>`;
      if (r.g_post != null) svg += `<circle cx="${x(i)}" cy="${y(r.g_post)}" r="4" fill="var(--text)"><title>Thực tế ${fmt(r.g_post)}</title></circle>`;
      if (r.predicted_mean != null && r.g_post != null) svg += `<line x1="${x(i)}" x2="${x(i)}" y1="${y(r.predicted_mean)}" y2="${y(r.g_post)}" stroke="var(--muted)" stroke-dasharray="2 2"/>`;
    });
    $("#historyChart").innerHTML = svg + "</svg>";
  } catch (e) { toast(e.message, "error"); }
}

async function createUserFlow() {
  const r = await UI.modal({
    tone: "primary",
    iconName: "user",
    title: "Thêm người dùng mới",
    message: "Mỗi người dùng có hồ sơ, khẩu vị và mô hình học riêng.",
    input: { label: "Tên hiển thị", placeholder: "Ví dụ: Bà Lan", maxlength: 60, required: true, requiredMessage: "Vui lòng nhập tên hiển thị." },
    confirmText: "Tạo người dùng",
  });
  if (!r.ok) return;
  try {
    const u = await api("/api/users", { method: "POST", body: { display_name: r.value } });
    rememberAccount(u);
    await loadUsers(u.id);
    showTab("profile");
    toast(`Đã tạo người dùng “${u.display_name}”. Hãy hoàn tất hồ sơ.`, "success");
  } catch (e) { toast(e.message, "error"); }
}

async function deleteUserFlow() {
  const name = state.user?.display_name || "người dùng này";
  const r = await UI.modal({
    tone: "danger",
    title: "Xoá người dùng?",
    message: `Toàn bộ hồ sơ, lịch sử bữa ăn và mô hình học của “${name}” sẽ bị xoá vĩnh viễn. Không thể hoàn tác.`,
    confirmText: "Xoá vĩnh viễn",
    cancelText: "Giữ lại",
  });
  if (!r.ok) return;
  try {
    await api(`/api/users/${state.userId}`, { method: "DELETE" });
    store("accounts", JSON.stringify(savedAccounts().filter((u) => u.id !== state.userId)));
    store("accessToken", "");
    store("userId", "");
    await loadUsers();
    toast("Đã xoá người dùng.", "success");
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ khởi động
async function init() {
  hydrateIcons();
  $$(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
  $("#chatForm").addEventListener("submit", submitChat);
  $("#newChatBtn").addEventListener("click", () => newChat());
  $("#chatUseReport").addEventListener("click", () => {
    if (state.report?.options?.length) sendChat("Mở mâm từ báo cáo", null, state.report.report_id);
  });
  $("#chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      $("#chatForm").requestSubmit();
    }
  });
  $$("[data-chat-question]").forEach((button) => button.addEventListener("click", () => {
    $("#chatInput").value = button.dataset.chatQuestion;
    $("#chatForm").requestSubmit();
  }));
  $("#userSelect").addEventListener("change", (e) => {
    state.userId = Number(e.target.value);
    store("accessToken", savedAccounts().find((u) => u.id === state.userId)?.access_token || "");
    loadUser().catch((x) => toast(x.message, "error"));
  });
  $("#newUserBtn").addEventListener("click", createUserFlow);
  $("#userSelect").addEventListener("dd-action", createUserFlow);
  $("[data-close-dialog]").addEventListener("click", () => $("#otherMealDialog").close());
  $("#profileForm").addEventListener("submit", saveProfile);
  $("#prefForm").addEventListener("submit", savePrefs);
  $("#rateList").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-v]");
    if (!b) return;
    state.ratings[b.closest(".rate-row").dataset.id] = Number(b.dataset.v);
    renderRateList();
  });
  $("#recForm").addEventListener("submit", submitRecommendation);
  $("#reportArea").addEventListener("click", (e) => {
    const eat = e.target.closest("[data-eat]");
    if (eat) eatOption(Number(eat.dataset.eat));
    if (e.target.closest("[data-eat-other]")) openOtherDialog();
  });
  $("#addRowBtn").addEventListener("click", addOtherRow);
  $("#otherMealForm").addEventListener("submit", submitOther);
  $("#pendingList").addEventListener("click", (e) => { const b = e.target.closest("[data-fb]"); if (b) selectFeedback(b.dataset.fb, b.dataset.label); });
  $("#todayPending").addEventListener("click", (e) => { const b = e.target.closest("[data-goto-fb]"); if (b) { showTab("feedback"); renderPending(b.dataset.gotoFb); } });
  $("#fbForm").addEventListener("submit", submitFeedback);
  $("#exportBtn").addEventListener("click", async () => {
    try {
      const data = await api(`/api/users/${state.userId}/export`);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `du-lieu-nguoi-dung-${state.userId}.json` });
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) { toast(e.message, "error"); }
  });
  $("#deleteBtn").addEventListener("click", deleteUserFlow);
  $('select[name="stars"]').addEventListener("change", () => { $('input[name="rating_type"][value="stars"]').checked = true; });

  try {
    const [health, meta, foods] = await Promise.all([api("/api/health"), api("/api/meta"), api("/api/foods")]);
    const badge = $("#llmBadge");
    badge.textContent = health.llm.available ? `LLM: ${health.llm.provider}` : "LLM: tắt (dùng luật)";
    badge.classList.toggle("on", !!health.llm.available);
    badge.title = health.llm.reason || health.llm.model || "";
    state.meta = meta;
    state.foods = foods;
    state.foodById = Object.fromEntries(foods.map((f) => [f.id, f]));
    renderStaticChips();
    UI.enhanceAll();
    $("#footerDisclaimer").textContent = "Thông tin hỗ trợ giáo dục sức khỏe và dinh dưỡng, không thay thế chẩn đoán hay chỉ định của bác sĩ.";
    const savedTab = store("tab");
    if (savedTab) showTab(savedTab);
    await loadUsers();
  } catch (e) {
    toast(`Không kết nối được máy chủ: ${e.message}`, "error");
  }
}

document.addEventListener("DOMContentLoaded", init);
