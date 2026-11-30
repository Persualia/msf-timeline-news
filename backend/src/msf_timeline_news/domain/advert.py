"""The paper's only advertisement: MSF asking its readers to become members ("socios").

Every text is quoted from msf.es as it is (https://www.msf.es/que-puedo-hacer-yo/socio): this is
the single place to update them. Which advert an edition prints is decided by its date alone,
so an edition never changes; how it is drawn is up to the renderer.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from hashlib import sha256

MEMBERSHIP_URL = "https://www.msf.es/que-puedo-hacer-yo/socio"
CALL_TO_ACTION = "Hazte socio/a"


class AdvertFormat(StrEnum):
    """Advert sizes of the Spanish press, laid on the grid of the page like any story."""

    # Band across the foot of the front page, under the double rule.
    FALDON = "faldon"
    # A column of the middle row of the front page, as tall as the row.
    ROBAPAGINAS = "robapaginas"
    # Bottom half of the last inside page ("Hemeroteca").
    MEDIA_PAGINA = "media_pagina"


class Pictogram(StrEnum):
    """Drawings of the paper itself (never copied from msf.es), one per fee."""

    SERUM = "serum"
    MUAC = "muac"
    PILLS = "pills"


@dataclass(frozen=True, slots=True)
class Fee:
    """A monthly fee of the membership form, printed large beside its pictogram."""

    euros: int
    pictogram: Pictogram


@dataclass(frozen=True, slots=True)
class AdvertCopy:
    headline: str
    text: str | None = None
    # Variants that quote what a fee pays for.
    fee: Fee | None = None


_JOIN = "Hazte socio/a de Médicos Sin Fronteras"

ADVERT_COPIES: tuple[AdvertCopy, ...] = (
    AdvertCopy(
        headline=_JOIN,
        text=(
            "Hacerse socio/a de MSF es una forma de apoyo continuado que permite a nuestros "
            "equipos médicos estar presentes en contextos de crisis prolongadas y preparados "
            "para responder cuando surge una nueva emergencia."
        ),
    ),
    AdvertCopy(
        headline="El 98% de los fondos de MSF proceden de donantes privados",
        text="Lo que nos permite preservar nuestra independencia y libertad de acción.",
    ),
    AdvertCopy(
        headline="Presentes en más de 70 países",
        text="Miles de personas socias hacen posible que MSF esté presente en más de 70 países.",
    ),
    AdvertCopy(
        headline="Tu apoyo regular hace posible una respuesta médica independiente y sostenida",
        text=(
            "Puedes elegir la cuota que mejor se adapte a tu situación y modificarla o "
            "cancelarla en cualquier momento."
        ),
    ),
    # The default monthly fees of the membership form, each with what it pays for.
    AdvertCopy(
        headline="Contigo, podemos comprar suero de rehidratación para 29 personas",
        text=_JOIN,
        fee=Fee(12, Pictogram.SERUM),
    ),
    AdvertCopy(
        headline="Contigo, podemos tratar a tres niños con desnutrición aguda severa",
        text=_JOIN,
        fee=Fee(16, Pictogram.MUAC),
    ),
    AdvertCopy(
        headline=(
            "Contigo, podemos tratar con antirretrovirales durante un año a tres niños con VIH"
        ),
        text=_JOIN,
        fee=Fee(21, Pictogram.PILLS),
    ),
)


@dataclass(frozen=True, slots=True)
class Advert:
    format: AdvertFormat
    # 1-based index into ADVERT_COPIES.
    variant: int

    @property
    def copy(self) -> AdvertCopy:
        return ADVERT_COPIES[self.variant - 1]

    @property
    def content_id(self) -> str:
        """Names format and variant, e.g. ``faldon-v2``."""
        return f"{self.format}-v{self.variant}"


def choose_advert(edition_date: date, formats: tuple[AdvertFormat, ...]) -> Advert:
    """The advert of ``edition_date`` among the ``formats`` its layout has room for.

    A stable hash of the date, so that the same day always prints the same advert (Python's
    ``hash`` is salted per process) while consecutive days still look unrelated.
    """
    digest = sha256(f"msf-times-advert:{edition_date.isoformat()}".encode()).digest()
    format_draw, variant_draw = int.from_bytes(digest[:4]), int.from_bytes(digest[4:8])
    return Advert(
        format=formats[format_draw % len(formats)],
        variant=1 + variant_draw % len(ADVERT_COPIES),
    )


def next_variant(advert: Advert, advert_format: AdvertFormat) -> Advert:
    """A second advert of the same edition, in another format and with another text."""
    return Advert(format=advert_format, variant=1 + advert.variant % len(ADVERT_COPIES))
