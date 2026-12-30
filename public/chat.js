// The conversation: questions, streamed answers, citations and the composer.

import { api, serverEvents } from "./api.js";
import { renderMarkdown } from "./markdown.js";
import {
  clearSelection,
  initScope,
  resetScope,
  selectedIds,
  selectedNames,
  setScopeDocuments,
} from "./scope.js";
import { byId, element, icon, toast } from "./ui.js";

const MAX_QUESTION = 1000;
const COUNTER_FROM = 800;
const FLASH_MILLISECONDS = 1600;
const NEAR_BOTTOM_PIXELS = 120;

let controller = null; // Set while an answer is being written.
let pendingUploads = 0; // Questions wait until files added here are indexed.

const input = () => byId("question");

function updateComposer() {
  const field = input();
  field.style.height = "auto";
  field.style.height = `${field.scrollHeight}px`;
  byId("send-button").disabled = !field.value.trim() || pendingUploads > 0;
  byId("send-button").hidden = Boolean(controller);
  byId("stop-button").hidden = !controller;
  const counter = byId("counter");
  counter.hidden = field.value.length < COUNTER_FROM;
  counter.textContent = `${field.value.length} / ${MAX_QUESTION}`;
}

export function setUploading(active) {
  pendingUploads += active ? 1 : -1;
  updateComposer();
}

// Update the picker and the empty chat when the library changes.
// `list` is null when nothing has been loaded yet.
export function setDocuments(list) {
  if (list === null) resetScope();
  else setScopeDocuments(list);
  const count = list === null ? null : list.length;
  const hasDocuments = count > 0;
  byId("suggestions").hidden = !hasDocuments;
  byId("chat-empty-upload").hidden = count !== 0;
  byId("chat-empty-text").textContent =
    count === 0
      ? "Add a PDF to your library, then ask anything about it."
      : "Answers come only from your library and cite the page.";
}

export function resetChat() {
  controller?.abort();
  controller = null;
  byId("messages").replaceChildren();
  byId("chat-uploads").replaceChildren();
  clearSelection();
  byId("chat-empty").hidden = false;
  input().value = "";
  updateComposer();
}

function followIfNearBottom(change) {
  const thread = byId("thread");
  const distance = thread.scrollHeight - thread.scrollTop - thread.clientHeight;
  change();
  if (distance < NEAR_BOTTOM_PIXELS) thread.scrollTop = thread.scrollHeight;
}

function thinking() {
  const node = element("div", "", "thinking");
  const dots = element("span", "", "dots");
  dots.append(element("i"), element("i"), element("i"));
  node.append(dots, element("span", "Searching your documents"));
  return node;
}

function callout(message, isError = false) {
  const node = element("div", "", isError ? "callout error" : "callout");
  node.append(icon(isError ? "alert" : "unknown"), element("span", message));
  return node;
}

// Source cards, plus a citation factory that links a number to its card.
function sourceCards(sources) {
  const cards = new Map();
  const list = element("div", "", "sources");
  for (const source of sources) {
    const card = element("div", "", "source-card");
    const label = element("span");
    label.append(element("b", source.filename), element("small", `Page ${source.page}`));
    card.append(element("span", String(source.number), "cite"), label);
    cards.set(source.number, card);
    list.append(card);
  }
  const cite = (number) => {
    const card = cards.get(number);
    if (!card) return null;
    const button = element("button", String(number), "cite");
    button.type = "button";
    button.setAttribute("aria-label", `Show source ${number}`);
    button.addEventListener("click", () => {
      card.scrollIntoView({ block: "nearest", behavior: "smooth" });
      card.classList.add("flash");
      setTimeout(() => card.classList.remove("flash"), FLASH_MILLISECONDS);
    });
    return button;
  };
  return { list, cite };
}

function copyButton(text) {
  const button = element("button", "", "text-button");
  button.type = "button";
  button.append(icon("copy"), element("span", "Copy"));
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      toast("Answer copied.");
    } catch {
      toast("Could not copy. Select the text instead.", true);
    }
  });
  return button;
}

function finishAnswer(body, textNode, result) {
  const { list, cite } = sourceCards(result.sources);
  renderMarkdown(textNode, result.answer, cite);
  if (!result.found) {
    body.append(callout("Nothing in your documents answers this. Try other words."));
    return;
  }
  if (result.sources.length) body.append(list);
  else body.append(callout("This answer cites no source. Do not rely on it.", true));
  const actions = element("div", "", "message-actions");
  actions.append(copyButton(result.answer));
  body.append(actions);
}

async function ask(question) {
  if (controller || pendingUploads > 0) return;
  const documentIds = selectedIds();
  const names = selectedNames();
  const own = new AbortController();
  controller = own;

  const answer = element("div", "", "message answer");
  const body = element("div", "", "answer-body");
  const textNode = element("div", "", "answer-text");
  textNode.append(thinking());
  body.append(textNode);
  answer.append(icon("logo", "logo"), body);

  byId("chat-empty").hidden = true;
  const asked = element("div", question, "message question");
  if (names.length) asked.append(element("small", `In: ${names.join(", ")}`, "asked-in"));
  byId("messages").append(asked, answer);
  input().value = "";
  updateComposer();
  byId("thread").scrollTop = byId("thread").scrollHeight;

  let text = "";
  try {
    const response = await api("/api/ask/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(
        documentIds ? { question, document_ids: documentIds } : { question },
      ),
      signal: own.signal,
    });
    let finished = false;
    for await (const { event: name, data } of serverEvents(response)) {
      if (name === "token") {
        text += data.text;
        followIfNearBottom(() => renderMarkdown(textNode, text));
      } else if (name === "done") {
        followIfNearBottom(() => finishAnswer(body, textNode, data));
        finished = true;
      } else if (name === "error") {
        throw new Error(data.message);
      }
    }
    if (!finished) throw new Error("The answer was interrupted. Try again.");
  } catch (error) {
    if (!text) textNode.replaceChildren();
    body.append(
      own.signal.aborted
        ? callout("You stopped this answer. It may be incomplete.")
        : callout(error.message, true),
    );
  } finally {
    // A new chat may already have replaced this request.
    if (controller === own) controller = null;
    updateComposer();
  }
}

function submit() {
  const question = input().value.trim();
  if (question && !controller) ask(question);
}

export function initChat() {
  initScope();
  byId("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });
  input().addEventListener("input", updateComposer);
  input().addEventListener("keydown", (event) => {
    // Enter sends and Shift+Enter adds a line. Ignore Enter while composing text.
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });
  byId("stop-button").addEventListener("click", () => controller?.abort());
  byId("new-chat").addEventListener("click", () => {
    resetChat();
    location.hash = "#/app/chat";
    input().focus();
  });
  byId("suggestions").addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button) ask(button.textContent);
  });
  updateComposer();
}
