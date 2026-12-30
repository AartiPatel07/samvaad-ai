// Calls to our own API, always with the signed-in user's token.

import { accessToken, signOut } from "./auth.js";

const SESSION_ENDED = "Your session ended. Please sign in again.";

let onSessionEnd = () => {};

export function setSessionEndHandler(handler) {
  onSessionEnd = handler;
}

async function endSession() {
  await signOut();
  onSessionEnd();
  throw new Error(SESSION_ENDED);
}

function errorMessage(body) {
  return typeof body?.detail === "string" ? body.detail : "The request failed.";
}

export async function api(path, options = {}) {
  const token = await accessToken();
  if (!token) await endSession();
  const response = await fetch(path, {
    ...options,
    headers: { ...options.headers, Authorization: `Bearer ${token}` },
  });
  if (response.status === 401) await endSession();
  if (!response.ok) {
    throw new Error(errorMessage(await response.json().catch(() => ({}))));
  }
  return response;
}

// XMLHttpRequest is used because fetch cannot report upload progress.
export async function uploadFile(file, onProgress) {
  const token = await accessToken();
  if (!token) await endSession();
  const body = new FormData();
  body.append("file", file);

  const request = new XMLHttpRequest();
  const finished = new Promise((resolve, reject) => {
    request.addEventListener("load", () => resolve());
    request.addEventListener("error", () => reject(new Error("The upload failed.")));
  });
  request.upload.addEventListener("progress", (event) => {
    if (event.lengthComputable) onProgress(event.loaded / event.total);
  });
  request.open("POST", "/api/documents");
  request.setRequestHeader("Authorization", `Bearer ${token}`);
  request.responseType = "json";
  request.send(body);
  await finished;

  if (request.status === 401) await endSession();
  if (request.status < 200 || request.status >= 300) {
    throw new Error(errorMessage(request.response));
  }
  return request.response;
}

// Read Server-Sent Events from a POST response.
export async function* serverEvents(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop(); // The last part may be incomplete.
    for (const block of blocks) {
      const [eventLine, dataLine] = block.split("\n");
      yield { event: eventLine.slice(7), data: JSON.parse(dataLine.slice(6)) };
    }
  }
}
