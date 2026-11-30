"""Renders a sample edition of the front page without a database.

``python -m tests.sample_paper OUT.html COUNT`` writes the HTML and prints, as JSON, the sheets
of the paper, the URL of every story and the sheets with an advert. The Playwright suite turns
that HTML into a PDF to check what only a real browser can tell: links, pages and photo frames.
"""

import json
import sys
from datetime import date
from pathlib import Path

from msf_timeline_news.application.on_this_day import Edition, Paper, YearCount
from msf_timeline_news.domain.front_page import Story, plan_front_page
from msf_timeline_news.infrastructure.paper.renderer import JinjaFrontPageRenderer
from tests.fakes import make_story

EDITION_DATE = date(2026, 11, 20)
_PHOTO = "https://www.msf.es/sites/default/files/styles/wide_card_desktop/public/sample-{}.jpg"
_PLACES = ("Sudán", "Líbano", "Haití", "República Democrática del Congo", "Mediterráneo")
_TITLES = (
    "Brote de cólera en el norte",
    "La respuesta de emergencia continúa mientras miles de personas siguen sin refugio",
    "Los equipos médicos alertan del deterioro de la situación humanitaria en la región tras "
    "semanas de combates y piden acceso inmediato a la población atrapada",
)


def sample_stories(count: int) -> list[Story]:
    """Stories with every combination the layout handles: with and without photo or place."""
    return [
        make_story(
            f"sample-{index:02d}",
            2005 + index % 20,
            title=_TITLES[index % len(_TITLES)],
            subtitle="Una entradilla de ejemplo con la longitud habitual de las de msf.es. " * 2,
            summary="Un resumen distinto de la entradilla. " * 4 if index % 4 == 0 else None,
            image_url=None if index % 5 == 4 else _PHOTO.format(index),
            countries=() if index % 7 == 6 else (_PLACES[index % len(_PLACES)],),
            contexts=("Conflicto armado", "Epidemias")[: index % 3],
        )
        for index in range(count)
    ]


def main(out: Path, count: int) -> None:
    stories = sample_stories(count)
    years = sorted({story.year for story in stories})
    edition = Edition(
        date=EDITION_DATE,
        front_page=plan_front_page(stories, EDITION_DATE),
        year_counts=tuple(YearCount(y, sum(s.year == y for s in stories)) for y in years),
        archive_first_year=2004,
    )
    out.write_text(JinjaFrontPageRenderer().render(edition, paper=Paper.SEPIA), "utf-8")
    page = edition.front_page
    summary = {
        "pages": page.page_count,
        "urls": [story.url for story in stories],
        # Sheets that print an advert: the front page, and the last inside page if it has room.
        "adverts": [0, page.page_count - 1] if page.inside_advert else [0],
    }
    print(json.dumps(summary))


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]))
