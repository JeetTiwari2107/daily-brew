"use strict";

const form = document.getElementById("chat-form");
const input = document.getElementById("chat-input");
const sendButton = document.getElementById("chat-send");
const messages = document.getElementById("chat-messages");
const status = document.getElementById("chat-status");
const questionButtons = Array.from(document.querySelectorAll("[data-question]"));
const REQUEST_TIMEOUT_MS = 25000;

let requestActive = false;

function addMessage(text, speaker) {
  const bubble = document.createElement("p");
  bubble.className = "chat-bubble chat-bubble--" + speaker;
  bubble.textContent = text;
  messages.append(bubble);
  bubble.scrollIntoView({ block: "nearest" });
}

function setRequestActive(active) {
  requestActive = active;
  input.disabled = active;
  sendButton.disabled = active;
  questionButtons.forEach(button => {
    button.disabled = active;
  });
}

async function readJsonSafely(response) {
  try {
    const body = await response.text();
    return body ? JSON.parse(body) : null;
  } catch (_error) {
    return null;
  }
}

async function ask(question) {
  if (requestActive) return;
  setRequestActive(true);
  addMessage(question, "customer");
  status.textContent = "Brew Buddy is thinking...";
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ question }),
      signal: controller.signal,
    });
    const result = await readJsonSafely(response);
    if (!response.ok) {
      if (response.status === 429 || response.status === 503) {
        throw new Error("Brew Buddy is busy. Please try again shortly.");
      }
      throw new Error("Something went wrong. Please try again shortly.");
    }
    if (!result || typeof result.answer !== "string") {
      throw new Error("Something went wrong. Please try again shortly.");
    }
    addMessage(result.answer, "assistant");
    status.textContent = "";
  } catch (error) {
    let message = "Something went wrong. Please try again shortly.";
    if (error.name === "AbortError") {
      message = "That took too long. Please try again shortly.";
    } else if (error instanceof TypeError) {
      message = "Could not reach Brew Buddy. Check the connection and try again.";
    } else if (error.message) {
      message = error.message;
    }
    addMessage(message, "assistant");
    status.textContent = "Your message was not answered.";
  } finally {
    window.clearTimeout(timeoutId);
    setRequestActive(false);
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  if (requestActive) return;
  const question = input.value.trim();
  if (!question) {
    status.textContent = "Enter a question first.";
    input.focus();
    return;
  }
  input.value = "";
  void ask(question);
});

questionButtons.forEach(button => {
  button.addEventListener("click", () => void ask(button.dataset.question));
});