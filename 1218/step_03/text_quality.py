"""Conservative cleanup: keep values, tolerances and original page text intact."""
import re

CHUNK_VERSION = 3
DIAMETER = re.compile(r"[Øø⌀]\s*[+-]?\d+(?:[.,]\d+)?")


def clean_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\x00", "").replace("\u200b", "").replace("\xa0", " ")
    # Only normalize a diameter sign attached to a number; never guess O/0/phi.
    text = re.sub(r"[ø⌀](?=\s*[+-]?\d)", "Ø", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def evidence_text(text):
    # Location headings must not hide identical text in overlapping DWG tiles.
    return re.sub(r"^Drawing: [^\n]*\n", "", text).strip()


def wants_diameters(query):
    return bool(re.search(r"diameters?|직경|지름|[Øø⌀]", query, re.I))


def search_question(query):
    # Retrieval-only expansion: the user's original question stays unchanged.
    return query + " diameter Ø 직경 지름" if wants_diameters(query) else query
