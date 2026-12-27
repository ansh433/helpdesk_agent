import {
  HelpdeskUnavailable,
  LoginExpired,
  confirmWrongAnswerReport,
  dismissWrongAnswerReport,
  fetchAnswerTrail,
  fetchPageSettings,
  fetchReviewer,
  fetchWrongAnswerReports,
  logIn,
  sendMessage,
  sendRecording,
  sendWrongAnswerReport,
} from "./api.js";
import { createButton, createElement, initialsOf } from "./elements.js";
import { createExchange } from "./exchange.js";
import { stopReadingAloud } from "./reading-aloud.js";
import { canRecord, startRecording } from "./recorder.js";
import { createReviewList } from "./review-list.js";
import { closeShortcutMenu, connectShortcutMenu } from "./shortcut-menu.js";
import { deselectTopics, fileExchange, forgetExchanges, showAllTopics } from "./topics.js";
import { readAnswerId } from "./trail.js";

const ROLE_NAMES = { employee: "Employee", hr: "HR", it: "IT" };

const loginView = document.getElementById("login-view");
const loginForm = document.getElementById("login-form");
const loginError = document.getElementById("login-error");
const workspace = document.getElementById("workspace");
const messages = document.getElementById("messages");
const messageForm = document.getElementById("message-form");
const messageInput = document.getElementById("message");
const sendButton = document.getElementById("send");
const microphoneButton = document.getElementById("microphone");
const microphoneLabel = document.getElementById("microphone-label");
const composerProblem = document.getElementById("composer-problem");
const conversation = document.getElementById("conversation");
const reviews = document.getElementById("reviews");
const reviewList = document.getElementById("review-list");
const openReviewsButton = document.getElementById("open-reviews");

// Kept only in memory, so reloading or closing the page logs out.
let accessToken = null;
let person = null;
let activeRecording = null;
let settings;

try {
  settings = await fetchPageSettings();
  messageInput.maxLength = settings.max_message_length;
  microphoneButton.hidden = !(settings.is_voice_available && canRecord());
  showDemoButtons();
  showStarters();
  connectShortcutMenu(settings.shortcuts, useShortcut);
} catch (error) {
  loginError.textContent = error.message;
}
loginView.hidden = false;

// Login

function showDemoButtons() {
  for (const account of settings.demo_accounts) {
    const button = createButton("person", createAvatar(account.first_name), () =>
      openWorkspace(account.email, settings.demo_password),
    );
    button.append(
      createElement(
        "span",
        "",
        createElement("strong", "", account.first_name),
        createElement("span", "quiet", ROLE_NAMES[account.role]),
      ),
    );
    document.getElementById("demo-buttons").append(button);
  }
}

function createAvatar(name) {
  const avatar = createElement("span", "avatar", initialsOf(name));
  avatar.setAttribute("aria-hidden", "true");
  return avatar;
}

loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  openWorkspace(loginForm.email.value, loginForm.password.value);
});

async function openWorkspace(email, password) {
  loginError.textContent = "";
  try {
    const login = await logIn(email, password);
    accessToken = login.access_token;
    person = { name: login.full_name, employeeId: login.employee_id, canReview: login.role !== "employee" };
    document.getElementById("logged-in-as").textContent =
      `${login.full_name}, ${ROLE_NAMES[login.role]}`;
    document.getElementById("greeting").textContent =
      `What do you need, ${login.full_name.split(" ")[0]}?`;
  } catch (error) {
    loginError.textContent = error.message;
    return;
  }
  loginForm.reset();
  loginView.hidden = true;
  workspace.hidden = false;
  openReviewsButton.hidden = !person.canReview;
  if (person.canReview) loadReviews();
  focusMessageInput();
}

document.getElementById("log-out").addEventListener("click", () => logOut());

function logOut(reason = "") {
  accessToken = null;
  person = null;
  activeRecording?.stop();
  // The next person to log in must not see, or hear, this person's answers.
  stopReadingAloud();
  for (const exchange of messages.querySelectorAll(".exchange")) exchange.remove();
  reviewList.replaceChildren();
  showConversation();
  forgetExchanges();
  closeShortcutMenu();
  messageInput.value = "";
  composerProblem.textContent = "";
  workspace.hidden = true;
  loginView.hidden = false;
  loginError.textContent = reason;
}

// Typed questions

messageForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = messageInput.value.trim();
  if (!message) return;

  messageInput.value = "";
  const answerId = readAnswerId(message);
  if (answerId) lookUpAnswer(message, answerId);
  else sendTypedQuestion(message);
});

messageInput.addEventListener("keydown", (event) => {
  const isSendKey = event.key === "Enter" && !event.shiftKey && !event.isComposing;
  if (!isSendKey) return;
  event.preventDefault();
  if (!sendButton.disabled) messageForm.requestSubmit();
});

async function sendTypedQuestion(message) {
  const exchange = addExchange({ isSpoken: false });
  exchange.showQuestion(message);
  await showReplyTo(exchange, (token) => sendMessage(message, token));
}

async function lookUpAnswer(message, answerId) {
  const exchange = addExchange({ isSpoken: false });
  exchange.showQuestion(message);
  await showResultIn(
    exchange,
    (token) => fetchAnswerTrail(answerId, token),
    (trail) => exchange.showTrail(trail),
  );
}

function showStarters() {
  const starters = settings.shortcuts.filter((shortcut) => shortcut.is_complete);
  document
    .getElementById("starters")
    .append(
      ...starters.map((shortcut) =>
        createButton("button", shortcut.message, () => useShortcut(shortcut)),
      ),
    );
}

