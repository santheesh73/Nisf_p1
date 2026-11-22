"""Word lists for the heuristic scorers. Stored as stems so inflections match."""

from app.utils.stemmer import stem


def _stems(*words: str) -> frozenset[str]:
    return frozenset(stem(word) for word in words)


POWER_STEMS = _stems(
    "capture", "discover", "finish", "faster", "productivity", "sharp", "sharper", "smooth", "smoother",
    "start", "build", "boost", "upgrade", "win", "unlock", "turn", "grow", "save", "simplify", "launch",
    "create", "transform", "master", "effortless", "instant", "proven",
)  # fmt: skip
CTA_STEMS = _stems(
    "click", "explore", "tap", "today", "upgrade", "start", "try", "discover", "learn", "join", "get",
    "build", "shop", "book", "download", "subscribe", "claim", "see", "buy", "order", "sign",
)  # fmt: skip
JARGON_STEMS = _stems("synergy", "leverage", "disruptive", "paradigm", "holistic", "scalable", "ideate", "robust")
CLICHE_PATTERNS = (
    r"\bgame[\s-]?chang(?:er|ing)\b",
    r"\bbest[\s-]in[\s-]class\b",
    r"\bnext[\s-]level\b",
    r"\bcutting[\s-]edge\b",
    r"\bworld[\s-]class\b",
    r"\bthink outside the box\b",
    r"\bsynerg(?:y|ies)\b",
)
STOPWORDS = frozenset(
    ["a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "for", "with", "at", "by", "from", "as", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these", "those", "your", "you", "our", "we", "they", "their", "my", "i", "me", "us", "them", "so", "if", "then", "than", "not", "no"]
)  # fmt: skip
