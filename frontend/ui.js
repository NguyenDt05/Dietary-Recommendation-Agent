/* Thành phần giao diện dùng chung: danh sách xổ xuống tuỳ biến, chọn nhiều, hộp thoại (popup), thông báo nổi.
 *
 * Ô <select> gốc vẫn nằm trong form (bị ẩn) và luôn đồng bộ giá trị, nên logic form không cần đổi:
 * - người dùng chọn trên giao diện mới → cập nhật <select> gốc và phát sự kiện "change";
 * - code gán select.value = ... → giao diện mới tự cập nhật.
 */
"use strict";

const UI = (() => {
  const VALUE = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  const INDEX = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "selectedIndex");
  const CHEVRON = '<svg class="dd-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
  const CHECK = '<svg class="dd-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
  const SEARCH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>';
  const escH = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plain = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
  const instances = new Set();
  let current = null; // danh sách đang mở

  // ------------------------------------------------------------ đóng / định vị khi tương tác ngoài
  document.addEventListener("pointerdown", (e) => {
    if (current && !current.wrap.contains(e.target) && !current.panel.contains(e.target)) current.close(false);
  }, true);
  window.addEventListener("resize", () => current?.close(false));
  window.addEventListener("scroll", (e) => {
    if (current && !current.panel.contains(e.target)) current.position();
  }, true);

  function userParts(text) {
    const m = String(text).match(/^(.*)\s\(#(\d+)\)$/);
    const name = m ? m[1] : String(text);
    return { name, id: m ? m[2] : "", initial: (name.trim()[0] || "?").toUpperCase() };
  }

  // ------------------------------------------------------------ danh sách xổ xuống (chọn một)
  function enhanceSelect(sel) {
    if (sel._ui) return sel._ui;
    const multi = sel.multiple;
    const variant = sel.dataset.variant || (multi ? "multi" : "");
    const wrap = document.createElement("span");
    wrap.className = `dd ${variant ? `dd-${variant}` : ""} ${sel.className || ""}`.trim();
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "dd-trigger";
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");
    const label = sel.getAttribute("aria-label") || sel.closest("label")?.querySelector(".field-label, span")?.textContent?.trim();
    if (label) trigger.setAttribute("aria-label", label);
    sel.parentNode.insertBefore(wrap, sel);
    wrap.append(trigger, sel); // nút đứng trước để bấm vào nhãn sẽ mở danh sách
    sel.classList.add("native-hidden");
    sel.tabIndex = -1;
    sel.setAttribute("aria-hidden", "true");

    const panel = document.createElement("div");
    panel.className = `dd-panel ${variant ? `dd-panel-${variant}` : ""}`;
    panel.setAttribute("role", "listbox");
    if (multi) panel.setAttribute("aria-multiselectable", "true");
    panel.tabIndex = -1;

    const inst = { sel, wrap, trigger, panel, active: -1, query: "" };
    const searchable = () => multi || sel.options.length > 10;

    function optionList() {
      return Array.from(sel.options).map((o, i) => ({ o, i })).filter(({ o }) => !o.hidden);
    }

    function renderTrigger() {
      trigger.disabled = sel.disabled;
      if (multi) {
        const chosen = Array.from(sel.selectedOptions);
        trigger.innerHTML = (chosen.length
          ? `<span class="dd-tags">${chosen.slice(0, 3).map((o) => `<span class="dd-tag">${escH(o.text)}</span>`).join("")}${chosen.length > 3 ? `<span class="dd-tag more">+${chosen.length - 3}</span>` : ""}</span>`
          : `<span class="dd-placeholder">${escH(sel.dataset.placeholder || "Chưa chọn")}</span>`) + CHEVRON;
        return;
      }
      const o = sel.options[INDEX.get.call(sel)];
      if (variant === "user" && o) {
        trigger.innerHTML = `<span class="dd-value">${escH(o.text)}</span>${CHEVRON}`;
      } else {
        trigger.innerHTML = `<span class="dd-value${o ? "" : " dd-placeholder"}">${escH(o ? o.text : sel.dataset.placeholder || "Chọn…")}</span>${CHEVRON}`;
      }
    }

    function optionHtml({ o, i }) {
      const selected = o.selected;
      let body = `<span class="dd-text">${escH(o.text)}</span>`;
      if (variant === "user") {
        const p = userParts(o.text);
        body = `<span class="dd-avatar">${escH(p.initial)}</span><span class="dd-text"><b>${escH(p.name)}</b>${p.id ? `<small>Mã #${escH(p.id)}</small>` : ""}</span>`;
      }
      const box = multi ? `<span class="dd-box">${CHECK}</span>` : "";
      return `<div class="dd-option${selected ? " selected" : ""}" role="option" id="${sel.id || "dd"}-opt-${i}" data-index="${i}" aria-selected="${selected}">${box}${body}${multi ? "" : CHECK}</div>`;
    }

    function renderPanel() {
      const q = plain(inst.query.trim());
      const items = optionList().filter(({ o }) => !q || plain(o.text).includes(q));
      const head = searchable()
        ? `<div class="dd-search">${SEARCH}<input type="text" placeholder="Tìm kiếm…" value="${escH(inst.query)}" aria-label="Tìm trong danh sách"></div>` : "";
      const list = items.length ? items.map(optionHtml).join("") : '<div class="dd-empty">Không tìm thấy kết quả</div>';
      let foot = "";
      if (variant === "user") foot = '<button type="button" class="dd-action" data-action="new"><span class="dd-avatar add">+</span>Thêm người dùng mới</button>';
      if (multi) {
        foot = `<div class="dd-foot"><span>${sel.selectedOptions.length} đã chọn</span><span class="dd-foot-btns">
          <button type="button" class="dd-link" data-action="clear">Bỏ chọn</button>
          <button type="button" class="dd-done" data-action="done">Xong</button></span></div>`;
      }
      panel.innerHTML = `${head}<div class="dd-list">${list}</div>${foot}`;
      const input = panel.querySelector(".dd-search input");
      if (input) {
        input.addEventListener("input", () => { inst.query = input.value; inst.active = -1; renderPanel(); const i2 = panel.querySelector(".dd-search input"); i2.focus(); i2.setSelectionRange(i2.value.length, i2.value.length); });
        input.addEventListener("keydown", onPanelKey);
      }
      highlight(false);
    }

    function visibleOptions() { return Array.from(panel.querySelectorAll(".dd-option")); }

    function highlight(scroll = true) {
      const opts = visibleOptions();
      opts.forEach((el, k) => el.classList.toggle("active", k === inst.active));
      const el = opts[inst.active];
      if (el) {
        panel.setAttribute("aria-activedescendant", el.id);
        if (scroll) el.scrollIntoView({ block: "nearest" });
      }
    }

    inst.position = function position() {
      const r = trigger.getBoundingClientRect();
      const vw = window.innerWidth, vh = window.innerHeight;
      const width = Math.max(r.width, variant === "user" ? 260 : multi ? 320 : 180);
      panel.style.minWidth = `${width}px`;
      panel.style.maxWidth = `${Math.min(vw - 16, Math.max(width, 420))}px`;
      const ph = Math.min(panel.scrollHeight, 380);
      const below = vh - r.bottom - 12, above = r.top - 12;
      const up = ph > below && above > below;
      panel.classList.toggle("up", up);
      panel.style.top = `${up ? Math.max(8, r.top - ph - 6) : r.bottom + 6}px`;
      const pw = panel.offsetWidth || width; // bề rộng thật sau khi nội dung đã dựng
      panel.style.left = `${Math.min(Math.max(8, r.left), vw - pw - 8)}px`;
      panel.style.maxHeight = `${Math.max(160, Math.min(380, up ? above : below))}px`;
    };

    inst.open = function open() {
      if (sel.disabled) return;
      if (current && current !== inst) current.close(false);
      current = inst;
      inst.query = "";
      renderPanel();
      // Trong hộp thoại (top layer) phải gắn danh sách vào chính hộp thoại để không bị lớp nền che
      (trigger.closest("dialog[open]") || document.body).appendChild(panel);
      const opts = visibleOptions();
      inst.active = Math.max(0, opts.findIndex((el) => el.classList.contains("selected")));
      highlight();
      inst.position();
      requestAnimationFrame(() => panel.classList.add("show"));
      trigger.setAttribute("aria-expanded", "true");
      wrap.classList.add("open");
      (panel.querySelector(".dd-search input") || panel).focus({ preventScroll: true });
    };

    inst.close = function close(focusTrigger = true) {
      if (current !== inst) return;
      current = null;
      panel.classList.remove("show");
      panel.remove();
      trigger.setAttribute("aria-expanded", "false");
      wrap.classList.remove("open");
      if (focusTrigger) trigger.focus({ preventScroll: true });
    };

    function choose(index) {
      const o = sel.options[index];
      if (!o) return;
      if (multi) {
        o.selected = !o.selected;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        const keepActive = inst.active;
        renderPanel();
        inst.active = keepActive;
        highlight(false);
        renderTrigger();
        inst.position();
        return;
      }
      const changed = INDEX.get.call(sel) !== index;
      INDEX.set.call(sel, index);
      renderTrigger();
      inst.close();
      if (changed) {
        sel.dispatchEvent(new Event("input", { bubbles: true }));
        sel.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }

    function onPanelKey(e) {
      const opts = visibleOptions();
      if (e.key === "ArrowDown") { e.preventDefault(); inst.active = Math.min(opts.length - 1, inst.active + 1); highlight(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); inst.active = Math.max(0, inst.active - 1); highlight(); }
      else if (e.key === "Home") { e.preventDefault(); inst.active = 0; highlight(); }
      else if (e.key === "End") { e.preventDefault(); inst.active = opts.length - 1; highlight(); }
      else if (e.key === "Enter" || (e.key === " " && e.target === panel)) {
        e.preventDefault();
        const el = opts[inst.active];
        if (el) choose(Number(el.dataset.index));
      } else if (e.key === "Escape") { e.preventDefault(); inst.close(); }
      else if (e.key === "Tab") { inst.close(false); }
      else if (e.target === panel && e.key.length === 1 && /\S/.test(e.key)) {
        const k = plain(e.key);
        const start = inst.active + 1;
        const order = opts.slice(start).concat(opts.slice(0, start));
        const hit = order.find((el) => plain(el.textContent.trim()).startsWith(k));
        if (hit) { inst.active = opts.indexOf(hit); highlight(); }
      }
    }

    trigger.addEventListener("click", () => (current === inst ? inst.close() : inst.open()));
    trigger.addEventListener("keydown", (e) => {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); inst.open(); }
    });
    panel.addEventListener("keydown", onPanelKey);
    panel.addEventListener("mousemove", (e) => {
      const el = e.target.closest(".dd-option");
      if (!el) return;
      const k = visibleOptions().indexOf(el);
      if (k !== inst.active) { inst.active = k; highlight(false); }
    });
    panel.addEventListener("click", (e) => {
      const opt = e.target.closest(".dd-option");
      if (opt) { choose(Number(opt.dataset.index)); return; }
      const action = e.target.closest("[data-action]")?.dataset.action;
      if (action === "clear") { Array.from(sel.options).forEach((o) => { o.selected = false; }); sel.dispatchEvent(new Event("change", { bubbles: true })); renderPanel(); renderTrigger(); }
      if (action === "done") inst.close();
      if (action === "new") { inst.close(false); sel.dispatchEvent(new CustomEvent("dd-action", { detail: "new" })); }
    });

    // đồng bộ khi code gán giá trị / thay danh sách option
    Object.defineProperty(sel, "value", { configurable: true, get() { return VALUE.get.call(this); }, set(v) { VALUE.set.call(this, v); renderTrigger(); } });
    Object.defineProperty(sel, "selectedIndex", { configurable: true, get() { return INDEX.get.call(this); }, set(v) { INDEX.set.call(this, v); renderTrigger(); } });
    new MutationObserver(() => { renderTrigger(); if (current === inst) renderPanel(); })
      .observe(sel, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled", "selected", "label"] });
    sel.form?.addEventListener("reset", () => setTimeout(renderTrigger));
    sel.addEventListener("change", renderTrigger);

    inst.refresh = renderTrigger;
    renderTrigger();
    sel._ui = inst;
    instances.add(inst);
    return inst;
  }

  function enhanceAll(root = document) {
    root.querySelectorAll("select:not(.native-hidden)").forEach((s) => enhanceSelect(s));
  }

  function refreshAll() {
    instances.forEach((inst) => {
      if (!document.contains(inst.sel)) { instances.delete(inst); return; }
      inst.refresh();
    });
  }

  // ------------------------------------------------------------ hộp thoại (popup)
  const TONE_ICON = { primary: "sparkle", success: "check", danger: "trash", warning: "info", info: "info" };

  function modal(opts) {
    const {
      title, message = "", html = "", tone = "primary", iconName, input = null,
      confirmText = "Đồng ý", cancelText = "Huỷ", hideCancel = false,
    } = opts;
    return new Promise((resolve) => {
      const dlg = document.createElement("dialog");
      dlg.className = `modal tone-${tone}`;
      dlg.setAttribute("aria-labelledby", "modalTitle");
      const ic = typeof icon === "function" ? icon(iconName || TONE_ICON[tone] || "info") : "";
      dlg.innerHTML = `
        <form method="dialog" class="modal-form" novalidate>
          <button type="button" class="modal-x" aria-label="Đóng" data-close>×</button>
          <div class="modal-head">
            <span class="modal-icon">${ic}</span>
            <div><h2 id="modalTitle">${escH(title)}</h2>${message ? `<p>${escH(message)}</p>` : ""}</div>
          </div>
          ${html ? `<div class="modal-body">${html}</div>` : ""}
          ${input ? `<label class="field modal-field"><span class="field-label">${escH(input.label || "")}</span>
            <input name="modalInput" type="${input.type || "text"}" value="${escH(input.value || "")}" placeholder="${escH(input.placeholder || "")}" maxlength="${input.maxlength || 120}" autocomplete="off">
            <small class="modal-error" hidden></small></label>` : ""}
          <div class="modal-actions">
            ${hideCancel ? "" : `<button type="button" class="btn outline" data-close>${escH(cancelText)}</button>`}
            <button type="submit" class="btn ${tone === "danger" ? "danger-solid" : "primary"}" value="ok">${escH(confirmText)}</button>
          </div>
        </form>`;
      document.body.appendChild(dlg);
      const form = dlg.querySelector("form");
      const field = dlg.querySelector('input[name="modalInput"]');
      let result = { ok: false, value: null };
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        if (field) {
          const v = field.value.trim();
          const err = input.required && !v ? (input.requiredMessage || "Vui lòng nhập thông tin.") : null;
          if (err) {
            const el = dlg.querySelector(".modal-error");
            el.textContent = err; el.hidden = false; field.focus();
            return;
          }
          result = { ok: true, value: v };
        } else {
          result = { ok: true, value: null };
        }
        dlg.close();
      });
      dlg.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dlg.close()));
      dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); }); // bấm ra ngoài
      dlg.addEventListener("close", () => {
        dlg.classList.remove("show");
        setTimeout(() => dlg.remove(), 160);
        resolve(result);
      });
      dlg.showModal();
      requestAnimationFrame(() => dlg.classList.add("show"));
      (field || dlg.querySelector('button[type="submit"]')).focus();
      if (field) field.select();
    });
  }

  function openDialog(dlg) {
    dlg.showModal();
    requestAnimationFrame(() => dlg.classList.add("show"));
    if (!dlg._wired) {
      dlg._wired = true;
      dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
      dlg.addEventListener("close", () => dlg.classList.remove("show"));
    }
  }

  // ------------------------------------------------------------ thông báo nổi
  const TOAST_ICON = { success: "check", error: "info", info: "bulb", warning: "info" };
  function toast(message, type = "info", ms = 4200) {
    let stack = document.getElementById("toastStack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "toastStack";
      stack.className = "toast-stack";
      stack.setAttribute("role", "status");
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    const el = document.createElement("div");
    el.className = `toast-item ${type}`;
    const ic = typeof icon === "function" ? icon(TOAST_ICON[type] || "info") : "";
    el.innerHTML = `<span class="toast-icon">${ic}</span><span class="toast-msg">${escH(message)}</span><button type="button" class="toast-x" aria-label="Đóng">×</button>`;
    const remove = () => { el.classList.remove("show"); setTimeout(() => el.remove(), 200); };
    el.querySelector(".toast-x").addEventListener("click", remove);
    stack.appendChild(el);
    requestAnimationFrame(() => el.classList.add("show"));
    setTimeout(remove, ms);
  }

  return { enhanceSelect, enhanceAll, refreshAll, modal, openDialog, toast };
})();
