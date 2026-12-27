// Opens above the message box when someone types "/". The keyboard stays in the message box.

import { createButton, createElement } from "./elements.js";

const menu = document.getElementById("shortcut-menu");
const messageInput = document.getElementById("message");

let highlighted = 0;

export function closeShortcutMenu() {
  menu.hidden = true;
  messageInput.removeAttribute("aria-activedescendant");
}

export function connectShortcutMenu(shortcuts, useShortcut) {
  messageInput.addEventListener("input", () => {
    const typed = messageInput.value.toLowerCase();
    const matching = typed.startsWith("/")
      ? shortcuts.filter((shortcut) => shortcut.command.startsWith(typed))
      : [];
    if (matching.length === 0) {
      closeShortcutMenu();
      return;
    }
    menu.replaceChildren(
      ...matching.map((shortcut, index) => {
        const option = createButton(
          "",
          createElement("strong", "", shortcut.command),
          () => {
            closeShortcutMenu();
            useShortcut(shortcut);
          },
        );
        option.append(createElement("span", "quiet", describe(shortcut)));
        option.id = `shortcut-${index}`;
        option.tabIndex = -1;
        option.setAttribute("role", "option");
        return option;
      }),
    );
    menu.hidden = false;
    highlight(0);
  });

  messageInput.addEventListener("keydown", (event) => {
    if (menu.hidden || event.isComposing) return;
    const actions = {
      ArrowDown: () => highlight(highlighted + 1),
      ArrowUp: () => highlight(highlighted - 1),
      Enter: () => menu.children[highlighted].click(),
      Escape: closeShortcutMenu,
    };
    const action = actions[event.key];
    if (!action) return;
    event.preventDefault();
    // Enter must not also send the "/" as a question.
    event.stopImmediatePropagation();
    action();
  });

  // Pressing an option would otherwise take the keyboard away from the message box.
  menu.addEventListener("pointerdown", (event) => event.preventDefault());
  messageInput.addEventListener("blur", closeShortcutMenu);
}

function describe({ message, is_complete: isComplete }) {
  return isComplete ? message : `${message.trim()}…`;
}

function highlight(index) {
  highlighted = (index + menu.children.length) % menu.children.length;
  for (const [position, option] of [...menu.children].entries()) {
    option.setAttribute("aria-selected", String(position === highlighted));
  }
  messageInput.setAttribute("aria-activedescendant", menu.children[highlighted].id);
}
