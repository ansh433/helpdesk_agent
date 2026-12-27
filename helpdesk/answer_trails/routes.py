from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from helpdesk.answer_trails.store import read_trail
from helpdesk.answer_trails.trail import AnswerTrail, show_trail_to
from helpdesk.login.caller import Caller, create_caller_reader


def create_answer_trails_router(token_signing_key: str) -> APIRouter:
    router = APIRouter()
    read_caller = create_caller_reader(token_signing_key)

    @router.get("/answer-trails/{trail_id}")
    def get_answer_trail(
        trail_id: UUID, caller: Annotated[Caller, Depends(read_caller)]
    ) -> AnswerTrail:
        trail = read_trail(trail_id)
        visible_trail = show_trail_to(caller.identity, trail) if trail else None
        if visible_trail is None:
            # The same for a trail that exists, so nobody learns that it does.
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such answer.")
        return visible_trail

    return router
