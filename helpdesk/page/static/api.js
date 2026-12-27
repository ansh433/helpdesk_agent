// Calls to the helpdesk app. Failed calls throw an error whose message can be shown to the user.

export class LoginExpired extends Error {}

/** The helpdesk was unreachable or broke down, so sending the same question again may work. */
export class HelpdeskUnavailable extends Error {}

export async function fetchPageSettings() {
  return readJson(await send("/page-settings"));
}

export async function logIn(email, password) {
  const response = await send("/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  return readJson(response);
}

export async function sendMessage(message, accessToken) {
  const response = await send("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${accessToken}` },
    body: JSON.stringify({ message }),
  });
  return readReply(response);
}

export async function sendRecording(recording, accessToken) {
  const response = await send("/voice", {
    method: "POST",
    headers: { "Content-Type": recording.type, Authorization: `Bearer ${accessToken}` },
    body: recording,
  });
  return readReply(response);
}

export async function fetchAnswerTrail(answerId, accessToken) {
  const response = await send(`/answer-trails/${answerId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  return readReply(response);
}

export async function fetchReviewer(answerId, accessToken) {
  const response = await send(`/answer-trails/${answerId}/reviewer`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  return readReply(response);
}

export async function sendWrongAnswerReport(answerId, reason, accessToken) {
  return readReply(
    await post("/wrong-answer-reports", { trail_id: answerId, reason }, accessToken),
  );
}

export async function fetchWrongAnswerReports(accessToken) {
  const response = await send("/wrong-answer-reports", {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  return readReply(response);
}

export async function confirmWrongAnswerReport(answerId, savedTest, accessToken) {
  return readReply(
    await post(`/wrong-answer-reports/${answerId}/confirm`, savedTest, accessToken),
  );
}

export async function dismissWrongAnswerReport(answerId, accessToken) {
  return readReply(await post(`/wrong-answer-reports/${answerId}/dismiss`, {}, accessToken));
}

function post(path, body, accessToken) {
  return send(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${accessToken}` },
    body: JSON.stringify(body),
  });
}

async function send(path, options) {
  try {
    return await fetch(path, options);
  } catch {
    throw new HelpdeskUnavailable(
      "The helpdesk can't be reached. Check that it's running and try again.",
    );
  }
}

async function readReply(response) {
  if (response.status === 401) {
    throw new LoginExpired("Your login has expired. Please log in again.");
  }
  return readJson(response);
}

async function readJson(response) {
  // A crash or a proxy may answer with something other than JSON.
  const body = await response.json().catch(() => null);
  if (!response.ok || body === null) {
    const explanation = typeof body?.detail === "string" ? body.detail : null;
    const message = explanation ?? "Something went wrong. Please try again.";
    throw response.status >= 500 ? new HelpdeskUnavailable(message) : new Error(message);
  }
  return body;
}
