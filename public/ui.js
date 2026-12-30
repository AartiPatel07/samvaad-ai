// Small helpers shared by the screens.
// Text from users, files and the model is only ever added as text, never as HTML.

const SVG_NS = "http://www.w3.org/2000/svg";
const TOAST_MILLISECONDS = 5000;

export const byId = (id) => document.getElementById(id);

export function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

export function icon(name, className = "icon") {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

export function toast(message, isError = false) {
  const node = element("div", "", isError ? "toast error" : "toast");
  node.append(icon(isError ? "alert" : "check"), element("span", message));
  byId("toasts").append(node);
  setTimeout(() => node.remove(), TOAST_MILLISECONDS);
}

// Show the confirmation dialog. Resolves to true only if the user confirms.
export function confirmAction(title, text) {
  const dialog = byId("confirm-dialog");
  byId("confirm-title").textContent = title;
  byId("confirm-text").textContent = text;
  dialog.returnValue = "cancel"; // Pressing Escape keeps this value.
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), {
      once: true,
    });
  });
}

byId("confirm-dialog").addEventListener("click", (event) => {
  const button = event.target.closest("[data-answer]");
  if (button) byId("confirm-dialog").close(button.dataset.answer);
});
