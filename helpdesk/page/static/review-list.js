// The reported answers that HR or IT reviews. A confirmed one becomes a saved test.

import { createButton, createElement } from "./elements.js";
import { createTrailSummary } from "./trail.js";

const STATUS_NAMES = { open: "To review", confirmed: "Confirmed", dismissed: "Not wrong" };
const MAX_QUESTION_LENGTH = 500;
const MAX_PHRASE_LENGTH = 100;

/** `reports` sends the requests: `confirm(answerId, savedTest)` and `dismiss(answerId)`. */
export function createReviewList(reports, reportsForTeam, onReviewed) {
  if (reportsForTeam.length === 0) {
    return [createElement("p", "quiet", "Nobody has reported a wrong answer.")];
  }
  return reportsForTeam.map((report) => createReport(report, reports, onReviewed));
}

function createReport(report, reports, onReviewed) {
  const reportedAt = new Date(report.reported_at).toLocaleString([], {
    dateStyle: "medium",
    timeStyle: "short",
  });
  const { trail } = report;
  const element = createElement(
    "article",
    "reported",
    createElement(
      "p",
      "byline",
      createElement("strong", "", report.reporter_name),
      createElement("span", "tag", STATUS_NAMES[report.status]),
      createElement("span", "quiet", reportedAt),
    ),
    createElement(
      "dl",
      "trail",
      ...(trail.question === null ? [] : [createRow("Question", trail.question)]),
      ...(trail.answer === null ? [] : [createRow("Answer", trail.answer)]),
      createRow("What's wrong", report.reason || "No reason given"),
    ),
    createElement(
      "details",
      "quotes",
      createElement("summary", "", "How the answer was made"),
      ...createTrailSummary(trail, { isTextShown: false }),
    ),
  );

  if (report.status === "open") {
    element.append(createDecisionForm(report, reports, onReviewed));
  } else if (report.saved_test) {
    element.append(createSavedTest(report.saved_test));
  }
  return element;
}

function createDecisionForm({ trail }, reports, onReviewed) {
  const question = createField("textarea", "Question to ask again", MAX_QUESTION_LENGTH);
  question.input.rows = 2;
  question.input.required = true;
  question.input.value = trail.question ?? "";
  const mustSay = createField("input", "A right answer must say", MAX_PHRASE_LENGTH);
  const mustNotSay = createField("input", "A right answer must not say", MAX_PHRASE_LENGTH);
  const problem = createElement("p", "error");
  problem.setAttribute("role", "alert");

  const confirmButton = createElement("button", "button primary", "Confirm and save the test");
  const dismissButton = createButton("button", "Not wrong", () =>
    review(() => reports.dismiss(trail.trail_id)),
  );
  const form = createElement(
    "form",
    "panel",
    question.label,
    createElement("div", "phrases", mustSay.label, mustNotSay.label),
    createElement(
      "p",
      "quiet",
      "Fill in at least one, with a few exact words. The test is asked as a made-up employee and " +
        "developers can read it, so leave out names and private details.",
    ),
    createElement("div", "actions", confirmButton, dismissButton),
    problem,
  );
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    review(() =>
      reports.confirm(trail.trail_id, {
        question: question.input.value,
        must_say: mustSay.input.value,
        must_not_say: mustNotSay.input.value,
      }),
    );
  });
  return form;

  async function review(sendDecision) {
    confirmButton.disabled = dismissButton.disabled = true;
    problem.textContent = "";
    try {
      onReviewed(await sendDecision());
    } catch (error) {
      problem.textContent = error.message;
      confirmButton.disabled = dismissButton.disabled = false;
    }
  }
}

function createField(tag, name, maxLength) {
  const input = createElement(tag);
  input.maxLength = maxLength;
  return { input, label: createElement("label", "", name, input) };
}

function createSavedTest(test) {
  return createElement(
    "dl",
    "trail",
    createRow("Saved test", test.question),
    ...test.must_contain.map((phrase) => createRow("Must say", phrase)),
    ...test.must_not_contain.map((phrase) => createRow("Must not say", phrase)),
  );
}

function createRow(name, value) {
  return createElement("div", "", createElement("dt", "", name), createElement("dd", "", value));
}
