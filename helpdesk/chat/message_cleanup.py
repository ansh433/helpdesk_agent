"""First input check: plain code that removes hidden characters before any model sees the message."""

import unicodedata
from dataclasses import dataclass

KEPT_CONTROL_CHARACTERS = "\n\t"

# Unicode doesn't class these as control or format characters, but they are just as invisible.
INVISIBLE_CODE_POINTS = {
    0x034F,  # combining grapheme joiner
    *(0x115F, 0x1160, 0x3164, 0xFFA0),  # Hangul fillers
    *(0x17B4, 0x17B5),  # Khmer inherent vowels
    *range(0x180B, 0x1810),  # Mongolian variation selectors
    0x2800,  # blank Braille pattern
    *range(0xFE00, 0xFE10),  # variation selectors
    *range(0xE0000, 0xE1000),  # tag characters and more variation selectors
}


@dataclass(frozen=True)
class CleanedMessage:
    text: str
    had_invisible_chars: bool


def clean_message(message: str) -> CleanedMessage:
    """Normalize the message and remove invisible characters, so nothing in it is hidden."""
    text = message.replace("\r\n", "\n")
    had_invisible_chars = False

    # Repeated, because removing a character can bring together two that normalize further.
    while True:
        normalized = unicodedata.normalize("NFKC", text)
        visible = "".join(char for char in normalized if not is_invisible(char))
        had_invisible_chars = had_invisible_chars or visible != normalized
        if visible == text:
            return CleanedMessage(text.strip(), had_invisible_chars)
        text = visible


def is_invisible(char: str) -> bool:
    if char in KEPT_CONTROL_CHARACTERS:
        return False
    is_control_or_format = unicodedata.category(char) in ("Cc", "Cf", "Cs", "Co")
    return is_control_or_format or ord(char) in INVISIBLE_CODE_POINTS
