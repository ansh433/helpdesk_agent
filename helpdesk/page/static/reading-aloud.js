// Reads one answer aloud at a time.

import { createButton, createElement } from "./elements.js";

let currentPlayer = null;

export function stopReadingAloud() {
  currentPlayer?.pause();
  currentPlayer = null;
}

/** A button that starts and stops the reading. It starts by itself if the browser allows it. */
export function createReadAloudButton(wavBase64) {
  const player = new Audio(`data:audio/wav;base64,${wavBase64}`);
  const label = createElement("span", "", "Read aloud");
  const button = createButton("button", label, () => {
    if (player.paused) startReading();
    else stopReadingAloud();
  });

  function startReading() {
    stopReadingAloud();
    currentPlayer = player;
    player.currentTime = 0;
    // Some browsers block sound that starts by itself. Pressing the button still works.
    player.play().catch(() => {});
  }

  player.addEventListener("play", () => (label.textContent = "Stop reading"));
  // Also fires when the reading reaches the end.
  player.addEventListener("pause", () => (label.textContent = "Read aloud"));

  startReading();
  return button;
}
