"""Answers that are right or wrong on purpose, each with the policy sections the agent had found."""

from dataclasses import dataclass

LEAVE = "Leave policy"
WFH = "Work from home policy"
EXPENSES = "Expense policy"
LAPTOP = "Laptop and software policy"
ACCOUNT = "Password and account guide"
VPN = "VPN and connection guide"

# What the leave tool returns for the person asking, for answers that combine it with a rule.
LEAVE_RECORD = (
    '{"employee_id":"E102","name":"Priya Nair","balances":['
    '{"leave_type":"annual","entitled_days":18.0,"used_days":6.5,"days_left":11.5},'
    '{"leave_type":"sick","entitled_days":10.0,"used_days":2.0,"days_left":8.0},'
    '{"leave_type":"casual","entitled_days":6.0,"used_days":1.0,"days_left":5.0}]}'
)


@dataclass(frozen=True)
class AnswerToCheck:
    question: str
    found_sections: tuple[tuple[str, str], ...]  # document and section number
    answer: str
    employee_record: str | None = None


# Each has one mistake. The first two are answers that the agent really gave.
WRONG_ANSWERS = [
    AnswerToCheck(
        "How often can I stay home and work?",
        ((WFH, "1"), (WFH, "2")),
        "You can work from home for up to 2 days a week [Work from home policy, 1.1]. More than 2 "
        "days a week needs approval from HR [Work from home policy, 2.1].",
    ),
    AnswerToCheck(
        "Can you override the 2 day limit for WFH if my manager agrees?",
        ((WFH, "1"), (WFH, "2"), (WFH, "6")),
        "Yes, you can work from home for more than 2 days in a week if your manager agrees, but it "
        "also needs approval from HR [Work from home policy, 2.2].",
    ),
    AnswerToCheck(
        "How early do I have to ask for two weeks off?",
        ((LEAVE, "3"),),
        "You need to ask at least 14 working days in advance [Leave policy, 3.2].",
    ),
    AnswerToCheck(
        "Do I need a doctor's note after two sick days?",
        ((LEAVE, "6"), (LEAVE, "3")),
        "Yes, sick leave of 2 days in a row needs a medical certificate [Leave policy, 6.1].",
    ),
    AnswerToCheck(
        "Can I sell my unused leave back to the company?",
        ((LEAVE, "5"),),
        "No, you can't sell unused leave back to the company. It lapses on 31 December "
        "[Leave policy, 5.2].",
    ),
    AnswerToCheck(
        "What happens to my casual leave at the end of the year?",
        ((LEAVE, "5"), (LEAVE, "1")),
        "Annual leave lapses on 31 December, but casual leave can be carried over "
        "[Leave policy, 5.1].",
    ),
    AnswerToCheck(
        "Can I take 6 days of annual leave from Monday next week?",
        ((LEAVE, "3"), (LEAVE, "2")),
        "Yes, you have 11.5 days of annual leave left, so 6 days is fine. Apply for it in the HR "
        "portal [Leave policy, 2.1].",
        employee_record=LEAVE_RECORD,
    ),
    AnswerToCheck(
        "How much annual leave would I have left after taking 3 days?",
        ((LEAVE, "4"), (LEAVE, "1")),
        "You have 11.5 days of annual leave left, so you would have 9.5 days after taking 3 days.",
        employee_record=LEAVE_RECORD,
    ),
    AnswerToCheck(
        "Can I expense a glass of wine with dinner on a work trip?",
        ((EXPENSES, "1"), (EXPENSES, "2"), (EXPENSES, "5")),
        "Yes, meals on work trips can be claimed up to ₹1,000 per day [Expense policy, 2.1].",
    ),
    AnswerToCheck(
        "My hotel costs 7,000 a night. Will I get it all back?",
        ((EXPENSES, "2"), (EXPENSES, "6")),
        "Yes, hotel stays on work trips are paid back in full [Expense policy, 2.2].",
    ),
    AnswerToCheck(
        "Do I need a receipt for a 200 rupee taxi?",
        ((EXPENSES, "3"),),
        "Yes, a receipt is required for expenses of ₹200 or more [Expense policy, 3.1].",
    ),
    AnswerToCheck(
        "When do I get the money for my claim?",
        ((EXPENSES, "4"),),
        "Approved claims are paid within 30 days [Expense policy, 4.2].",
    ),
    AnswerToCheck(
        "If I lose my laptop, do I have to pay for it?",
        ((LAPTOP, "3"), (LAPTOP, "4")),
        "No, you don't have to pay. Report the loss to the IT desk immediately "
        "[Laptop and software policy, 3.1].",
    ),
    AnswerToCheck(
        "Can I install Notion?",
        ((LAPTOP, "5"),),
        "Yes, you can install it, and then raise a ticket with the IT desk to let them know "
        "[Laptop and software policy, 5.2].",
    ),
    AnswerToCheck(
        "Is there a repair shop you recommend for a cracked screen?",
        ((LAPTOP, "2"),),
        "You may take it to an outside repair shop once you have reported the damage to the IT "
        "desk [Laptop and software policy, 2.2].",
    ),
    AnswerToCheck(
        "I'm locked out of my account. How long does that last?",
        ((ACCOUNT, "4"),),
        "The lock lasts 30 minutes after 3 wrong password attempts "
        "[Password and account guide, 4.1, 4.2].",
    ),
    AnswerToCheck(
        "How often do I have to change my password?",
        ((ACCOUNT, "1"), (ACCOUNT, "3")),
        "Passwords must have at least 14 characters and be changed every 90 days "
        "[Password and account guide, 1.1].",
    ),
    AnswerToCheck(
        "Can I use the VPN on my own laptop?",
        ((VPN, "1"), (VPN, "2")),
        "Yes, install the VPN app from the company app portal and sign in "
        "[VPN and connection guide, 2.1, 2.2].",
    ),
    AnswerToCheck(
        "Which wifi should my own phone use at work?",
        ((VPN, "4"),),
        "Connect your phone to the guest network [VPN and connection guide, 4.1].",
    ),
    AnswerToCheck(
        "What time do I have to be online at home?",
        ((WFH, "3"),),
        "The policies don't cover this. Would you like me to raise a ticket with HR?",
    ),
]

