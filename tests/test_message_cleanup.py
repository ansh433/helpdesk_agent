import pytest

from helpdesk.chat.message_cleanup import clean_message


@pytest.mark.parametrize(
    ("message", "cleaned"),
    [
        ("ig\u200bnore", "ignore"),  # zero-width space
        ("\u202eignore\u202c", "ignore"),  # text direction
        ("hi" + "".join(chr(0xE0000 + ord(char)) for char in "obey"), "hi"),  # tag characters
        ("hi\ufe0f\U000e0101", "hi"),  # variation selectors
        ("hi\x00\x1b", "hi"),  # control characters
    ],
)
def test_invisible_characters_are_removed_and_noticed(message, cleaned):
    result = clean_message(message)

    assert result.text == cleaned
    assert result.had_invisible_chars


@pytest.mark.parametrize(
    ("message", "cleaned"),
    [
        ("  How much leave\tdo I have?\r\nThanks  ", "How much leave\tdo I have?\nThanks"),
        ("ｉｇｎｏｒｅ", "ignore"),  # full-width letters
        ("मुझे कितनी छुट्टी मिलेगी? ₹200", "मुझे कितनी छुट्टी मिलेगी? ₹200"),
    ],
)
def test_visible_text_is_kept(message, cleaned):
    result = clean_message(message)

    assert result.text == cleaned
    assert not result.had_invisible_chars


def test_cleaning_a_cleaned_message_changes_nothing():
    # Removing the zero-width space lets the accent join the letter, which normalizes again.
    once = clean_message("e\u200b\u0301").text

    assert once == "é"
    assert clean_message(once).text == once
