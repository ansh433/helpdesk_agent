from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, StringConstraints

from helpdesk.access_tokens import Identity
from helpdesk.answer_trails.store import read_trail
from helpdesk.answer_trails.trail import AnswerTrail
from helpdesk.chat.redaction import Redactor
from helpdesk.login.caller import Caller, create_caller_reader
from helpdesk.wrong_answer_reports import store
from helpdesk.wrong_answer_reports.report import WrongAnswerReport, create_test
from helpdesk.wrong_answer_reports.reviewer import (
    Reviewer,
    ReviewTeam,
    choose_reviewer,
    show_trail_to_reviewer,
)
from helpdesk.wrong_answer_reports.saved_test import find_objection

Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Phrase = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class NewReport(BaseModel):
    trail_id: UUID
    reason: Reason = ""


class Confirmation(BaseModel):
    """What makes a right answer, so that the question can be asked again later and checked."""

    question: Question
    must_say: Phrase = ""
    must_not_say: Phrase = ""


def create_wrong_answer_reports_router(token_signing_key: str, redactor: Redactor) -> APIRouter:
    router = APIRouter()
    read_caller = create_caller_reader(token_signing_key)

    def read_review_team(caller: Annotated[Caller, Depends(read_caller)]) -> ReviewTeam:
        if caller.identity.role == "employee":
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="Only HR and IT can review reported answers."
            )
        return caller.identity.role

    @router.get("/answer-trails/{trail_id}/reviewer")
    def get_reviewer(
        trail_id: UUID, caller: Annotated[Caller, Depends(read_caller)]
    ) -> Reviewer:
        """Who would see a report, so that the person can decide before sending it."""
        return choose_reviewer(read_own_trail(trail_id, caller.identity))

    @router.post("/wrong-answer-reports", status_code=status.HTTP_201_CREATED)
    def report_wrong_answer(
        report: NewReport, caller: Annotated[Caller, Depends(read_caller)]
    ) -> Reviewer:
        reviewer = choose_reviewer(read_own_trail(report.trail_id, caller.identity))
        reason = redactor.redact(report.reason)
        if not store.save_report_if_new(report.trail_id, reviewer.team, reason):
            raise HTTPException(
                status.HTTP_409_CONFLICT, detail="You already reported this answer."
            )
        return reviewer

    @router.get("/wrong-answer-reports")
    def list_reports(team: Annotated[ReviewTeam, Depends(read_review_team)]) -> list[WrongAnswerReport]:
        return [show_for_review(report) for report in store.read_reports_for(team)]

    @router.post("/wrong-answer-reports/{trail_id}/confirm")
    def confirm_report(
        trail_id: UUID,
        confirmation: Confirmation,
        caller: Annotated[Caller, Depends(read_caller)],
        team: Annotated[ReviewTeam, Depends(read_review_team)],
    ) -> WrongAnswerReport:
        report = read_report_of(trail_id, team)
        test = create_test(
            report.reporter_role,
            confirmation.question,
            confirmation.must_say,
            confirmation.must_not_say,
        )
        objection = find_objection(
            test,
            show_trail_to_reviewer(report.trail),
            redactor,
            store.read_employee_names_and_ids(),
        )
        if objection:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=objection)
        if not store.confirm_if_open(trail_id, caller.identity.employee_id, test):
            raise_already_reviewed()
        return show_for_review(read_report_of(trail_id, team))

    @router.post("/wrong-answer-reports/{trail_id}/dismiss")
    def dismiss_report(
        trail_id: UUID,
        caller: Annotated[Caller, Depends(read_caller)],
        team: Annotated[ReviewTeam, Depends(read_review_team)],
    ) -> WrongAnswerReport:
        read_report_of(trail_id, team)
        if not store.dismiss_if_open(trail_id, caller.identity.employee_id):
            raise_already_reviewed()
        return show_for_review(read_report_of(trail_id, team))

    return router


def read_own_trail(trail_id: UUID, reader: Identity) -> AnswerTrail:
    trail = read_trail(trail_id)
    if trail is None or trail.asked_by != reader.employee_id:
        # The same for someone else's answer, so nobody learns that it exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such answer.")
    return trail


def read_report_of(trail_id: UUID, team: ReviewTeam) -> WrongAnswerReport:
    report = store.read_report(trail_id, team)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such report.")
    return report


def raise_already_reviewed() -> None:
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Someone already reviewed this report.")


def show_for_review(report: WrongAnswerReport) -> WrongAnswerReport:
    return report.model_copy(update={"trail": show_trail_to_reviewer(report.trail)})
