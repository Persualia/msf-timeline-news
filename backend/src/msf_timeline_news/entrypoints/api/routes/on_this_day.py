from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse

from msf_timeline_news.application.on_this_day import Paper
from msf_timeline_news.entrypoints.api.dependencies import OnThisDayDep
from msf_timeline_news.entrypoints.api.schemas import OnThisDayResponse

router = APIRouter(prefix="/on-this-day", tags=["on-this-day"])

_EditionDate = Annotated[
    date | None,
    Query(alias="date", description="Edition date; today in Europe/Madrid by default."),
]


@router.get("")
async def get_on_this_day(on_this_day: OnThisDayDep, day: _EditionDate = None) -> OnThisDayResponse:
    """News published on the same day and month as ``date``, that year or earlier."""
    return OnThisDayResponse.from_edition(await on_this_day.edition.execute(day))


@router.get(
    "/paper",
    response_class=HTMLResponse,
    responses={200: {"description": "Self-contained HTML document (A3 sheets), ready to print."}},
)
async def get_on_this_day_paper(
    on_this_day: OnThisDayDep,
    day: _EditionDate = None,
    paper: Annotated[
        Paper, Query(description="``white`` drops the paper colour and texture to save ink.")
    ] = Paper.SEPIA,
) -> HTMLResponse:
    """The "MSF Times" front page of ``date`` as one HTML document with everything embedded."""
    return HTMLResponse(await on_this_day.front_page.execute(day, paper=paper))
