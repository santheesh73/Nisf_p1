"""Free, deterministic checks: numbers must come from the source and keep their qualifiers."""

import re

from app.schemas.fact_schema import FactIssue

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_WORD_NUMBERS = {
    word: str(value)
    for value, word in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
} | {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "ninety": "90", "hundred": "100"}

# Qualifier families. "from $49" and "starting at $49" are the same promise; "just $49" is not.
_BEFORE = {
    "a minimum (such as 'from' or 'starting at')": r"(?:from|start(?:s|ing)?(?:\s+(?:at|from))?|as low as|at least|over|more than|minimum(?: of)?)",
    "a maximum (such as 'up to' or 'under')": r"(?:up to|under|fewer than|less than|within|max(?:imum)?(?: of)?|no more than)",
    "an estimate (such as 'about')": r"(?:about|around|approximately|roughly|nearly|almost|some)",
}
_AFTER = {
    "a minimum (such as 'from' or 'starting at')": r"(?:\+|\s*(?:and up|or more|and above))",
    "a maximum (such as 'up to' or 'under')": r"\s*\w*\s*(?:or less|or fewer|max\b|at most)",
}


def _normalize(number: str) -> str:
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", number):
        number = number.replace(",", "")
    number = number.replace(",", ".")
    return number.rstrip("0").rstrip(".") if number.count(".") == 1 else number


def _allowed_numbers(source: str) -> set[str]:
    allowed = {_normalize(match) for match in _NUMBER.findall(source)}
    return allowed | {_WORD_NUMBERS[word] for word in re.findall(r"[a-z]+", source.lower()) if word in _WORD_NUMBERS}


def _families(text: str, start: int, end: int) -> set[str]:
    before, after = text[max(0, start - 30) : start].lower(), text[end : end + 20].lower()
    found = {
        name for name, rule in _BEFORE.items() if re.search(rf"\b{rule}(?:\s+(?:only|just))?\s*[^\w\s]?\s*$", before)
    }
    return found | {name for name, rule in _AFTER.items() if re.match(rule, after)}


def _quote(text: str, start: int, end: int) -> str:
    """The number with up to two words either side, so the reader can find it."""
    left = re.search(r"(?:\S+\s+){0,2}\S*$", text[:start])
    right = re.match(r"\S*(?:\s+\S+){0,2}", text[end:])
    return f"{left.group(0) if left else ''}{text[start:end]}{right.group(0) if right else ''}".strip()


def check_numbers(copy: str, source: str) -> list[FactIssue]:
    allowed = _allowed_numbers(source)
    issues: list[FactIssue] = []
    for match in _NUMBER.finditer(copy):
        value, span = _normalize(match.group(0)), match.span()
        if value not in allowed:
            issues.append(FactIssue(quote=_quote(copy, *span), problem="This number is not in your text or brief."))
            continue
        in_source = [_families(source, *m.span()) for m in _NUMBER.finditer(source) if _normalize(m.group(0)) == value]
        if not in_source:
            continue  # written as a word in the source
        # Only a qualifier present at every mention is part of the promise.
        for name in sorted(set.intersection(*in_source) - _families(copy, *span)):
            issues.append(
                FactIssue(
                    quote=_quote(copy, *span), problem=f"Your text gives this as {name}, and the copy dropped that."
                )
            )
    return issues
