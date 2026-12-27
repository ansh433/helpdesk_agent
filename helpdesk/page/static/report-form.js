// "This is wrong" under an answer: says who will see the report, then sends it.

import { createButton, createElement } from "./elements.js";

const MAX_REASON_LENGTH = 500;
const TEAM_NAMES = { hr: "HR", it: "IT" };

/** `reports` sends the requests: `findReviewer(answerId)` and `send(answerId, reason)`. */
export function createReportPart(answerId, reports) {
  const problem = createElement("p", "error");
  problem.setAttribute("role", "alert");
  const openButton = createButton("copy", "This is wrong", openForm);
  const part = createElement("div", "report", openButton, problem);
  return part;

  async function openForm() {
    openButton.disabled = true;
    problem.textContent = "";
    try {
      const form = createForm(await reports.findReviewer(answerId));
      part.replaceChildren(form, problem);
      form.elements.reason.focus();
    } catch (error) {
      problem.textContent = error.message;
    }
    openButton.disabled = false;
  }

  function createForm(reviewer) {
    const reason = createElement("textarea");
    reason.name = "reason";
    reason.rows = 2;
    reason.maxLength = MAX_REASON_LENGTH;
    const sendButton = createElement("button", "button primary", "Send report");
    const cancelButton = createButton("button", "Cancel", () => {
      part.replaceChildren(openButton, problem);
      problem.textContent = "";
      openButton.focus();
    });

    const form = createElement(
      "form",
      "panel",
      createElement("label", "", "What's wrong with it? (optional)", reason),
      createElement("p", "quiet", describeWhatIsShared(reviewer)),
      createElement("div", "actions", sendButton, cancelButton),
    );
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      sendButton.disabled = true;
      problem.textContent = "";
      try {
        const { team } = await reports.send(answerId, reason.value);
        const thanks = createElement("p", "quiet", `Reported to ${TEAM_NAMES[team]}. Thank you.`);
        thanks.setAttribute("role", "status");
        part.replaceChildren(thanks);
      } catch (error) {
        problem.textContent = error.message;
        sendButton.disabled = false;
      }
    });
    return form;
  }
}

function describeWhatIsShared({ team, can_read_text: canReadText }) {
  const teamName = TEAM_NAMES[team];
  return canReadText
    ? `${teamName} will see your question, this answer and how it was made.`
    : `${teamName} will see your reason and how the answer was made. They won't see the question ` +
        "or the answer, because no single team may see every record in it.";
}
