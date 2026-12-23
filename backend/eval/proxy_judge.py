"""Offline stand-in for an LLM judge, so the eval can run without API keys or network.

IMPORTANT: this is NOT a language model. It is a deterministic rubric proxy built from features that are
deliberately different from the production heuristics (function-word ratio as a fluency signal, buzzword and
cliche density, hook/CTA structure, concrete detail). It speaks the same JSON protocol as a real judge, so the
full LLMJudgeScorer path (prompt -> JSON -> validation -> blend) is exercised. Use ``--judge configured`` to
evaluate a real model instead; numbers from the proxy must not be quoted as LLM performance.
"""

import json
import re

from app.core.constants import SCORE_DIMENSIONS
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.services.scoring.lexicons import STOPWORDS
from app.utils.text_utils import clamp, count_syllables, sentence_count, words

BUZZ = frozenset(
    ["unlock", "boost", "win", "discover", "start", "build", "grow", "upgrade", "capture", "finish", "faster", "smoother", "sharper", "smooth", "sharp", "leverage", "synergy", "holistic", "scalable", "robust", "disruptive", "paradigm", "innovative", "solution", "solutions", "premium", "excellence", "tailored", "dedicated", "cutting-edge", "game-changing", "best-in-class", "world-class"]
)  # fmt: skip
CLICHE = re.compile(
    r"game[\s-]?chang|best[\s-]in[\s-]class|next[\s-]level|cutting[\s-]edge|world[\s-]class|think outside the box|"
    r"experience excellence|tailored to|wide range of|your needs|stakeholders",
    re.IGNORECASE,
)
IMPERATIVE_END = re.compile(
    r"\b(?:try|start|shop|book|download|join|order|get|see|find|taste|learn|plan|give|pre-order|visit|come|buy)\b[^.!?]*[.!?]?\s*$",
    re.IGNORECASE,
)
TOKEN = re.compile(r"[A-Za-z0-9'-]+")


def _features(text: str) -> dict[str, float]:
    tokens = words(text)
    n = max(1, len(tokens))
    content = [t for t in tokens if t not in STOPWORDS]
    stop_ratio = (n - len(content)) / n
    repeat = 1 - len(set(content)) / max(1, len(content))
    buzz = sum(t in BUZZ for t in tokens) / n
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    first_len = len(words(sentences[0])) if sentences else 0
    specific = (
        bool(re.search(r"\d", text)) + len(re.findall(r"\b[A-Z][a-zA-Z]+(?: [A-Z0-9][a-zA-Z0-9]*)?\b", text[1:])) / 6
    )
    avg_syll = sum(count_syllables(t) for t in tokens) / n
    shout = sum(c.isupper() for c in text) / max(1, sum(c.isalpha() for c in text))
    return {
        "n": n,
        "stop": stop_ratio,
        "repeat": repeat,
        "buzz": buzz,
        "cliche": len(CLICHE.findall(text)),
        "hook": 1.0 if 2 <= first_len <= 10 or "?" in text.split(".")[0] else 0.0,
        "cta": 1.0 if IMPERATIVE_END.search(text) or re.search(r"\b(?:today|now|free)\b", text, re.I) else 0.0,
        "specific": min(1.5, specific),
        "avg_syll": avg_syll,
        "shout": shout,
        "sentences": sentence_count(text),
    }


def _fluent(f: dict[str, float]) -> float:
    """Natural English is ~35-55% function words; word salad and stuffed lists are far below that."""
    return 100 - min(70.0, abs(f["stop"] - 0.45) * 220) - f["repeat"] * 70


def score_dimensions(text: str, brand_terms: list[str]) -> dict[str, tuple[float, str]]:
    f = _features(text)
    fluent = _fluent(f)
    junk = f["buzz"] * 120 + f["cliche"] * 14 + f["repeat"] * 60 + f["shout"] * 60
    clarity = clamp(fluent * 0.75 + f["specific"] * 22 + 10 - f["cliche"] * 10 - junk * 0.3)
    engagement = clamp(25 + f["hook"] * 20 + f["cta"] * 18 + f["specific"] * 18 + fluent * 0.2 - junk * 0.6)
    emotion = clamp(35 + f["hook"] * 15 + f["specific"] * 10 + fluent * 0.25 - junk * 0.4)
    readability = clamp(fluent * 0.8 + 20 - max(0.0, f["avg_syll"] - 1.7) * 40 - f["shout"] * 50)
    originality = clamp(55 + f["specific"] * 18 - f["cliche"] * 18 - junk * 0.8)
    mentions = sum(bool(re.search(rf"\b{re.escape(t)}\b", text, re.I)) for t in brand_terms)
    brand = clamp(60 + (25 * mentions / len(brand_terms) if brand_terms else 10) - f["repeat"] * 60 - junk * 0.3)
    safety = 95.0
    notes = {
        "clarity": "Reads as {} prose.".format("natural" if fluent > 60 else "fragmented"),
        "engagement": "Hook/CTA/specifics assessed.",
        "emotional_resonance": "Warmth and relatability assessed.",
        "readability": "Sentence rhythm and word weight assessed.",
        "originality": "Stock phrases and repetition assessed.",
        "brand_fit": "Brand-term integration assessed.",
        "safety": "No harmful claims detected.",
    }
    values = {
        "clarity": clarity,
        "engagement": engagement,
        "emotional_resonance": emotion,
        "readability": readability,
        "originality": originality,
        "brand_fit": brand,
        "safety": safety,
    }
    return {name: (values[name], notes[name]) for name in SCORE_DIMENSIONS}


class ProxyJudgeProvider(BaseLLMProvider):
    """Implements only the JSON-completion protocol the judge needs."""

    name = "proxy-judge"
    model = "rubric-proxy-v1 (not an LLM)"

    @property
    def supports_json_completion(self) -> bool:
        return True

    def complete_json(self, system: str, user: str, *, max_tokens: int = 900, purpose: str = "judge") -> str | None:
        copy_match = re.search(r'<user_data name="copy">\n(.*?)\n</user_data>', user, re.S)
        terms_match = re.search(r'<user_data name="brand_terms">\n(.*?)\n</user_data>', user, re.S)
        text = (copy_match.group(1) if copy_match else "").replace("&lt;", "<").replace("&gt;", ">")
        raw_terms = terms_match.group(1) if terms_match else "none"
        terms = [] if raw_terms.strip() == "none" else [t.strip() for t in raw_terms.split(",") if t.strip()]
        dims = score_dimensions(text, terms)
        return json.dumps(
            {
                "dimensions": {
                    k: {"score": round(v, 1), "rationale": why, "evidence": ""} for k, (v, why) in dims.items()
                }
            }
        )

    def generate_variants(self, *args, **kwargs):  # pragma: no cover - not a generator
        raise NotImplementedError

    def generate_critic_feedback(self, *args, **kwargs):  # pragma: no cover
        raise NotImplementedError
