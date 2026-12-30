// Entry point: routing between screens, sign-in, sidebar and settings.

import { api, setSessionEndHandler } from "./api.js";
import { currentSession, loadConfig, signIn, signOut, signUp } from "./auth.js";
import { initChat, resetChat } from "./chat.js";
import { initLibrary, loadDocuments, resetLibrary } from "./library.js";
import { byId, toast } from "./ui.js";

const COLLAPSE_KEY = "samvaad-sidebar-collapsed";
const PANELS = { chat: "Chat", library: "Library", settings: "Settings" };
const AUTH_TEXT = {
  signin: {
    title: "Welcome back",
    subtitle: "Sign in to your workspace.",
    button: "Sign in",
    switchText: "New to Samvaad AI?",
    switchLink: "Create an account",
    switchTo: "#/signup",
  },
  signup: {
    title: "Create your account",
    subtitle: "It takes an email address and a password.",
    button: "Create account",
    switchText: "Already have an account?",
    switchLink: "Sign in",
    switchTo: "#/signin",
  },
};

let authMode = "signin";
let loadedFor = null; // The email whose data is on screen.

function setAuthStatus(message = "", isInfo = false) {
  const status = byId("auth-status");
  status.hidden = !message;
  status.textContent = message;
  status.classList.toggle("info", isInfo);
}

function showAuth(mode) {
  authMode = mode;
  const text = AUTH_TEXT[mode];
  byId("auth-title").textContent = text.title;
  byId("auth-subtitle").textContent = text.subtitle;
  byId("auth-submit").textContent = text.button;
  byId("auth-switch-text").textContent = text.switchText;
  const link = byId("auth-switch-link");
  link.textContent = text.switchLink;
  link.href = text.switchTo;
  byId("password-hint").hidden = mode !== "signup";
  byId("password").autocomplete = mode === "signup" ? "new-password" : "current-password";
  setAuthStatus();
}

// Remove everything that belongs to the previous user.
function clearUserData() {
  loadedFor = null;
  resetChat();
  resetLibrary();
  byId("user-id").textContent = "";
  document.querySelectorAll("[data-email], [data-avatar]").forEach((node) => {
    node.textContent = "";
  });
  if (byId("confirm-dialog").open) byId("confirm-dialog").close("cancel");
}

async function loadUser(session) {
  if (loadedFor === session.email) return;
  clearUserData();
  loadedFor = session.email;
  document.querySelectorAll("[data-email]").forEach((n) => (n.textContent = session.email));
  document.querySelectorAll("[data-avatar]").forEach((n) => (n.textContent = session.email[0]));
  loadDocuments();
  try {
    const user = await (await api("/api/me")).json();
    if (loadedFor === session.email) byId("user-id").textContent = `User ID: ${user.id}`;
  } catch (error) {
    toast(error.message, true);
  }
}

function setDrawer(open) {
  byId("view-app").classList.toggle("drawer-open", open);
  byId("scrim").hidden = !open;
  byId("drawer-open").setAttribute("aria-expanded", String(open));
}

function showView(name) {
  for (const view of ["landing", "auth", "app"]) byId(`view-${view}`).hidden = view !== name;
}

function route() {
  const session = currentSession();
  const [, first = "", second = ""] = location.hash.split("/");
  setDrawer(false);
  document.querySelectorAll("[data-signed-in]").forEach((n) => (n.hidden = !session));
  document.querySelectorAll("[data-signed-out]").forEach((n) => (n.hidden = Boolean(session)));

  if (first === "app") {
    if (!session) {
      location.replace("#/signin");
      return;
    }
    const panel = second in PANELS ? second : "chat";
    showView("app");
    for (const name of Object.keys(PANELS)) byId(`panel-${name}`).hidden = name !== panel;
    document.querySelectorAll("[data-nav]").forEach((link) => {
      if (link.dataset.nav === panel) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    byId("page-title").textContent = PANELS[panel];
    document.title = `${PANELS[panel]} · Samvaad AI`;
    loadUser(session);
  } else if (first === "signin" || first === "signup") {
    if (session) {
      location.replace("#/app/chat");
      return;
    }
    showView("auth");
    showAuth(first);
    document.title = `${AUTH_TEXT[first].button} · Samvaad AI`;
  } else {
    showView("landing");
    document.title = "Samvaad AI";
  }
  window.scrollTo(0, 0);
}

async function authenticate(event) {
  event.preventDefault();
  const button = byId("auth-submit");
  const action = authMode === "signup" ? signUp : signIn;
  button.disabled = true;
  button.textContent = "Please wait";
  setAuthStatus();
  try {
    const session = await action(byId("email").value, byId("password").value);
    if (session) {
      byId("auth-form").reset();
      location.hash = "#/app/chat";
    } else {
      setAuthStatus("Check your email to confirm the account, then sign in.", true);
    }
  } catch (error) {
    setAuthStatus(error.message);
  } finally {
    button.disabled = false;
    button.textContent = AUTH_TEXT[authMode].button;
  }
}

async function logout() {
  await signOut();
  clearUserData();
  location.hash = "#/";
}

function initShell() {
  byId("auth-form").addEventListener("submit", authenticate);
  byId("toggle-password").addEventListener("click", () => {
    const field = byId("password");
    const show = field.type === "password";
    field.type = show ? "text" : "password";
    byId("toggle-password").setAttribute("aria-pressed", String(show));
  });
  byId("logout-button").addEventListener("click", logout);

  document.querySelectorAll("[data-scroll]").forEach((button) => {
    button.addEventListener("click", () => byId(button.dataset.scroll).scrollIntoView());
  });

  const radios = [...document.querySelectorAll('input[name="theme"]')];
  const syncRadios = () => {
    const choice = window.samvaadTheme.preference();
    radios.forEach((radio) => (radio.checked = radio.value === choice));
  };
  radios.forEach((radio) => {
    radio.addEventListener("change", () => window.samvaadTheme.set(radio.value));
  });
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      window.samvaadTheme.set(next);
      syncRadios();
    });
  });
  syncRadios();

  const app = byId("view-app");
  const collapse = byId("collapse-button");
  const setCollapsed = (collapsed) => {
    app.classList.toggle("collapsed", collapsed);
    collapse.setAttribute("aria-expanded", String(!collapsed));
    collapse.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
  };
  setCollapsed(localStorage.getItem(COLLAPSE_KEY) === "yes");
  collapse.addEventListener("click", () => {
    const collapsed = !app.classList.contains("collapsed");
    setCollapsed(collapsed);
    localStorage.setItem(COLLAPSE_KEY, collapsed ? "yes" : "no");
  });

  byId("drawer-open").addEventListener("click", () => {
    setDrawer(true);
    byId("drawer-close").focus();
  });
  byId("drawer-close").addEventListener("click", () => setDrawer(false));
  byId("scrim").addEventListener("click", () => setDrawer(false));
  // Choosing anything in the drawer closes it, even the current page.
  byId("sidebar").addEventListener("click", (event) => {
    if (event.target.closest("a, #new-chat")) setDrawer(false);
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setDrawer(false);
  });
}

setSessionEndHandler(() => {
  clearUserData();
  location.hash = "#/signin";
});
initShell();
initChat();

try {
  const config = await loadConfig();
  initLibrary(config.maxUploadMb);
  window.addEventListener("hashchange", route);
  route();
} catch (error) {
  showView("landing");
  toast(error.message, true);
}
