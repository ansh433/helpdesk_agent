// What an answer is based on, as the tools returned it: records, tickets and quoted clauses.

import { createElement } from "./elements.js";

const DEPARTMENT_NAMES = { hr: "HR", it: "IT" };

// More quotes than this would push the next question far down, so they start folded.
const MAX_QUOTES_SHOWN_AT_ONCE = 3;

export function createRecordTables(reply, ownEmployeeId) {
  const captionFor = ({ employee_id, name }) =>
    employee_id === ownEmployeeId ? "" : `${name}, ${employee_id}`;
  return [
    ...reply.leave.map((record) =>
      createTable(
        ["Leave", "Allowed", "Used", "Left"],
        record.balances.map((balance) => [
          capitalize(balance.leave_type),
          balance.entitled_days,
          balance.used_days,
          balance.days_left,
        ]),
        { caption: captionFor(record), className: "figures" },
      ),
    ),
    ...reply.equipment
      .filter((record) => record.assets.length > 0)
      .map((record) =>
        createTable(
          ["Item", "Number", "Serial"],
          record.assets.map((asset) => [
            `${asset.model} (${asset.asset_type})`,
            asset.asset_id,
            asset.serial_number,
          ]),
          { caption: captionFor(record) },
        ),
      ),
    ...reply.created_tickets.map(createTicketSummary),
  ];
}

function createTicketSummary(ticket) {
  const summary = createElement("dl", "ticket");
  const details = {
    Ticket: ticket.ticket_id,
    With: DEPARTMENT_NAMES[ticket.department],
    Title: ticket.title,
    Status: capitalize(ticket.status),
  };
  for (const [name, value] of Object.entries(details)) {
    summary.append(
      createElement("div", "", createElement("dt", "", name), createElement("dd", "", value)),
    );
  }
  return summary;
}

export function createQuotes(sources) {
  const quotes = createElement(
    "details",
    "quotes",
    createElement("summary", "", sources.length === 1 ? "1 source" : `${sources.length} sources`),
  );
  quotes.open = sources.length <= MAX_QUOTES_SHOWN_AT_ONCE;
  for (const source of sources) {
    const quote = createElement(
      "blockquote",
      "",
      ...createClauseBlocks(source.text),
      createElement("footer", "", nameOf(source)),
    );
    quote.dataset.source = nameOf(source);
    quotes.append(quote);
  }
  return quotes;
}

export function nameOf(source) {
  return `${source.document}, ${source.clause}`;
}

/** Clauses are Markdown, but only use paragraphs and tables. */
function createClauseBlocks(text) {
  return text.split(/\n{2,}/).map((block) => {
    if (!block.startsWith("|")) return createElement("p", "", block);
    const [headings, , ...rows] = block.split("\n").map((line) =>
      line
        .split("|")
        .slice(1, -1)
        .map((cell) => cell.trim()),
    );
    return createTable(headings, rows);
  });
}

function createTable(headings, rows, { caption = "", className = "" } = {}) {
  const table = createElement("table", className);
  if (caption) table.append(createElement("caption", "", caption));
  const headingCells = headings.map((heading) => {
    const cell = createElement("th", "", heading);
    cell.scope = "col";
    return cell;
  });
  table.append(
    createElement("thead", "", createElement("tr", "", ...headingCells)),
    createElement(
      "tbody",
      "",
      ...rows.map((row) =>
        createElement("tr", "", ...row.map((value) => createElement("td", "", String(value)))),
      ),
    ),
  );
  return table;
}

function capitalize(word) {
  return word.charAt(0).toUpperCase() + word.slice(1);
}
