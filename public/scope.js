// Which documents the next question searches: all of them, or a chosen few.

import { byId, element, icon, toast } from "./ui.js";

const MAX_SELECTED = 20; // The API accepts no more.

let documents = [];
let selected = new Set(); // Empty means "all documents".

// The ids to send with a question, or null for all documents.
export function selectedIds() {
  return selected.size ? [...selected] : null;
}

export function selectedNames() {
  return documents.filter((d) => selected.has(d.id)).map((d) => d.filename);
}

function label() {
  if (!selected.size) return `All documents (${documents.length})`;
  if (selected.size === 1) return selectedNames()[0] ?? "1 document";
  return `${selected.size} documents selected`;
}

function chip(item) {
  const node = element("li", "", "chip");
  const remove = element("button", "", "chip-remove");
  remove.type = "button";
  remove.setAttribute("aria-label", `Stop searching only ${item.filename}`);
  remove.append(icon("x"));
  remove.addEventListener("click", () => toggle(item.id, false));
  node.append(icon("file"), element("span", item.filename), remove);
  return node;
}

function option(item) {
  const box = element("input");
  box.type = "checkbox";
  box.value = item.id;
  box.checked = selected.has(item.id);
  box.addEventListener("change", () => {
    box.checked = toggle(item.id, box.checked);
  });
  const row = element("label");
  row.append(box, element("span", item.filename));
  const node = element("li");
  node.append(row);
  return node;
}

function renderOptions() {
  const query = byId("scope-filter").value.trim().toLowerCase();
  const matches = documents.filter((d) => d.filename.toLowerCase().includes(query));
  byId("scope-options").replaceChildren(
    ...(matches.length ? matches.map(option) : [element("li", "No match.", "muted")]),
  );
}

function render() {
  byId("scope-button").hidden = !documents.length;
  byId("scope-label").textContent = documents.length ? label() : "";
  byId("scope-all").disabled = !selected.size;
  byId("chips").replaceChildren(...documents.filter((d) => selected.has(d.id)).map(chip));
}

// Returns whether the document is selected afterwards.
function toggle(id, on) {
  if (on && selected.size >= MAX_SELECTED) {
    toast(`You can select up to ${MAX_SELECTED} documents.`, true);
    return false;
  }
  if (on) selected.add(id);
  else selected.delete(id);
  render();
  const box = byId("scope-options").querySelector(`input[value="${id}"]`);
  if (box) box.checked = on;
  return on;
}

export function selectOnly(ids) {
  selected = new Set(ids.slice(0, MAX_SELECTED));
  render();
  renderOptions();
}

export function addToSelection(ids) {
  selectOnly([...new Set([...selected, ...ids])]);
}

export function setScopeDocuments(list) {
  documents = list;
  const existing = new Set(list.map((d) => d.id));
  const kept = [...selected].filter((id) => existing.has(id));
  if (selected.size && !kept.length) {
    toast("The selected document was removed. Searching all documents now.");
  }
  selected = new Set(kept);
  if (!list.length) setOpen(false);
  render();
  renderOptions();
}

export function resetScope() {
  documents = [];
  selected = new Set();
  byId("scope-filter").value = "";
  setOpen(false);
  render();
  renderOptions();
}

export function clearSelection() {
  selectOnly([]);
}

function setOpen(open) {
  byId("scope-menu").hidden = !open;
  byId("scope-button").setAttribute("aria-expanded", String(open));
}

export function initScope() {
  byId("scope-button").addEventListener("click", () => {
    const open = byId("scope-menu").hidden;
    setOpen(open);
    if (open) {
      renderOptions();
      byId("scope-filter").focus();
    }
  });
  byId("scope-filter").addEventListener("input", renderOptions);
  byId("scope-filter").addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault(); // Do not send the question.
  });
  byId("scope-all").addEventListener("click", clearSelection);
  byId("scope-done").addEventListener("click", () => setOpen(false));
  document.addEventListener("click", (event) => {
    // A removed row is no longer in the page, so check the original path.
    const inside = event.composedPath().some((n) => n.id === "scope-menu" || n.id === "scope-button");
    if (!inside) setOpen(false);
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !byId("scope-menu").hidden) {
      setOpen(false);
      byId("scope-button").focus();
    }
  });
}
