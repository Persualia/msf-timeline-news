from pathlib import Path


class DirectoryPageArchive:
    """Pages saved as ``<directory>/<slug>.html``; the URL of each one is ``base_url + slug``."""

    def __init__(self, directory: Path, *, base_url: str = "https://www.msf.es/noticia/") -> None:
        self._directory = directory
        self._base_url = base_url

    def urls(self) -> list[str]:
        return sorted(self._base_url + path.stem for path in self._directory.glob("*.html"))

    def read(self, url: str) -> str:
        slug = url.removeprefix(self._base_url)
        return (self._directory / f"{slug}.html").read_text(encoding="utf-8")
