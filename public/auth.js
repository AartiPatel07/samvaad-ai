// Sign in with Supabase Auth and keep the session for this browser tab.

const STORAGE_KEY = "samvaad-session";
const EXPIRY_MARGIN_SECONDS = 60;

let config = null;

export async function loadConfig() {
  const response = await fetch("/api/config");
  if (!response.ok) throw new Error("Could not load the app settings.");
  config = await response.json();
  return config;
}

async function authRequest(path, body, token) {
  const headers = { apikey: config.publishableKey, "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${config.supabaseUrl}/auth/v1/${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.msg || data.error_description || data.message || "Login failed.");
  }
  return data;
}

function saveSession(data) {
  const session = {
    accessToken: data.access_token,
    refreshToken: data.refresh_token,
    expiresAt: Math.floor(Date.now() / 1000) + data.expires_in,
    email: data.user.email,
  };
  // sessionStorage is cleared when the tab is closed.
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  return session;
}

export function currentSession() {
  return JSON.parse(sessionStorage.getItem(STORAGE_KEY));
}

export async function signIn(email, password) {
  return saveSession(await authRequest("token?grant_type=password", { email, password }));
}

// Returns a session, or null when Supabase wants the email confirmed first.
export async function signUp(email, password) {
  const data = await authRequest("signup", { email, password });
  return data.access_token ? saveSession(data) : null;
}

// Return a token that is still valid, refreshing it shortly before it expires.
export async function accessToken() {
  let session = currentSession();
  if (!session) return null;
  if (session.expiresAt - EXPIRY_MARGIN_SECONDS <= Date.now() / 1000) {
    try {
      const body = { refresh_token: session.refreshToken };
      session = saveSession(await authRequest("token?grant_type=refresh_token", body));
    } catch {
      sessionStorage.removeItem(STORAGE_KEY);
      return null;
    }
  }
  return session.accessToken;
}

export async function signOut() {
  const session = currentSession();
  sessionStorage.removeItem(STORAGE_KEY);
  if (session) {
    // Ask Supabase to end the session. The local logout has already happened.
    await authRequest("logout?scope=local", {}, session.accessToken).catch(() => {});
  }
}
