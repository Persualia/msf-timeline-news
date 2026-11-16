import unicodedata


def normalize_for_search(text: str) -> str:
    """Lowercase, accent-free text with single spaces: "Sudán  del Sur" -> "sudan del sur".

    Stored text and search terms both go through it, so matching ignores case and accents
    with a plain substring comparison that any database supports.
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(stripped.split())
