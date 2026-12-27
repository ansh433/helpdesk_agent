"""Which team reviews a reported answer, so that a report never shows records that team may not see."""

from dataclasses import dataclass
from typing import Literal, get_args

from helpdesk.access_tokens import Identity
from helpdesk.answer_trails.trail import AnswerTrail, show_trail_to
from helpdesk.mcp_server.access import ROLE_THAT_SEES_EVERYONES
from helpdesk.mcp_server.equipment import assets_get_assigned
from helpdesk.mcp_server.leave import leave_get_balance

ReviewTeam = Literal["hr", "it"]
BOTH_TEAMS = set(get_args(ReviewTeam))

# Whose review an answer may get after using a tool. A tool that isn't listed counts as private.
TEAMS_THAT_MAY_READ: dict[str, set[str]] = {
    "policies_search": BOTH_TEAMS,
    "tickets_create": BOTH_TEAMS,
    leave_get_balance.__name__: {ROLE_THAT_SEES_EVERYONES["leave"]},
    assets_get_assigned.__name__: {ROLE_THAT_SEES_EVERYONES["equipment"]},
}


@dataclass(frozen=True)
class Reviewer:
    team: ReviewTeam
    # False when no team may read every record behind the answer, such as leave and equipment in one.
    can_read_text: bool


def choose_reviewer(trail: AnswerTrail) -> Reviewer:
    teams = BOTH_TEAMS.intersection(
        *(TEAMS_THAT_MAY_READ.get(step.tool, set()) for step in trail.steps)
    )
    if not teams:
        # HR may already see how any answer was made, without its text.
        return Reviewer("hr", can_read_text=False)
    if trail.department in teams:
        return Reviewer(trail.department, can_read_text=True)
    return Reviewer("it" if teams == {"it"} else "hr", can_read_text=True)


def show_trail_to_reviewer(trail: AnswerTrail) -> AnswerTrail:
    """The reporter agreed to share the question and answer with the team that reviews it."""
    if choose_reviewer(trail).can_read_text:
        return trail
    return show_trail_to(Identity(employee_id="", role="hr"), trail)
