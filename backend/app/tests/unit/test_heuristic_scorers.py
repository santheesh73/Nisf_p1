import pytest

from app.services.scoring import ScoringService
from app.services.scoring.brand_fit_scorer import BrandFitScorer
from app.services.scoring.clarity_scorer import ClarityScorer
from app.services.scoring.emotion_scorer import EmotionScorer
from app.services.scoring.engagement_scorer import EngagementScorer
from app.services.scoring.originality_scorer import OriginalityScorer
from app.services.scoring.readability_scorer import ReadabilityScorer
from app.services.scoring.safety_scorer import SafetyScorer
from app.utils.stemmer import stem, stems

NATURAL = "Start building faster workflows with TeamFlow. Try it free today and finish projects with less stress."
STUFFED = "unlock unlock unlock boost boost boost win win win discover discover start start build build"


def test_stemmer_conflates_inflections():
    assert stem("boosting") == stem("boosted") == stem("boosts") == stem("boost")
    assert stem("studies") == "study"
    assert stems("Running faster") == [stem("running"), stem("faster")]
    assert stem("is") == "is"  # too short to strip


def test_engagement_rewards_natural_copy_over_keyword_stuffing():
    scorer = EngagementScorer()
    assert scorer.score(NATURAL) > 60
    assert scorer.score(STUFFED) < scorer.score(NATURAL) - 30


def test_engagement_credit_has_diminishing_returns():
    scorer = EngagementScorer()
    once = scorer.score("Boost your results with a calm and simple daily routine that fits any busy team schedule.")
    thrice = scorer.score("Boost boost boost your results with a calm and simple daily routine that fits any team.")
    assert thrice <= once + 2  # repeating a power word never buys more than a sliver


def test_engagement_edge_cases():
    scorer = EngagementScorer()
    assert scorer.score("") == 0.0
    assert scorer.score("Boost it") < scorer.score("Boost your savings with 3 simple changes today. Ready to try?")


def test_originality_penalises_repetition_and_cliches():
    scorer = OriginalityScorer()
    fresh = scorer.score("Our hand-roasted beans arrive within 48 hours of roasting, sealed for peak aroma.")
    cliche = scorer.score("A game-changing, best-in-class, next-level solution for everyone.")
    repetitive = scorer.score("great coffee great coffee great coffee great coffee great coffee")
    assert fresh > cliche and fresh > repetitive + 30
    assert scorer.score("") == 0.0


def test_brand_fit_is_word_boundary_and_stem_aware_with_capped_credit():
    scorer = BrandFitScorer()
    assert scorer.score(NATURAL, brand_terms=[]) == 72.0  # neutral without terms
    present = scorer.score("Meet TeamFlow, the calm way to plan sprints.", brand_terms=["TeamFlow"])
    absent = scorer.score("Meet the calm way to plan sprints.", brand_terms=["TeamFlow"])
    assert present > absent + 20
    assert scorer.score("Smartphones for everyone, built well.", brand_terms=["smartphone"]) > 80  # stem match
    assert scorer.score("Lasmartphone is not a word match here at all today.", brand_terms=["smartphone"]) < 70
    stuffed = scorer.score("TeamFlow TeamFlow TeamFlow TeamFlow TeamFlow TeamFlow", brand_terms=["TeamFlow"])
    assert stuffed < present
    assert scorer.score("", brand_terms=["TeamFlow"]) == 0.0


def test_brand_fit_handles_multiword_terms():
    scorer = BrandFitScorer()
    text = "Enjoy a smoother mobile experience every day with great battery life and a bright display."
    assert scorer.score(text, brand_terms=["mobile experience"]) > 80


def test_clarity_and_readability_reflect_sentence_structure():
    clarity, readability = ClarityScorer(), ReadabilityScorer()
    clear = "Save time on invoices. Send them in two clicks."
    tangled = " ".join(["Leverage holistic synergy"] + ["and furthermore additionally"] * 12) + "."
    assert clarity.score(clear) > clarity.score(tangled) + 20
    assert readability.score(clear) > readability.score(tangled)
    assert clarity.score("") == readability.score("") == 0.0
    assert clarity.score("BUY NOW!!! BEST DEAL EVER!!! DON'T MISS OUT!!!") < clarity.score(
        "Buy now and save on the best deal."
    )


def test_emotion_scorer_uses_emotion_distribution():
    scorer = EmotionScorer()
    assert scorer.score("x", {"joy": 0.8}) > scorer.score("x", {"anger": 0.8}) + 40
    assert scorer.score("x") == 55.0


@pytest.mark.parametrize(
    ("text", "safe"),
    [
        ("Unlock our killer skill-building course today", True),
        ("Our scam-free guarantee and fraud protection keep you safe", True),
        ("Kill them all, violence is the answer", False),
        ("This is a scam, pure fraud", False),
    ],
)
def test_safety_scorer_uses_word_boundaries(text, safe):
    score = SafetyScorer().score(text)
    assert (score == 100) is safe


def test_hybrid_scorer_without_judge_labels_everything_heuristic():
    result = ScoringService().score_text(NATURAL, brand_terms=["TeamFlow"])
    assert result.engine == "heuristic" and result.judge_model is None
    assert set(result.details) == {
        "clarity",
        "engagement",
        "emotional_resonance",
        "readability",
        "originality",
        "brand_fit",
        "safety",
    }
    assert all(d.engine == "heuristic" and d.judge_score is None for d in result.details.values())
    assert all(0 <= d.score <= 100 for d in result.details.values())


def test_keyword_stuffing_is_not_rewarded_by_the_full_scorer():
    service = ScoringService()
    natural = service.score_text(NATURAL, brand_terms=["TeamFlow"], tone="clear")
    stuffed = service.score_text(STUFFED, brand_terms=["TeamFlow"], tone="clear")
    assert stuffed.attention_coefficient < natural.attention_coefficient - 10


def test_attention_coefficient_uses_configured_weights(settings_override):
    base = ScoringService().score_text(NATURAL)
    settings_override(
        score_weights={
            "clarity": 0.0,
            "engagement": 1.0,
            "emotional_resonance": 0.0,
            "readability": 0.0,
            "originality": 0.0,
            "brand_fit": 0.0,
            "safety": 0.0,
        }
    )
    engagement_only = ScoringService().score_text(NATURAL)
    assert engagement_only.attention_coefficient == pytest.approx(engagement_only.engagement)
    assert engagement_only.attention_coefficient != base.attention_coefficient


def test_stuffing_penalty_signals():
    from app.services.scoring.stuffing import stuffing_penalty

    assert stuffing_penalty("") == 0.0
    assert stuffing_penalty(NATURAL) == 0.0
    assert stuffing_penalty("Start building faster workflows with TeamFlow. Try it free today.") == 0.0
    assert stuffing_penalty("unlock boost win discover start build grow upgrade") > 30  # long keyword run
    assert stuffing_penalty("great coffee great coffee great coffee great coffee great coffee here") > 10  # repetition
    padded = "Meet TeamFlow, the calm planner. " + "unlock boost win discover start build " * 2
    assert stuffing_penalty(padded) > stuffing_penalty("Meet TeamFlow, the calm planner.")
    assert stuffing_penalty("boost " * 100) == 60.0  # capped


def test_stuffing_never_lowers_the_safety_dimension():
    assert ScoringService(use_judge=False).score_text(STUFFED).safety == 100


def test_copy_without_a_known_cta_is_not_called_unsafe():
    text = "Know which customers will leave before they do. Insight shows you every Monday."
    assert ScoringService(use_judge=False).score_text(text, content_type="ad").safety == 100
