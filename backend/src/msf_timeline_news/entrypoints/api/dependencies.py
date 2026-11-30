from datetime import date
from typing import Annotated, cast

from fastapi import Depends, Query, Request

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.application.on_this_day import OnThisDay
from msf_timeline_news.application.timeline import NewsFilters, Timeline


def get_health_use_case(request: Request) -> GetHealth:
    return cast("GetHealth", request.app.state.get_health)


def get_timeline(request: Request) -> Timeline:
    return cast("Timeline", request.app.state.timeline)


def get_on_this_day(request: Request) -> OnThisDay:
    return cast("OnThisDay", request.app.state.on_this_day)


GetHealthDep = Annotated[GetHealth, Depends(get_health_use_case)]
TimelineDep = Annotated[Timeline, Depends(get_timeline)]
OnThisDayDep = Annotated[OnThisDay, Depends(get_on_this_day)]

_Values = Annotated[list[str] | None, Query(description="Repeat to match any of the values (OR).")]


def _common_filters(
    context: _Values = None,
    tag: Annotated[
        list[str] | None, Query(description="Tag slug; repeat to match any of them (OR).")
    ] = None,
    q: Annotated[
        str | None,
        Query(
            max_length=200,
            description="Words that must all appear in the title, subtitle, summary or tags "
            "(case and accents are ignored).",
        ),
    ] = None,
    from_: Annotated[
        date | None, Query(alias="from", description="First publication day (inclusive).")
    ] = None,
    to: Annotated[date | None, Query(description="Last publication day (inclusive).")] = None,
    is_blog: Annotated[
        bool | None, Query(description="Only (true) or no (false) 'El blog solidario' posts.")
    ] = None,
) -> NewsFilters:
    return NewsFilters(
        contexts=frozenset(context or ()),
        tags=frozenset(tag or ()),
        text=q,
        published_from=from_,
        published_to=to,
        is_blog=is_blog,
    )


def _news_filters(
    common: Annotated[NewsFilters, Depends(_common_filters)], country: _Values = None
) -> NewsFilters:
    return NewsFilters(
        countries=frozenset(country or ()),
        contexts=common.contexts,
        tags=common.tags,
        text=common.text,
        published_from=common.published_from,
        published_to=common.published_to,
        is_blog=common.is_blog,
    )


# Filters of every timeline query: AND across parameters, OR within a repeated parameter.
NewsFiltersDep = Annotated[NewsFilters, Depends(_news_filters)]
# The same without ``country``, for views where the country is an axis.
NewsFiltersWithoutCountryDep = Annotated[NewsFilters, Depends(_common_filters)]
