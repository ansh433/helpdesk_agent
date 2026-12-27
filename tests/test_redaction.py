import pytest

from helpdesk.chat.redaction import create_redactor

redactor = create_redactor("hr@example.com, IT@example.com")


@pytest.mark.parametrize(
    ("text", "redacted"),
    [
        ("Write to priya.nair+x@example.com.", "Write to [EMAIL]."),
        ("Call +91 90000 00301.", "Call [PHONE]."),
        ("Call +91-90000-00301 now", "Call [PHONE] now"),
        ("Call +91\u00a090000\u201100301", "Call [PHONE]"),
        ("Call 9000000301", "Call [PHONE]"),
        ("Call 900 000 0301", "Call [PHONE]"),
        ("Call (+91) 90000 00301", "Call ([PHONE]"),
        ("Call 022-2345-6789", "Call [PHONE]"),
        ("Call +1 (415) 555-0132", "Call [PHONE]"),
        ("PAN ZZZZZ0102Z", "PAN [GOVERNMENT ID]"),
        ("pan zzzzz 0102 z", "pan [GOVERNMENT ID]"),
        ("Aadhaar 1234 5678 9012", "Aadhaar [GOVERNMENT ID]"),
        ("Aadhaar 1234-5678-9012", "Aadhaar [GOVERNMENT ID]"),
        ("Card 4111 1111 1111 1111", "Card [CARD]"),
        ("Card 4111111111111111", "Card [CARD]"),
        ("Card 3782 822463 10005", "Card [CARD]"),
        ("Account 001234567890123", "Account [ACCOUNT NUMBER]"),
        ("+9/1/9/0/0/0/0/0/0/0/3/0/1", "[PHONE]"),
        ("+9/1/ /9/0/0/0/0/ /0/0/3/0/1 is it", "[PHONE] is it"),
        ("9, 0, 0, 0, 0, 0, 0, 3, 0, 1.", "[PHONE]."),
        ("plus nine one, nine zero zero zero zero, zero zero three zero one", "[PHONE]"),
        ("Call nine double zero double zero zero zero three zero one", "Call [PHONE]"),
        ("Call 90000/00301", "Call [PHONE]"),
        ("Call **90000** **00301**", "Call **[PHONE]**"),
    ],
)
def test_private_details_are_hidden(text, redacted):
    assert redactor.redact(text) == redacted


@pytest.mark.parametrize(
    "text",
    [
        "Priya Nair (E102) has 11.5 annual days left: 18 entitled, 6.5 used.",
        "| annual | 18 | 6.5 | 11.5 |\n| casual | 6 | 1 | 5 |",
        "ThinkPad T14, A001, serial number SN-TEST-001",
        "Your ticket number is T1001.",
        "Write to hr@example.com or it@example.com.",
        "Meals up to ₹1,000 per day and hotels up to ₹5,000 per night, within 30 days.",
        "Leave from 2026-12-24 to 2026-12-31, or 24/12/2026 to 31/12/2026.",
        "Be available from 11:00 to 16:00 [Work from home policy, 3.1].",
        "Leave year 2026 to 2027",
        "Clauses 1, 2, 3, 4, 5, 6, 7, 8 and 9 apply.",
        "On 3, 4, 5, 6, 7, 8, 9, 10, 11 and 12 May.",
        "One laptop, one monitor and two chargers.",
        "Between ₹75000 and ₹80000, or 75000, 80000.",
        "| 75000 | 80000 |",
    ],
)
def test_ordinary_details_are_kept(text):
    assert redactor.redact(text) == text
