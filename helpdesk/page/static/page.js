import {
  LoginExpired,
  fetchPageSettings,
  logIn,
  sendMessage,
  sendRecording,
} from "./api.js";
import { canRecord, startRecording } from "./recorder.js";

const ROLE_NAMES = { employee: "Employee", hr: "HR", it: "IT" };

const loginView = document.getElementById("login-view");
const loginForm = document.getElementById("login-form");
const loginError = document.getElementById("login-error");
const chatView = document.getElementById("chat-view");
const messages = document.getElementById("messages");
const introduction = messages.firstElementChild;
const messageForm = document.getElementById("message-form");
const messageInput = document.getElementById("message");
const sendButton = document.getElementById("send");
const microphoneButton = document.getElementById("microphone");
const recordingStatus = document.getElementById("recording-status");

// Kept only in memory, so reloading or closing the page logs out.
let accessToken = null;
let activeRecording = null;
let settings;

try {
  settings = await fetchPageSettings();
  messageInput.maxLength = settings.max_message_length;
  microphoneButton.hidden = !(settings.is_voice_available && canRecord());
  showDemoButtons();
} catch (error) {
  loginError.textContent = error.message;
}
loginView.hidden = false;

// Login

function showDemoButtons() {
  for (const account of settings.demo_accounts) {
    const button = document.createElement("button");
    button.type = "button";
    button.append(account.first_name, createElement("span", "", ROLE_NAMES[account.role]));
    button.addEventListener("click", () => openChat(account.email, settings.demo_password));
    document.getElementById("demo-buttons").append(button);
  }
}

loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  openChat(loginForm.email.value, loginForm.password.value);
});

async function openChat(email, password) {
  loginError.textContent = "";
  try {
    const login = await logIn(email, password);
    accessToken = login.access_token;
    document.getElementById("logged-in-as").textContent =
      `${email} (${login.employee_id}, ${ROLE_NAMES[login.role]})`;
  } catch (error) {
    loginError.textContent = error.message;
    return;
  }
  loginForm.reset();
  loginView.hidden = true;
  chatView.hidden = false;
  messageInput.focus();
}

document.getElementById("log-out").addEventListener("click", () => logOut());

function logOut(reason = "") {
  accessToken = null;
  activeRecording?.stop();
  // The next person to log in must not see, or hear, this person's answers.
  stopReadingAloud();
  messages.replaceChildren(introduction);
  messageInput.value = "";
  chatView.hidden = true;
  loginView.hidden = false;
  loginError.textContent = reason;
}

// Typed questions

messageForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = messageInput.value.trim();
  if (!message) return;

  messageInput.value = "";
  showQuestion(message);
  await showReplyTo((token) => sendMessage(message, token));
});

messageInput.addEventListener("keydown", (event) => {
  const isSendKey = event.key === "Enter" && !event.shiftKey && !event.isComposing;
  if (!isSendKey) return;
  event.preventDefault();
  if (!sendButton.disabled) messageForm.requestSubmit();
});

// Spoken questions

microphoneButton.addEventListener("click", () => {
  if (activeRecording) activeRecording.stop();
  else recordQuestion();
});

async function recordQuestion() {
  const tokenAtStart = accessToken;
  stopReadingAloud();
  recordingStatus.textContent = "";
  setComposerEnabled(false);
  try {
    activeRecording = await startRecording(settings.max_recording_seconds);
  } catch (error) {
    recordingStatus.textContent = error.message;
    setComposerEnabled(true);
    return;
  }

  // Logged out while the browser was asking for permission.
  if (accessToken !== tokenAtStart) activeRecording.stop();

  microphoneButton.disabled = false;
  microphoneButton.classList.add("recording");
  microphoneButton.textContent = "Stop and send";
  recordingStatus.textContent = "Recording. Ask your question, then press Stop and send.";

  const recording = await activeRecording.finished;

  activeRecording = null;
  microphoneButton.classList.remove("recording");
  microphoneButton.textContent = "Speak";
  recordingStatus.textContent = "";
  if (accessToken !== tokenAtStart) {
    setComposerEnabled(true);
    return;
  }

  const question = showQuestion("Working out what you said…");
  await showReplyTo(
    async (token) => {
      const reply = await sendRecording(recording, token);
      question.replaceChildren(
        createElement("p", "note", "I heard"),
        createElement("p", "message-text", reply.heard_message),
      );
      return reply;
    },
    () => question.replaceChildren(createElement("p", "message-text", "Voice recording")),
  );
}

// Messages

/** Show a waiting message until `requestReply` has the reply, then the reply or what went wrong. */
async function showReplyTo(requestReply, onFailure = () => {}) {
  const tokenAtStart = accessToken;
  const replyBox = createElement("section", "reply");
  replyBox.append(createElement("p", "note", "Looking into it…"));
  messages.append(replyBox);
  scrollToEnd();
  setComposerEnabled(false);

  try {
    const reply = await requestReply(tokenAtStart);
    // Someone may have logged out, or in as another person, while the reply was on its way.
    if (accessToken !== tokenAtStart) return;
    showReply(replyBox, reply);
  } catch (error) {
    if (accessToken !== tokenAtStart) return;
    if (error instanceof LoginExpired) {
      logOut(error.message);
      return;
    }
    onFailure();
    replyBox.classList.add("failed");
    replyBox.replaceChildren(createElement("p", "message-text", error.message));
  } finally {
    setComposerEnabled(true);
  }
  scrollToEnd();
  messageInput.focus();
}

function showReply(replyBox, reply) {
  replyBox.replaceChildren(createElement("p", "message-text", tidyFormatting(reply.answer)));

  if (reply.sources.length > 0) {
    const sources = createElement("ul", "sources");
    for (const source of reply.sources) {
      sources.append(createElement("li", "", `Source: ${source.document}, ${source.clause}`));
    }
    replyBox.append(sources);
  }

  const isSpokenReply = "spoken_answer_wav_base64" in reply;
  if (isSpokenReply && reply.spoken_answer_wav_base64) {
    readAloud(replyBox, reply.spoken_answer_wav_base64);
  } else if (isSpokenReply) {
    replyBox.append(createElement("p", "note", "This answer couldn't be read aloud."));
  }
}

/** The model sometimes writes Markdown, such as "* item" and "**bold**". */
function tidyFormatting(answer) {
  return answer.replace(/^[ \t]*[*-][ \t]+/gm, "• ").replaceAll("**", "");
}

function readAloud(replyBox, wavBase64) {
  const player = document.createElement("audio");
  player.controls = true;
  player.src = `data:audio/wav;base64,${wavBase64}`;
  replyBox.append(player);
  // Some browsers block sound that starts by itself. The player's own button still works.
  player.play().catch(() => {});
}

function stopReadingAloud() {
  for (const player of messages.querySelectorAll("audio")) player.pause();
}

function showQuestion(text) {
  const question = createElement("section", "question");
  question.append(createElement("p", "message-text", text));
  messages.append(question);
  return question;
}

function setComposerEnabled(isEnabled) {
  sendButton.disabled = !isEnabled;
  microphoneButton.disabled = !isEnabled;
}

function scrollToEnd() {
  messages.scrollTop = messages.scrollHeight;
}

/** Text is never added as HTML, so an answer can't change the page. */
function createElement(tag, className, text = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}
