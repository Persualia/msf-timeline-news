"""Where the advert of the paper takes its readers: the membership page, with campaign tags."""

from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from msf_timeline_news.application.on_this_day import Medium
from msf_timeline_news.domain.advert import MEMBERSHIP_URL, Advert


@dataclass(frozen=True, slots=True)
class AdvertTracking:
    """UTM tags of the advert's links. Left empty, links carry no tags at all."""

    url: str = MEMBERSHIP_URL
    source: str = ""
    medium: str = ""
    campaign: str = ""
    # Medium of the PDF edition; the web one when empty.
    pdf_medium: str = ""

    def url_for(self, advert: Advert, medium: Medium = Medium.WEB) -> str:
        """The link of ``advert``: every link of an advert is built here.

        Tags already in the base URL are kept unless overridden; ``utm_content`` names format and
        variant (``faldon-v2``), and is only added along with the configured tags.
        """
        tags = {
            "utm_source": self.source,
            "utm_medium": (self.pdf_medium if medium is Medium.PDF else "") or self.medium,
            "utm_campaign": self.campaign,
        }
        tags = {key: value for key, value in tags.items() if value}
        if not tags:
            return self.url
        tags["utm_content"] = advert.content_id
        parts = urlsplit(self.url)
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in tags]
        return urlunsplit(parts._replace(query=urlencode([*query, *tags.items()])))

    @property
    def display_url(self) -> str:
        """The address as printed on paper, for readers who cannot click: no scheme, no tags."""
        parts = urlsplit(self.url)
        return f"{parts.netloc.removeprefix('www.')}{parts.path}".rstrip("/")
