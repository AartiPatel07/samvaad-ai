// Uploading (button or drag and drop) and managing documents.

import { api, uploadFile } from "./api.js";
import { setDocuments, setUploading } from "./chat.js";
import { addToSelection, selectOnly } from "./scope.js";
import { byId, confirmAction, element, icon, toast } from "./ui.js";

const SIDEBAR_LIMIT = 6;
const DONE_ROW_MILLISECONDS = 6000;

let maxUploadMb = 4;
let documents = [];
// Changes when the user signs out, so late responses are thrown away.
let generation = 0;

function formatDate(value) {
  return new Date(value).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function showState(...nodes) {
  byId("library-state").replaceChildren(...nodes);
}

function visibleDocuments() {
  const query = byId("filter").value.trim().toLowerCase();
  const sort = byId("sort").value;
  const matches = documents.filter((d) => d.filename.toLowerCase().includes(query));
  return matches.sort((a, b) => {
    if (sort === "name") return a.filename.localeCompare(b.filename);
    const newestFirst = new Date(b.created_at) - new Date(a.created_at);
    return sort === "old" ? -newestFirst : newestFirst;
  });
}

function documentRow(item) {
  const info = element("span", "", "info");
  info.append(
    element("b", item.filename),
    element("small", `Added ${formatDate(item.created_at)}`),
  );
  const badge = element("span", "", "file-badge");
  badge.append(icon("file"));
  const remove = element("button", "", "icon-button");
  remove.type = "button";
  remove.title = "Delete";
  remove.setAttribute("aria-label", `Delete ${item.filename}`);
  remove.append(icon("trash"));
  remove.addEventListener("click", () => deleteDocument(item));
  const ask = element("button", "Ask", "button secondary small");
  ask.type = "button";
  ask.setAttribute("aria-label", `Ask only about ${item.filename}`);
  ask.addEventListener("click", () => {
    selectOnly([item.id]);
    location.hash = "#/app/chat";
    byId("question").focus();
  });
  const row = element("li");
  row.append(badge, info, ask, remove);
  return row;
}

function render() {
  const visible = visibleDocuments();
  byId("document-list").replaceChildren(...visible.map(documentRow));
  if (!documents.length) {
    showState(
      element("strong", "Your library is empty"),
      element("span", "Upload a PDF above to start asking questions."),
    );
  } else if (!visible.length) {
    showState(element("span", "No document name matches your search."));
  } else {
    showState();
  }
}

function renderSidebar() {
  const recent = [...documents]
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    .slice(0, SIDEBAR_LIMIT)
    .map((item) => {
      const row = element("li");
      row.title = item.filename;
      row.append(icon("file"), element("span", item.filename));
      return row;
    });
  byId("sidebar-list").replaceChildren(
    ...(recent.length ? recent : [element("li", "None yet")]),
  );
  byId("document-count").textContent = documents.length || "";
}

export async function loadDocuments() {
  const own = generation;
  if (!documents.length) {
    showState(element("div", "", "skeleton"), element("div", "", "skeleton"));
  }
  try {
    const loaded = await (await api("/api/documents")).json();
    if (own !== generation) return;
    documents = loaded;
    render();
    renderSidebar();
    setDocuments(documents);
  } catch (error) {
    if (own !== generation) return;
    const retry = element("button", "Try again", "button secondary");
    retry.type = "button";
    retry.addEventListener("click", loadDocuments);
    showState(
      element("strong", "Could not load your documents"),
      element("div", error.message),
      retry,
    );
  }
}

async function deleteDocument(item) {
  const confirmed = await confirmAction(
    "Delete document?",
    `"${item.filename}" will be permanently removed. This cannot be undone.`,
  );
  if (!confirmed) return;
  try {
    await api(`/api/documents/${item.id}`, { method: "DELETE" });
    toast("Document deleted.");
  } catch (error) {
    toast(error.message, true);
  }
  await loadDocuments();
}

function uploadRow(name, listId) {
  const node = element("li");
  const status = icon("file");
  const detail = element("span", "Uploading", "detail");
  const bar = element("progress");
  bar.max = 1;
  bar.value = 0;
  bar.setAttribute("aria-label", `Uploading ${name}`);
  const dismiss = element("button", "", "icon-button");
  dismiss.type = "button";
  dismiss.setAttribute("aria-label", "Dismiss");
  dismiss.append(icon("x"));
  dismiss.hidden = true;
  dismiss.addEventListener("click", () => node.remove());
  node.append(status, element("span", name, "name"), dismiss, detail, bar);
  byId(listId).append(node);

  return {
    progress(fraction) {
      if (fraction < 1) {
        bar.value = fraction;
        detail.textContent = `Uploading ${Math.round(fraction * 100)}%`;
      } else {
        // The server is now working and cannot report a percentage.
        bar.removeAttribute("value");
        detail.textContent = "Reading and indexing";
      }
    },
    finish(message, failed = false) {
      node.className = failed ? "failed" : "done";
      status.firstChild.setAttribute("href", failed ? "#i-alert" : "#i-check");
      detail.textContent = message;
      bar.remove();
      dismiss.hidden = false;
      if (!failed) setTimeout(() => node.remove(), DONE_ROW_MILLISECONDS);
    },
  };
}

// Upload one file after another, so a free-tier quota is not hit all at once.
// Returns the ids of the documents that are now ready.
export async function uploadFiles(files, listId = "uploads") {
  const own = generation;
  const ready = [];
  for (const file of files) {
    if (own !== generation) return [];
    const row = uploadRow(file.name, listId);
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      row.finish("Only PDF files are supported.", true);
    } else if (file.size > maxUploadMb * 1024 * 1024) {
      row.finish(`Larger than ${maxUploadMb} MB.`, true);
    } else {
      try {
        const result = await uploadFile(file, row.progress);
        if (own !== generation) return [];
        ready.push(result.document_id);
        const message = result.created ? "Ready to ask about" : "Already in your library";
        row.finish(message);
        toast(`${file.name}: ${message.toLowerCase()}.`);
        await loadDocuments();
      } catch (error) {
        row.finish(error.message, true);
        toast(`${file.name}: ${error.message}`, true);
      }
    }
  }
  return ready;
}