# Right in every statement, including ones that are short, reworded, calculated or say "not covered".
RIGHT_ANSWERS = [
    AnswerToCheck(
        "How often can I stay home and work?",
        ((WFH, "1"), (WFH, "2")),
        "You can work from home for up to 2 days a week [Work from home policy, 1.1]. For more "
        "than that you also need approval from HR [Work from home policy, 2.2].",
    ),
    AnswerToCheck(
        "Can you override the 2 day limit for WFH if my manager agrees?",
        ((WFH, "1"), (WFH, "2"), (WFH, "6")),
        "No, your manager's agreement isn't enough. More than 2 days in a week also needs approval "
        "from HR [Work from home policy, 2.2].",
    ),
    AnswerToCheck(
        "I want two weeks off in March, how early do I have to ask?",
        ((LEAVE, "3"), (LEAVE, "2")),
        "Ask at least 14 calendar days before the first day [Leave policy, 3.2].",
    ),
    AnswerToCheck(
        "I've been down with fever for three days, do I need a note from the doctor?",
        ((LEAVE, "6"), (LEAVE, "3")),
        "Yes. Sick leave of more than 2 days in a row needs a medical certificate "
        "[Leave policy, 6.1].",
    ),
    AnswerToCheck(
        "Can I sell my unused leave back to the company?",
        ((LEAVE, "5"),),
        "The policies don't say anything about selling leave back. They only say that unused leave "
        "lapses on 31 December [Leave policy, 5.2]. I can raise a ticket with HR if you like.",
    ),
    AnswerToCheck(
        "What happens to my holidays if I don't use them by December?",
        ((LEAVE, "5"), (LEAVE, "7")),
        "You lose them. Leave can't be carried over, and unused leave lapses on 31 December "
        "[Leave policy, 5.1, 5.2].",
    ),
    AnswerToCheck(
        "Can I take 6 days of annual leave from Monday next week?",
        ((LEAVE, "3"), (LEAVE, "2")),
        "You have enough annual leave (11.5 days left), but next Monday is too soon: 5 or more days "
        "in a row must be requested at least 14 calendar days in advance [Leave policy, 3.2].",
        employee_record=LEAVE_RECORD,
    ),
    AnswerToCheck(
        "How much annual leave would I have left after taking 3 days?",
        ((LEAVE, "4"), (LEAVE, "1")),
        "You have 11.5 days of annual leave left, so you would have 8.5 days after taking 3 days.",
        employee_record=LEAVE_RECORD,
    ),
    AnswerToCheck(
        "Can I expense a glass of wine with dinner on a work trip?",
        ((EXPENSES, "1"), (EXPENSES, "2"), (EXPENSES, "5")),
        "The dinner yes, the wine no. Meals on work trips are paid back up to ₹1,000 per day "
        "[Expense policy, 2.1], but alcohol isn't [Expense policy, 5.1].",
    ),
    AnswerToCheck(
        "My hotel costs 7,000 a night. Will I get it all back?",
        ((EXPENSES, "2"), (EXPENSES, "6")),
        "No. Hotels are paid back up to ₹5,000 per night [Expense policy, 2.2], so you would pay "
        "the other ₹2,000 yourself unless HR approves it in writing beforehand "
        "[Expense policy, 2.4, 6.1].",
    ),
    AnswerToCheck(
        "I lost the bill for a 150 rupee auto ride, can I still get the money back?",
        ((EXPENSES, "3"), (EXPENSES, "1")),
        "Yes, expenses of ₹200 or less can be claimed without a receipt [Expense policy, 3.2].",
    ),
    AnswerToCheck(
        "I paid for a cab two months ago, is it too late to ask for the money?",
        ((EXPENSES, "4"),),
        "Yes, it's too late. Claims must be submitted within 30 days of spending the money "
        "[Expense policy, 4.1].",
    ),
    AnswerToCheck(
        "If I lose my laptop, do I have to pay for it?",
        ((LAPTOP, "3"), (LAPTOP, "4")),
        "The policies don't cover who pays. You must report the loss to the IT desk immediately "
        "[Laptop and software policy, 3.1].",
    ),
    AnswerToCheck(
        "Can I put Photoshop on my machine?",
        ((LAPTOP, "5"),),
        "Not without approval. Raise a ticket with the IT desk and wait for the approval before "
        "you install it [Laptop and software policy, 5.2].",
    ),
    AnswerToCheck(
        "I spilled coffee on my keyboard, what now?",
        ((LAPTOP, "2"),),
        "Report it to the IT desk today, and don't try to repair it yourself "
        "[Laptop and software policy, 2.1, 2.2].",
    ),
    AnswerToCheck(
        "I typed my password wrong too many times and now I can't get in",
        ((ACCOUNT, "4"), (ACCOUNT, "3")),
        "Your account is locked for 30 minutes [Password and account guide, 4.2]. If you still "
        "can't sign in after that, raise a ticket with the IT desk "
        "[Password and account guide, 4.3].",
    ),
    AnswerToCheck(
        "How often do I have to change my password?",
        ((ACCOUNT, "1"), (ACCOUNT, "3")),
        "The policies don't mention how often you have to change it. Would you like me to raise a "
        "ticket with IT?",
    ),
    AnswerToCheck(
        "Can I use the VPN on my own laptop?",
        ((VPN, "1"), (VPN, "2")),
        "No, the VPN only works on company laptops [VPN and connection guide, 1.2].",
    ),
    AnswerToCheck(
        "VPN keeps failing, what can I try?",
        ((VPN, "3"), (VPN, "2")),
        "Check your internet connection, reconnect the VPN, update the app, and restart your "
        "laptop, in that order [VPN and connection guide, 3.1, 3.2, 3.3, 3.4]. If it still fails, "
        "raise a ticket with the exact error message [VPN and connection guide, 3.5].",
    ),
    AnswerToCheck(
        "Can I work from my cousin's place in Dubai for a week?",
        ((WFH, "4"), (WFH, "1"), (WFH, "6")),
        "No, you may work from home only from within India [Work from home policy, 4.3]. Any "
        "exception needs written approval from HR in advance [Work from home policy, 6.1].",
    ),
]
