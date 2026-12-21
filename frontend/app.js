const apiBase = "https://localhost:9443/api/v1";
const timeoutMs = 4500;

const statusMessage = document.querySelector("#connection-status");
const statusIndicator = document.querySelector("#connection-indicator");
const retryButton = document.querySelector("#retry-connection");
const bookingForm = document.querySelector("#booking-form");
const openButtons = document.querySelectorAll("[data-open]");
const dialogs = document.querySelectorAll("dialog");
let lastPageTrigger;

for (const button of openButtons) {
  button.addEventListener("click", () => {
    const dialog = document.getElementById(button.dataset.open);
    const currentDialog = button.closest("dialog");
    if (currentDialog) {
      currentDialog.close();
    } else {
      lastPageTrigger = button;
    }
    dialog.showModal();
    setExpanded(dialog.id, true);
    dialog.dispatchEvent(new Event("panelopen"));
  });
}

for (const dialog of dialogs) {
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    setExpanded(dialog.id, false);
    if (dialog.id === "booking") {
      bookingForm.reset();
    }
    if (!document.querySelector("dialog[open]")) {
      lastPageTrigger?.focus();
    }
  });
}

function setExpanded(dialogId, expanded) {
  for (const button of openButtons) {
    if (button.dataset.open === dialogId) {
      button.setAttribute("aria-expanded", String(expanded));
    }
  }
}

async function requestApi(path, {body, credentials = false, token, timeoutForRequest = timeoutMs} = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["X-CSRF-Token"] = token;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutForRequest);
  try {
    const response = await fetch(apiBase + path, {
      method: body === undefined ? "GET" : "POST",
      body: body === undefined ? undefined : JSON.stringify(body),
      mode: "cors",
      credentials: credentials ? "include" : "omit",
      cache: "no-store",
      redirect: "error",
      headers,
      signal: controller.signal,
    });
    const mediaType = response.headers.get("Content-Type")?.split(";", 1)[0].trim();
    if (!response.ok || mediaType !== "application/json") {
      const error = new Error("API-anmodningen mislykkedes.");
      error.status = response.status;
      throw error;
    }
    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

function showStatus(state, message) {
  statusIndicator.dataset.state = state;
  statusMessage.textContent = message;
}

async function checkConnection() {
  retryButton.disabled = true;
  showStatus("waiting", "Kontrollerer API-forbindelsen …");
  try {
    const data = await requestApi("/health");
    if (data?.status !== "ok") throw new Error("Ugyldigt statussvar");
    showStatus("ready", "API-forbindelsen er klar");
  } catch (error) {
    const message = error.name === "AbortError"
      ? "API’et svarede ikke i tide"
      : "API’et kan ikke nås";
    showStatus("unavailable", message);
  } finally {
    retryButton.disabled = false;
  }
}

if (location.protocol === "file:") {
  retryButton.hidden = true;
  showStatus("unavailable", "Lokal forhåndsvisning · API-forbindelsen kræver HTTPS");
} else {
  retryButton.addEventListener("click", checkConnection);
  checkConnection();
}