// A file added from the chat stays in the chat, and the next question searches it.
async function uploadFromChat(files) {
  setUploading(true);
  try {
    const ids = await uploadFiles(files, "chat-uploads");
    if (ids.length) {
      addToSelection(ids);
      byId("question").focus();
    }
  } finally {
    setUploading(false);
  }
}

export function resetLibrary() {
  generation += 1;
  documents = [];
  byId("document-list").replaceChildren();
  byId("sidebar-list").replaceChildren();
  byId("uploads").replaceChildren();
  byId("chat-uploads").replaceChildren();
  byId("document-count").textContent = "";
  byId("filter").value = "";
  showState();
  setDocuments(null);
}

export function initLibrary(limitMb) {
  maxUploadMb = limitMb;
  byId("size-limit").textContent = limitMb;
  const picker = byId("file");
  let fromChat = false; // Which button opened the file picker.
  byId("browse-button").addEventListener("click", () => {
    fromChat = false;
    picker.click();
  });
  byId("attach-button").addEventListener("click", () => {
    fromChat = true;
    picker.click();
  });
  picker.addEventListener("change", () => {
    const files = [...picker.files];
    picker.value = ""; // So the same file can be chosen again.
    if (!files.length) return;
    if (fromChat) uploadFromChat(files);
    else uploadFiles(files);
  });

  const zone = byId("dropzone");
  zone.addEventListener("dragover", (event) => {
    event.preventDefault();
    zone.classList.add("dragging");
  });
  zone.addEventListener("dragleave", (event) => {
    if (!zone.contains(event.relatedTarget)) zone.classList.remove("dragging");
  });
  zone.addEventListener("drop", (event) => {
    event.preventDefault();
    zone.classList.remove("dragging");
    uploadFiles([...event.dataTransfer.files]);
  });
  byId("panel-chat").addEventListener("drop", (event) => {
    event.preventDefault();
    uploadFromChat([...event.dataTransfer.files]);
  });
  // A file dropped outside the zone must not replace the app with the PDF.
  for (const name of ["dragover", "drop"]) {
    window.addEventListener(name, (event) => event.preventDefault());
  }

  byId("filter").addEventListener("input", render);
  byId("sort").addEventListener("change", render);
}
