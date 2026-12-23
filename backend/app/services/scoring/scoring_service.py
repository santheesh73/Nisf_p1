"""Hybrid scorer: fast heuristic baseline blended with an LLM-as-judge (when available)."""

from app.core.config import get_settings
from app.core.constants import ENGINE_HEURISTIC, ENGINE_HYBRID, SCORE_DIMENSIONS
from app.providers.llm import get_judge_provider
from app.schemas.score_schema import DimensionDetail, ScoreBreakdown
from app.services.scoring.brand_fit_scorer import BrandFitScorer
from app.services.scoring.clarity_scorer import ClarityScorer
from app.services.scoring.composite_scorer import CompositeScorer
from app.services.scoring.emotion_scorer import EmotionScorer
from app.services.scoring.engagement_scorer import EngagementScorer
from app.services.scoring.llm_judge_scorer import JudgeResult, LLMJudgeScorer
from app.services.scoring.originality_scorer import OriginalityScorer
from app.services.scoring.readability_scorer import ReadabilityScorer
from app.services.scoring.safety_scorer import SafetyScorer
from app.services.scoring.stuffing import stuffing_penalty
from app.utils.language import ENGLISH_ONLY_WARNING, is_probably_english
from app.utils.text_quality import quality_penalty
from app.utils.text_utils import clamp


class ScoringService:
    def __init__(self, judge: LLMJudgeScorer | None = None, use_judge: bool | None = None) -> None:
        self.clarity = ClarityScorer()
        self.engagement = EngagementScorer()
        self.emotion = EmotionScorer()
        self.readability = ReadabilityScorer()
        self.originality = OriginalityScorer()
        self.brand_fit = BrandFitScorer()
        self.safety = SafetyScorer()
        self.composite = CompositeScorer()
        settings = get_settings()
        enabled = settings.enable_llm_judge if use_judge is None else use_judge
        if judge is None and enabled:
            provider = get_judge_provider()
            judge = LLMJudgeScorer(provider) if provider.supports_json_completion else None
        self.judge = judge if enabled else None

    def heuristic_scores(
        self,
        text: str,
        tone: str = "clear",
        emotions: dict[str, float] | None = None,
        brand_terms: list[str] | None = None,
    ) -> dict[str, float]:
        return {
            "clarity": self.clarity.score(text),
            "engagement": self.engagement.score(text),
            "emotional_resonance": self.emotion.score(text, emotions=emotions),
            "readability": self.readability.score(text),
            "originality": self.originality.score(text),
            "brand_fit": self.brand_fit.score(text, tone=tone, brand_terms=brand_terms),
            "safety": self.safety.score(text),
        }

    def score_text(
        self,
        text: str,
        content_type: str = "marketing",
        tone: str = "clear",
        platform: str = "web",
        emotions: dict[str, float] | None = None,
        brand_terms: list[str] | None = None,
        use_judge: bool = True,
    ) -> ScoreBreakdown:
        heuristic = self.heuristic_scores(text, tone, emotions, brand_terms)
        judged: JudgeResult | None = None
        if self.judge is not None and use_judge:
            judged = self.judge.judge(text, content_type, tone, platform, brand_terms)

        weight = get_settings().judge_blend_weight
        stuffing = stuffing_penalty(text, brand_terms)
        # Format-specific rules stay out: they were tuned for one smartphone ad and punished everything else.
        penalty = quality_penalty(text, brand_terms=brand_terms)
        dimensions: dict[str, float] = {}
        details: dict[str, DimensionDetail] = {}
        for name in SCORE_DIMENSIONS:
            base = heuristic[name]
            judgement = judged.dimensions[name] if judged else None
            blended = clamp(weight * judgement.score + (1 - weight) * base) if judgement else base
            # Clumsy, off-format or keyword-stuffed copy is bad copy, not unsafe copy: safety is exempt.
            final = blended if name == "safety" else clamp(blended - penalty - stuffing)
            dimensions[name] = final
            details[name] = DimensionDetail(
                score=final,
                heuristic_score=base,
                judge_score=judgement.score if judgement else None,
                engine=ENGINE_HYBRID if judgement else ENGINE_HEURISTIC,
                rationale=judgement.rationale if judgement else None,
                evidence=(judgement.evidence or None) if judgement else None,
            )
        return self.composite.score(
            dimensions,
            details=details,
            engine=ENGINE_HYBRID if judged else ENGINE_HEURISTIC,
            judge_model=judged.model if judged else None,
            warnings=[] if judged or is_probably_english(text) else [ENGLISH_ONLY_WARNING],
        )
