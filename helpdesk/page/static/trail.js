// How an earlier answer was made, looked up by its ID.

import { createButton, createElement } from "./elements.js";
import { createQuotes } from "./evidence.js";

const CHECK_RESULTS = {
  allowed: "Allowed",
  injection: "Blocked: tried to change how the helpdesk works",
  off_topic: "Not about HR or IT",
  greeting: "Greeting",
};
const ANSWER_CHECK_RESULTS = {
  passed: "Matches the policies",
  corrected: "Corrected once, then matched the policies",
  not_confirmed: "Didn't match the policies, so the rules were quoted instead",
};
const TOOL_NAMES = {
  policies_search: "Policy search",
  leave_get_balance: "Leave record",
  assets_get_assigned: "Equipment record",
  tickets_create: "Ticket",
};

const ANSWER_ID = /^(?:look up answer\s+)?([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})$/i;

/** The ID when a message only asks to look up an answer, or null for a question. */
export function readAnswerId(message) {
  return message.match(ANSWER_ID)?.[1] ?? null;
}

export function createAnswerIdLine(answerId) {
  const copyButton = createButton("copy", "Copy", async () => {
    copyButton.textContent = await navigator.clipboard.writeText(answerId).then(
      () => "Copied",
      () => "Couldn't copy",
    );
  });
  return createElement("p", "answer-id quiet", `Answer ID ${answerId} `, copyButton);
}

/** `isTextShown` is false where the question and answer are already on the page. */
export function createTrailSummary(trail, { isTextShown = true } = {}) {
  const isTextWithheld = trail.answer === null;
  const askedAt = new Date(trail.answered_at).toLocaleString([], {
    dateStyle: "medium",
    timeStyle: "short",
  });
  const rows = [
    ["Asked", `${askedAt}, by ${trail.asked_by}`],
    ...(isTextShown && !isTextWithheld ? [["Question", trail.question]] : []),
    ["Message check", CHECK_RESULTS[trail.label]],
    ...trail.steps.map((step) => [TOOL_NAMES[step.tool] ?? step.tool, describeStep(step)]),
    ...(isTextShown && !isTextWithheld ? [["Answer", trail.answer]] : []),
    ["Answer check", ANSWER_CHECK_RESULTS[trail.answer_check] ?? "Not needed"],
    ["Citations removed", describeRemovedCitations(trail)],
    ["Private details", trail.hid_private_details ? "Hidden" : "None to hide"],
  ];
  if (!trail.is_finished && trail.answer_check !== "not_confirmed") {
    rows.push(["Finished", "No, the helpdesk gave up on this one"]);
  }

  const summary = createElement("dl", "trail");
  for (const [name, value] of rows) {
    summary.append(
      createElement("div", "", createElement("dt", "", name), createElement("dd", "", value)),
    );
  }
  const content = [summary];
  if (trail.cited_clauses.length > 0) content.push(createQuotes(trail.cited_clauses));
  if (isTextWithheld) {
    content.push(
      createElement("p", "quiet", "Only the person who asked can see the question and the answer."),
    );
  }
  return content;
}

function describeStep(step) {
  switch (step.result) {
    case "not_allowed":
      return "Not allowed to see it";
    case "nothing_found":
      return "Nothing found";
    case "error":
      return "Didn't work";
  }
  if (step.ticket_id) return `Raised ${step.ticket_id}`;
  if (step.employee_id) return `Read for ${step.employee_id}`;
  if (step.sections_found.length > 0) {
    const names = step.sections_found.map(({ document, section }) => `${document}, ${section}`);
    return names.join("\n");
  }
  return "Used";
}

function describeRemovedCitations(trail) {
  if (trail.removed_citation_count === 0) return "None";
  // HR is only told how many, because the helpdesk may have written anything in them.
  return trail.removed_citations?.join("; ") ?? String(trail.removed_citation_count);
}