function useShortcut(shortcut) {
  if (shortcut.is_complete && !sendButton.disabled) {
    messageInput.value = "";
    sendTypedQuestion(shortcut.message);
    return;
  }
  messageInput.value = shortcut.message;
  messageInput.focus();
}

// Spoken questions

microphoneButton.addEventListener("click", () => {
  if (activeRecording) activeRecording.stop();
  else recordQuestion();
});

async function recordQuestion() {
  const tokenAtStart = accessToken;
  stopReadingAloud();
  composerProblem.textContent = "";
  setComposerEnabled(false);
  try {
    activeRecording = await startRecording(settings.max_recording_seconds);
  } catch (error) {
    composerProblem.textContent = error.message;
    setComposerEnabled(true);
    return;
  }

  // Logged out while the browser was asking for permission.
  if (accessToken !== tokenAtStart) {
    activeRecording.stop();
    activeRecording = null;
    setComposerEnabled(true);
    return;
  }

  const exchange = addExchange({ isSpoken: true });
  drawLoudnessWhileRecording(activeRecording, exchange.showListening());
  microphoneButton.disabled = false;
  microphoneButton.classList.add("recording");
  microphoneLabel.textContent = "Stop and send";
  microphoneButton.focus();

  const recording = await activeRecording.finished;

  activeRecording = null;
  microphoneButton.classList.remove("recording");
  microphoneLabel.textContent = "Speak";
  if (accessToken !== tokenAtStart) {
    setComposerEnabled(true);
    return;
  }

  exchange.showQuestion("Working out what you said…");
  await showReplyTo(exchange, async (token) => {
    try {
      const reply = await sendRecording(recording, token);
      exchange.showQuestion(reply.heard_message);
      return reply;
    } catch (error) {
      exchange.showQuestion("Voice recording");
      throw error;
    }
  });
}

function drawLoudnessWhileRecording(recording, drawLoudness) {
  if (recording !== activeRecording) return;
  drawLoudness(recording.readLoudness());
  requestAnimationFrame(() => drawLoudnessWhileRecording(recording, drawLoudness));
}

// Reported answers

const reports = {
  findReviewer: (answerId) => fetchReviewer(answerId, accessToken),
  send: async (answerId, reason) => {
    const reviewer = await sendWrongAnswerReport(answerId, reason, accessToken);
    // HR and IT may be reporting to their own team.
    if (person.canReview) loadReviews();
    return reviewer;
  },
  confirm: (answerId, savedTest) => confirmWrongAnswerReport(answerId, savedTest, accessToken),
  dismiss: (answerId) => dismissWrongAnswerReport(answerId, accessToken),
};

openReviewsButton.addEventListener("click", () => {
  conversation.hidden = true;
  reviews.hidden = false;
  deselectTopics();
  openReviewsButton.setAttribute("aria-pressed", "true");
  loadReviews();
});

for (const topicButton of document.querySelectorAll("#topics [data-topic]")) {
  topicButton.addEventListener("click", showConversation);
}

function showConversation() {
  reviews.hidden = true;
  conversation.hidden = false;
  openReviewsButton.setAttribute("aria-pressed", "false");
}

async function loadReviews() {
  const tokenAtStart = accessToken;
  try {
    const reportsForTeam = await fetchWrongAnswerReports(tokenAtStart);
    if (accessToken !== tokenAtStart) return;
    const openCount = reportsForTeam.filter((report) => report.status === "open").length;
    openReviewsButton.querySelector(".count").textContent = openCount || "";
    reviewList.replaceChildren(...createReviewList(reports, reportsForTeam, loadReviews));
  } catch (error) {
    if (accessToken !== tokenAtStart) return;
    if (error instanceof LoginExpired) logOut(error.message);
    else reviewList.replaceChildren(createElement("p", "error", error.message));
  }
}

// Conversation

function addExchange({ isSpoken }) {
  showAllTopics();
  const exchange = createExchange(person, reports, { isSpoken });
  messages.append(exchange.element);
  fileExchange(exchange);
  scrollToExchange(exchange);
  return exchange;
}

async function showReplyTo(exchange, requestReply) {
  await showResultIn(exchange, requestReply, (reply) => {
    exchange.showReply(reply);
    fileExchange(exchange, reply);
  });
}

/** Shows that the question is being worked on, then the result or what went wrong. */
async function showResultIn(exchange, requestResult, showResult) {
  const tokenAtStart = accessToken;
  exchange.showWaiting();
  scrollToExchange(exchange);
  setComposerEnabled(false);

  try {
    const result = await requestResult(tokenAtStart);
    // Someone may have logged out, or in as another person, while the result was on its way.
    if (accessToken !== tokenAtStart) return;
    showResult(result);
  } catch (error) {
    if (accessToken !== tokenAtStart) return;
    if (error instanceof LoginExpired) {
      logOut(error.message);
      return;
    }
    const tryAgain = () => {
      // One question at a time.
      if (!sendButton.disabled) showResultIn(exchange, requestResult, showResult);
    };
    exchange.showFailure(
      error.message,
      error instanceof HelpdeskUnavailable ? tryAgain : undefined,
    );
  } finally {
    setComposerEnabled(true);
  }
  scrollToExchange(exchange);
  focusMessageInput();
}

function setComposerEnabled(isEnabled) {
  sendButton.disabled = !isEnabled;
  microphoneButton.disabled = !isEnabled;
}

/** Shows the end of the exchange, or its start when it's taller than the screen. */
function scrollToExchange(exchange) {
  if (!exchange.element.hidden) messages.scrollTop = exchange.element.offsetTop;
}

/** On a phone this would open the keyboard over the answer. */
function focusMessageInput() {
  if (matchMedia("(pointer: fine)").matches) messageInput.focus();
}
