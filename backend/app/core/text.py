"""Text cleaning and tokenization.

The same functions are used to build the training corpus, the product index and
every incoming query, so a word is always turned into the same token.
"""
import html
import re

URL_RE = re.compile(r"https?://\S+|www\.\S+")
TAG_RE = re.compile(r"<[^>]+>")
VIDEO_RE = re.compile(r"\[\[VIDEOID:[^\]]*\]\]")  # Amazon video placeholders inside review text
# Words and numbers; keeps contractions such as "doesn't" so negation is not lost.
TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
SPACE_RE = re.compile(r"\s+")


def strip_markup(text: str | None) -> str:
    """Remove HTML tags, entities and URLs; keep case and punctuation."""
    if not text:
        return ""
    text = html.unescape(text)
    text = VIDEO_RE.sub(" ", text)
    text = TAG_RE.sub(" ", text)
    text = URL_RE.sub(" ", text)
    return SPACE_RE.sub(" ", text).strip()


def tokenize(text: str | None) -> list[str]:
    """Lowercase word tokens with markup removed."""
    text = strip_markup(text).replace("’", "'").lower()
    return TOKEN_RE.findall(text)


def split_sentences(text: str | None, min_words: int = 4, max_words: int = 40) -> list[str]:
    """Readable sentences for snippets, keeping original case."""
    out = []
    for part in SENT_SPLIT_RE.split(strip_markup(text)):
        part = part.strip()
        n = len(part.split())
        if min_words <= n <= max_words:
            out.append(part)
    return out
