"use strict";

function createReportDropdown(select) {
  const label = select.labels[0];
  if (!label || select.multiple || select.size > 1) return {sync() {}};

  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.id = select.id + "Trigger";
  trigger.className = "filter-trigger";
  const value = document.createElement("span");
  trigger.append(value);

  const menu = document.createElement("ul");
  menu.id = select.id + "List";
  menu.className = "filter-menu";
  menu.hidden = true;
  menu.setAttribute("role", "listbox");
  label.id ||= select.id + "Label";
  menu.setAttribute("aria-labelledby", label.id);
  trigger.setAttribute("role", "combobox");
  trigger.setAttribute("aria-labelledby", label.id);
  trigger.setAttribute("aria-controls", menu.id);
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");

  let entries = [], active = -1, prefix = "", previousKeyTime = 0;

  function close() {
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    trigger.removeAttribute("aria-activedescendant");
    prefix = "";
  }

  function sync() {
    const selected = select.selectedOptions[0];
    value.textContent = selected?.label || "";
    trigger.title = value.textContent;
    trigger.disabled = select.disabled || select.options.length === 0;
    if (!menu.hidden) close();
  }

  function place() {
    const anchor = trigger.getBoundingClientRect();
    const screen = window.visualViewport;
    const left = (screen?.offsetLeft || 0) + 4, top = (screen?.offsetTop || 0) + 4;
    const right = left + (screen?.width || innerWidth) - 8;
    const bottom = top + (screen?.height || innerHeight) - 8;
    if (anchor.bottom <= top || anchor.top >= bottom || anchor.right <= left || anchor.left >= right) {
      close();
      return;
    }
    const width = Math.min(Math.max(anchor.width, 160), right - left);
    const below = bottom - anchor.bottom - 4;
    const above = anchor.top - top - 4;
    const upward = below < Math.min(menu.scrollHeight + 2, 320) && above > below;
    menu.dataset.side = upward ? "above" : "below";
    menu.style.width = width + "px";
    menu.style.maxHeight = Math.max(0, Math.min(320, upward ? above : below)) + "px";
    menu.style.left = Math.max(left, Math.min(anchor.left, right - width)) + "px";
    menu.style.top = (upward ? anchor.top - 4 - menu.offsetHeight : anchor.bottom + 4) + "px";
  }

  function highlight(index, scroll = true) {
    const option = entries[index];
    if (!option || option.disabled) return;
    if (active >= 0) menu.children[active].removeAttribute("data-active");
    active = index;
    const item = menu.children[index];
    item.dataset.active = "";
    trigger.setAttribute("aria-activedescendant", item.id);
    if (!scroll) return;
    const start = item.offsetTop, end = start + item.offsetHeight;
    if (start < menu.scrollTop) menu.scrollTop = start;
    else if (end > menu.scrollTop + menu.clientHeight) menu.scrollTop = end - menu.clientHeight;
  }

  function open() {
    if (trigger.disabled || !menu.hidden) return;
    entries = Array.from(select.options);
    const rows = document.createDocumentFragment();
    entries.forEach((option, index) => {
      const row = document.createElement("li");
      row.id = menu.id + "-" + index;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", String(option.selected));
      if (option.disabled) row.setAttribute("aria-disabled", "true");
      row.dataset.index = String(index);
      const text = document.createElement("span");
      text.textContent = option.label;
      row.append(text);
      row.title = option.label;
      rows.append(row);
    });
    menu.replaceChildren(rows);
    active = -1;
    menu.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    place();
    if (!menu.hidden) highlight(entries[select.selectedIndex]?.disabled || select.selectedIndex < 0
      ? entries.findIndex(option => !option.disabled) : select.selectedIndex);
  }

  function choose(index) {
    if (!entries[index] || entries[index].disabled) return;
    close();
    if (select.selectedIndex === index) return;
    select.selectedIndex = index;
    sync();
    select.dispatchEvent(new Event("input", {bubbles: true}));
    select.dispatchEvent(new Event("change", {bubbles: true}));
  }

  function move(start, step) {
    for (let i = start; i >= 0 && i < entries.length; i += step) {
      if (!entries[i].disabled) { highlight(i); return; }
    }
  }

  function typeahead(key) {
    const now = performance.now(), letter = key.toLocaleLowerCase();
    if (now - previousKeyTime > 800) prefix = "";
    const cycle = prefix === "" || prefix === letter;
    prefix = cycle ? letter : prefix + letter;
    previousKeyTime = now;
    for (let n = 0; n < entries.length; n++) {
      const i = (Math.max(0, active + Number(cycle)) + n) % entries.length;
      if (!entries[i].disabled && entries[i].label.trim().toLocaleLowerCase().startsWith(prefix)) {
        highlight(i);
        break;
      }
    }
  }

  trigger.addEventListener("click", () => { if (menu.hidden) open(); else close(); });
  trigger.addEventListener("keydown", event => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    const key = event.key;
    if (key === "Tab") { close(); return; }
    if (key === "Escape") {
      if (menu.hidden) return;
      event.preventDefault();
      close();
      return;
    }
    const closed = menu.hidden;
    if (key === "Enter" || key === " ") {
      event.preventDefault();
      if (event.repeat) return;
      if (closed) open();
      else choose(active);
      return;
    }
    if (!["ArrowUp", "ArrowDown", "Home", "End"].includes(key) && key.length !== 1) return;
    event.preventDefault();
    if (closed) open();
    if (menu.hidden) return;
    if (key === "Home") move(0, 1);
    else if (key === "End") move(entries.length - 1, -1);
    else if (key === "ArrowDown") { if (!closed) move(active + 1, 1); }
    else if (key === "ArrowUp") { if (!closed) move(active - 1, -1); }
    else typeahead(key);
  });

  menu.addEventListener("pointermove", event => {
    const row = event.target.closest("[role=option]");
    if (event.pointerType === "mouse" && row && Number(row.dataset.index) !== active) {
      highlight(Number(row.dataset.index), false);
    }
  });
  menu.addEventListener("mousedown", event => {
    if (event.target.closest("[role=option]")) event.preventDefault();
  });
  menu.addEventListener("click", event => {
    const row = event.target.closest("[role=option]");
    if (!row) return;
    choose(Number(row.dataset.index));
    trigger.focus({preventScroll: true});
  });
  function dismissOutside(event) {
    if (!menu.hidden && !trigger.contains(event.target) && !menu.contains(event.target)) close();
  }
  function reposition(event) {
    if (!menu.hidden && event.target !== menu) place();
  }
  document.addEventListener("pointerdown", dismissOutside);
  document.addEventListener("focusin", dismissOutside);
  document.addEventListener("scroll", reposition, true);
  window.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("resize", reposition);
  window.visualViewport?.addEventListener("scroll", reposition);
  select.addEventListener("change", sync);

  // Keep the native control available until the enhanced control is in the document.
  document.body.append(menu);
  select.after(trigger);
  label.htmlFor = trigger.id;
  select.classList.add("filter-native");
  select.hidden = true;
  sync();
  return {sync};
}
