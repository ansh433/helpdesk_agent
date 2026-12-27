// One question and its answer, as shown in the conversation.

import { createButton, createElement, initialsOf } from "./elements.js";
import { createQuotes, createRecordTables, nameOf } from "./evidence.js";
import { createReadAloudButton } from "./reading-aloud.js";
import { createReportPart } from "./report-form.js";
import { createAnswerIdLine, createTrailSummary } from "./trail.js";

const LOUDNESS_BARS = 7;

/** `person` is who is logged in: `name` and `employeeId`. `reports` sends "This is wrong". */
export function createExchange(person, reports, { isSpoken }) {
  const question = createMessage(initialsOf(person.name), person.name, isSpoken ? "Spoken" : "");
  const answer = createMessage("HD", "Helpdesk");
  const element = createElement("article", "exchange", question.element);
  answer.element.classList.add("from-helpdesk");

  function showAnswer(className, ...content) {
    answer.element.classList.remove("waiting", "refused", "failed");
    if (className) answer.element.classList.add(className);
    answer.body.replaceChildren(...content);
    element.append(answer.element);
  }

  return {
    element,

    showQuestion(text) {
      question.body.replaceChildren(createElement("p", "text", text));
    },

    /** Returns a function that draws how loud the voice is, from 0 to 1. */
    showListening() {
      const bars = Array.from({ length: LOUDNESS_BARS }, () => createElement("i"));
      const loudness = createElement("span", "loudness", ...bars);
      loudness.setAttribute("aria-hidden", "true");
      question.body.replaceChildren(createElement("p", "listening", "Listening", loudness));
      return (level) => loudness.style.setProperty("--level", level.toFixed(2));
    },

    showWaiting() {
      showAnswer("waiting", createElement("p", "quiet", "Looking into it…"));
    },

    showReply(reply) {
      const quotes = reply.sources.length > 0 ? createQuotes(reply.sources) : null;
      const content = [
        createAnswerText(reply, quotes),
        ...createRecordTables(reply, person.employeeId),
      ];
      if (quotes) content.push(quotes);
      if ("spoken_answer_wav_base64" in reply) content.push(createSpokenPart(reply));
      if (reply.trail_id) {
        content.push(createAnswerIdLine(reply.trail_id), createReportPart(reply.trail_id, reports));
      }
      showAnswer(reply.label === "injection" ? "refused" : "", ...content);
    },

    showTrail(trail) {
      showAnswer("", ...createTrailSummary(trail));
    },

    /** `tryAgain` is left out when the same question would fail again. */
    showFailure(explanation, tryAgain) {
      const content = [createElement("p", "", explanation)];
      if (tryAgain) content.push(createButton("button", "Try again", tryAgain));
      showAnswer("failed", ...content);
    },
  };
}

function createMessage(initials, author, tag = "") {
  const time = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const byline = createElement("p", "byline", createElement("strong", "", author));
  if (tag) byline.append(createElement("span", "tag", tag));
  byline.append(createElement("span", "quiet", time));

  const avatar = createElement("span", "avatar", initials);
  avatar.setAttribute("aria-hidden", "true");
  const body = createElement("div", "body");
  const content = createElement("div", "", byline, body);
  return { element: createElement("section", "message", avatar, content), body };
}

/** The answer's citations, such as "[Leave policy, 3.2]", become buttons that point at the quote. */
function createAnswerText(reply, quotes) {
  const citedNames = new Set(reply.sources.map(nameOf));
  const text = createElement("p", "text");
  for (const part of tidyFormatting(reply.answer).split(/(\s*\[[^[\]]+\][.,;:]?)/)) {
    const [, bracketed, punctuation] = part.match(/^\s*\[(.+)\](.?)$/) ?? [];
    const names = bracketed?.split("; ") ?? [];
    const isCitation = names.length > 0 && names.every((name) => citedNames.has(name));
    if (isCitation) {
      // The button goes after the full stop, which would otherwise float behind it.
      text.append(
        `${punctuation} `,
        ...names.map((name) =>
          createButton("citation", name, () => pointAtQuote(quotes, name)),
        ),
      );
    } else {
      text.append(part);
    }
  }
  return text;
}

/** The model sometimes writes Markdown, such as "* item" and "**bold**". */
function tidyFormatting(answer) {
  return answer.replace(/^[ \t]*[*-][ \t]+/gm, "• ").replaceAll("**", "");
}

function pointAtQuote(quotes, name) {
  quotes.open = true;
  const quote = [...quotes.children].find((child) => child.dataset.source === name);
  quote.scrollIntoView({ block: "nearest" });
  // Restarts the highlight when the same citation is pressed again.
  quote.classList.remove("pointed-at");
  void quote.offsetWidth;
  quote.classList.add("pointed-at");
}

function createSpokenPart(reply) {
  return reply.spoken_answer_wav_base64
    ? createReadAloudButton(reply.spoken_answer_wav_base64)
    : createElement("p", "quiet", "This answer couldn't be read aloud.");
}
