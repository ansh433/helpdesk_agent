// The list on the left: shows only the answers that used the policies, leave records and so on.

const topicButtons = [...document.querySelectorAll("#topics [data-topic]")];
const topicTitle = document.getElementById("topic-title");
const emptyTopic = document.getElementById("empty-topic");
const introduction = document.getElementById("introduction");

const ALL = "all";
let shownTopic = ALL;
// Each exchange on the page, with its topics. One answer can use a rule and a record.
const topicsOfExchange = new Map();

for (const button of topicButtons) {
  button.addEventListener("click", () => showTopic(button.dataset.topic));
}

export function showAllTopics() {
  showTopic(ALL);
}

/** Without a reply, the exchange is only listed under all questions. */
export function fileExchange(exchange, reply = null) {
  topicsOfExchange.set(exchange.element, new Set([ALL, ...(reply ? topicsOf(reply) : [])]));
  showTopic(shownTopic);
}

/** While something other than the conversation is shown. */
export function deselectTopics() {
  for (const button of topicButtons) button.setAttribute("aria-pressed", "false");
}

export function forgetExchanges() {
  topicsOfExchange.clear();
  showTopic(ALL);
}

function topicsOf(reply) {
  const evidence = {
    policies: reply.sources,
    leave: reply.leave,
    equipment: reply.equipment,
    tickets: reply.created_tickets,
  };
  return Object.keys(evidence).filter((topic) => evidence[topic].length > 0);
}

function showTopic(topic) {
  shownTopic = topic;
  for (const [element, topics] of topicsOfExchange) element.hidden = !topics.has(topic);

  for (const button of topicButtons) {
    const count = countExchanges(button.dataset.topic);
    button.querySelector(".count").textContent = count || "";
    button.setAttribute("aria-pressed", String(button.dataset.topic === topic));
    if (button.dataset.topic === topic) topicTitle.textContent = button.dataset.title;
  }
  introduction.hidden = topic !== ALL || topicsOfExchange.size > 0;
  emptyTopic.hidden = topic === ALL || countExchanges(topic) > 0;
}

function countExchanges(topic) {
  return [...topicsOfExchange.values()].filter((topics) => topics.has(topic)).length;
}
