"""The generate -> check -> score -> compare -> critique loop."""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.constants import (
    ENGINE_HYBRID,
    MIN_SAFE_SAFETY_SCORE,
    NEAR_DUPLICATE_SIMILARITY,
    ORIGINAL_ID,
    JobStatus,
)
from app.core.exceptions import JobCancelledError, JobTimeoutError
from app.core.parallel import parallel_map
from app.prompts.prompt_builder import ANGLES
from app.providers.llm import get_judge_provider
from app.schemas.fact_schema import FactCheckResult
from app.schemas.job_schema import ComparisonResult
from app.schemas.optimize_schema import OptimizeRequest
from app.schemas.score_schema import ScoreBreakdown
from app.schemas.variant_schema import VariantOut
from app.services.critic import CriticService
from app.services.facts import FactChecker, FactSource
from app.services.generation import GeneratedCopy, GenerationService, GenerationSpec
from app.services.optimization.convergence_detector import ConvergenceDetector
from app.services.safety import SafetyService
from app.services.scoring import ScoringService
from app.services.scoring.pairwise_judge import CopyContext, PairwiseJudge, Verdict
from app.services.simulation import SimulationService
from app.utils.text_quality import (
    instagram_persuasive_quality_bonus,
    is_dirty_final_copy,
    passes_minimum_naturalness,
    polish_marketing_copy,
    quality_penalty,
)
from app.utils.text_utils import similarity


@dataclass
class OptimizeHooks:
    """Optional callbacks letting a job runner observe, cancel and time-box an optimisation."""

    on_stage: Callable[[JobStatus, int], None] | None = None
    on_iteration_complete: Callable[[int], None] | None = None
    should_cancel: Callable[[], bool] | None = None
    deadline: float | None = None  # absolute time.monotonic() value
    timeout_seconds: float | None = None  # only used in the timeout message

    def checkpoint(self) -> None:
        if self.should_cancel is not None and self.should_cancel():
            raise JobCancelledError("Job was cancelled.")
        if self.deadline is not None and time.monotonic() > self.deadline:
            limit = f" of {self.timeout_seconds:.0f}s" if self.timeout_seconds else ""
            raise JobTimeoutError(f"Job exceeded its time limit{limit}.")

    def stage(self, status: JobStatus, iteration: int) -> None:
        if self.on_stage is not None:
            self.on_stage(status, iteration)


class OptimizationController:
    """Evolves a few distinct ideas at once and only ever replaces the champion with copy that beats it.

    The user's own text is the first champion, so the result is never something that lost to the original.
    """

    def __init__(self) -> None:
        self.generation = GenerationService()
        self.simulation = SimulationService()
        self.scoring = ScoringService()
        self.critic = CriticService()
        self.safety = SafetyService()
        self.convergence = ConvergenceDetector()
        judge = get_judge_provider()
        settings = get_settings()
        use_judge = settings.enable_llm_judge and judge.supports_json_completion
        self.pairwise = PairwiseJudge(judge) if use_judge else None
        self.facts = FactChecker(judge, self.generation.provider) if settings.enable_fact_check else None

    # -- main loop --------------------------------------------------------------------
    def optimize(self, request: OptimizeRequest, hooks: OptimizeHooks | None = None) -> dict:
        hooks = hooks or OptimizeHooks()
        hooks.checkpoint()
        original = self._score_original(request)
        champion = original if original and original.is_safe else None
        beam: list[VariantOut] = []
        variants: list[VariantOut] = []
        history: list[dict] = []
        last_verdict: Verdict | None = None
        previous_best = self._attention(champion)

        for iteration in range(request.max_iterations):
            hooks.checkpoint()
            hooks.stage(JobStatus.GENERATING, iteration)
            copies = self._generate(beam, request)
            hooks.checkpoint()
            candidates = self._evaluate(copies, [original, *variants], len(variants), iteration, request, hooks)
            variants.extend(candidates)

            hooks.checkpoint()
            shortlist = self._shortlist(candidates, request)
            hooks.checkpoint()
            new_champion, verdict = self._challenge(shortlist, champion, request)
            last_verdict = verdict or last_verdict
            changed = new_champion is not champion
            champion = new_champion

            best_score = self._attention(champion)
            stop_reason = None
            if best_score >= request.target_score:
                stop_reason = "target_score_reached"
            elif self.convergence.has_converged(iteration, changed):
                stop_reason = "converged"
            is_last = stop_reason is not None or iteration == request.max_iterations - 1
            if not is_last:
                beam = self._next_beam(champion, shortlist, request)
                hooks.checkpoint()
                hooks.stage(JobStatus.CRITICIZING, iteration)
                self._critique(beam)

            history.append(
                {
                    "iteration": iteration,
                    "best_score": round(best_score, 2),
                    "improvement": round(best_score - previous_best, 2),
                    "champion_changed": changed,
                    "selected_variant": champion.content if champion else None,
                    "reason": verdict.reason if verdict else None,
                    "stop_reason": stop_reason,
                }
            )
            previous_best = best_score
            if hooks.on_iteration_complete:
                hooks.on_iteration_complete(iteration)
            if stop_reason:
                break

        hooks.checkpoint()
        champion, comparison = self._confirm_against_original(champion, original, last_verdict, request)
        if champion and champion.score and not champion.critic_directives:
            # Nobody will rewrite this any more, so free rule-based advice is enough for the reader.
            champion.critic_directives = self.critic.rule_based(champion.score)
        return {
            "best_variant": champion,
            "original": original,
            "comparison": comparison.model_dump(),
            "variants": variants,
            "iteration_history": history,
            "content_type": request.content_type,
            "tone": request.tone,
            "platform": request.platform,
        }

    # -- steps ------------------------------------------------------------------------
    def _score_original(self, request: OptimizeRequest) -> VariantOut | None:
        if not request.text:
            return None  # brief only: there is nothing to beat
        simulation = self.simulation.simulate(request.text)
        return VariantOut(
            id=ORIGINAL_ID,
            iteration=0,
            content=request.text,
            source=ORIGINAL_ID,
            # Only real moderation can rule the user's own copy out; clumsy writing is what we compare against.
            is_safe=self.generation.safety.check_output(request.text)["safe"],
            score=self._score(request.text, simulation.emotions, request, use_judge=True),
            simulation=simulation,
        )

    def _generate(self, beam: list[VariantOut], request: OptimizeRequest) -> list[GeneratedCopy]:
        count = request.variant_count
        if self.generation.provider.name == "local":  # templates ignore angles; one call already varies styles
            parents = beam[:1]
            text = parents[0].content if parents else request.text
            specs = [
                GenerationSpec(
                    text,
                    count,
                    directives=tuple(parents[0].critic_directives) if parents else (),
                    parent_id=parents[0].id if parents else None,
                )
            ]
        elif not beam:
            angles = list(ANGLES)
            specs = [GenerationSpec(request.text, 1, angle=angles[i % len(angles)]) for i in range(count)]
        else:
            shares = [count // len(beam) + (i < count % len(beam)) for i in range(len(beam))]
            specs = [
                GenerationSpec(
                    parent.content, share, parent.angle, tuple(parent.critic_directives), parent_id=parent.id
                )
                for parent, share in zip(beam, shares, strict=True)
                if share
            ]
        return self.generation.generate_batch(
            specs, request.brief, request.content_type, request.tone, request.platform, request.brand_terms
        )

    def _evaluate(
        self,
        copies: list[GeneratedCopy],
        seen: Sequence[VariantOut | None],
        offset: int,
        iteration: int,
        request: OptimizeRequest,
        hooks: OptimizeHooks,
    ) -> list[VariantOut]:
        """Heuristic pass over new copy (free and local); near-duplicates of earlier copy are dropped."""
        known = [variant.content for variant in seen if variant]
        evaluated: list[VariantOut] = []
        for copy in copies:
            hooks.checkpoint()
            if any(similarity(copy.text, text) >= NEAR_DUPLICATE_SIMILARITY for text in known):
                continue
            known.append(copy.text)
            hooks.stage(JobStatus.SAFETY_CHECKING, iteration)
            safety = self.safety.check_output(copy.text)
            hooks.stage(JobStatus.SIMULATING, iteration)
            simulation = self.simulation.simulate(copy.text)
            hooks.stage(JobStatus.SCORING, iteration)
            score = self._score(copy.text, simulation.emotions, request, use_judge=False)
            evaluated.append(
                VariantOut(
                    id=f"v{offset + len(evaluated) + 1}",
                    iteration=iteration,
                    content=copy.text,
                    source=copy.source,
                    angle=copy.angle,
                    parent_id=copy.parent_id,
                    is_safe=safety["safe"]
                    and score.safety >= MIN_SAFE_SAFETY_SCORE
                    and not is_dirty_final_copy(copy.text, *self._quality_args(request)),
                    score=score,
                    simulation=simulation,
                )
            )
        return evaluated

    def _shortlist(self, candidates: list[VariantOut], request: OptimizeRequest) -> list[VariantOut]:
        """Eligible candidates, best first. With a judge: only the top-K, re-scored by it in parallel."""
        eligible = sorted(
            (v for v in candidates if self._eligible(v, request)),
            key=lambda v: self._selection_score(v, request),
            reverse=True,
        )
        judged = self.scoring.judge is not None
        top = eligible[: get_settings().judge_top_k or None] if judged else eligible
        top = self._keep_truthful(top, request)
        if not judged:
            return sorted(top, key=lambda v: self._selection_score(v, request), reverse=True)
        scores = parallel_map(
            lambda v: self._score(v.content, v.simulation.emotions if v.simulation else None, request, use_judge=True),
            top,
        )
        for variant, score in zip(top, scores, strict=True):
            variant.score = score
            variant.is_safe = variant.is_safe and score.safety >= MIN_SAFE_SAFETY_SCORE
        # Hybrid and heuristic-only numbers are not comparable, so don't rank them together.
        hybrid = [v for v in top if v.score and v.score.engine == ENGINE_HYBRID]
        return sorted(
            (v for v in hybrid or top if v.is_safe), key=lambda v: self._selection_score(v, request), reverse=True
        )

    def _keep_truthful(self, variants: list[VariantOut], request: OptimizeRequest) -> list[VariantOut]:
        """Drop copy whose claims the user never made, after one attempt to correct it."""
        if self.facts is None:
            return variants
        facts = self.facts
        source = FactSource(request.text, request.brief, tuple(request.brand_terms))
        reports = parallel_map(lambda v: facts.check(v.content, source), variants)
        failed = []
        for variant, report in zip(variants, reports, strict=True):
            variant.fact_check = FactCheckResult(
                status="rejected" if report.issues else "passed",
                engine="llm" if report.llm_checked else "rules",
                issues=list(report.issues),
            )
            if report.issues:
                failed.append((variant, report))

        corrections = parallel_map(lambda pair: facts.repair(pair[0].content, pair[1].issues, source), failed)
        corrected = []
        for (variant, _), text in zip(failed, corrections, strict=True):
            if text and self._apply_correction(variant, text, request):
                corrected.append(variant)
        for variant, report in zip(
            corrected, parallel_map(lambda v: facts.check(v.content, source), corrected), strict=True
        ):
            assert variant.fact_check is not None  # set above
            was_llm = variant.fact_check.engine == "llm"
            if report.issues:
                variant.fact_check.issues = list(report.issues)  # what is still wrong with the text shown
            elif report.llm_checked or not was_llm:  # numbers alone can't clear a claim the model rejected
                variant.fact_check.status = "corrected"
        return [v for v in variants if v.fact_check and v.fact_check.status != "rejected"]

    def _apply_correction(self, variant: VariantOut, text: str, request: OptimizeRequest) -> bool:
        """Swap in corrected text if it still passes every gate a fresh variant has to pass."""
        text = polish_marketing_copy(text, request.content_type, request.tone, request.platform, request.brand_terms)
        if not text or not self.generation.safety.check_output(text)["safe"]:
            return False
        simulation = self.simulation.simulate(text)
        score = self._score(text, simulation.emotions, request, use_judge=False)
        if score.safety < MIN_SAFE_SAFETY_SCORE or is_dirty_final_copy(text, *self._quality_args(request)):
            return False
        variant.content, variant.simulation, variant.score = text, simulation, score
        return True

    def _challenge(
        self, challengers: list[VariantOut], champion: VariantOut | None, request: OptimizeRequest
    ) -> tuple[VariantOut | None, Verdict | None]:
        """The best-scoring challenger that beats the champion head to head takes its place; ties don't."""
        if not challengers:
            return champion, None
        if champion is None:
            return challengers[0], None
        incumbent = champion
        # Without an LLM a comparison is just arithmetic, so only the top challenger can matter.
        contenders = challengers if self.pairwise else challengers[:1]
        verdicts = parallel_map(lambda v: self._compare(v, incumbent, request), contenders)
        for challenger, verdict in zip(contenders, verdicts, strict=True):
            if verdict.winner == "challenger":
                return challenger, verdict
        return champion, verdicts[0]

    def _compare(self, challenger: VariantOut, incumbent: VariantOut, request: OptimizeRequest) -> Verdict:
        if self.pairwise is not None:
            context = CopyContext(
                request.content_type, request.tone, request.platform, request.brief, tuple(request.brand_terms)
            )
            verdict = self.pairwise.compare(challenger.content, incumbent.content, context)
            if verdict is not None:
                return verdict
        gain = self._selection_score(challenger, request) - self._selection_score(incumbent, request)
        margin = request.convergence_threshold
        if gain > 0 and gain >= margin:
            return Verdict("challenger", "heuristic", "The built-in rules rate the new copy higher.")
        if gain < 0 and -gain >= margin:
            return Verdict("incumbent", "heuristic", "The built-in rules rate the previous copy higher.")
        return Verdict("tie", "heuristic", "The built-in rules see no clear difference.")

    def _next_beam(
        self, champion: VariantOut | None, shortlist: list[VariantOut], request: OptimizeRequest
    ) -> list[VariantOut]:
        """The champion plus the best others, preferring angles not already in the beam."""
        beam = [champion] if champion else []
        rest = [v for v in shortlist if v is not champion]
        while rest and len(beam) < get_settings().beam_width:
            used = {v.angle for v in beam}
            pick = next((v for v in rest if v.angle not in used), rest[0])
            beam.append(pick)
            rest.remove(pick)
        return beam

    def _critique(self, beam: list[VariantOut]) -> None:
        pending = [v for v in beam if v.score and not v.critic_directives]
        directives = parallel_map(lambda v: self.critic.critique(v.content, v.score), pending)  # type: ignore[arg-type]
        for variant, items in zip(pending, directives, strict=True):
            variant.critic_directives = items

    def _confirm_against_original(
        self,
        champion: VariantOut | None,
        original: VariantOut | None,
        last_verdict: Verdict | None,
        request: OptimizeRequest,
    ) -> tuple[VariantOut | None, ComparisonResult]:
        """Preferences are not always transitive, so the final winner faces the original directly."""
        if original is None:
            return champion, ComparisonResult(outcome="no_original", best_score=self._attention(champion))
        shared = {
            "original_score": self._attention(original),
            "judge_independent": self._judge_independent(),
        }
        if champion is None or champion is original:
            return champion, ComparisonResult(
                outcome="kept_original",
                engine=last_verdict.engine if last_verdict else "heuristic",
                reason="No rewrite clearly beat your original.",
                best_score=self._attention(champion),
                **shared,
            )
        if not original.is_safe:
            return champion, ComparisonResult(
                outcome="improved",
                engine="heuristic",
                reason="Your original did not pass the safety check.",
                best_score=self._attention(champion),
                **shared,
            )
        verdict = self._compare(champion, original, request)
        winner = champion if verdict.winner == "challenger" else original
        return winner, ComparisonResult(
            outcome="improved" if winner is champion else "kept_original",
            engine=verdict.engine,
            reason=verdict.reason,
            best_score=self._attention(winner),
            **shared,
        )

    # -- helpers ----------------------------------------------------------------------
    def _judge_independent(self) -> bool:
        if self.pairwise is None:
            return False
        judge, writer = self.pairwise.provider, self.generation.provider
        return (judge.name, judge.model) != (writer.name, writer.model)

    @staticmethod
    def _attention(variant: VariantOut | None) -> float:
        return variant.score.attention_coefficient if variant and variant.score else 0.0

    def _score(
        self, text: str, emotions: dict[str, float] | None, request: OptimizeRequest, *, use_judge: bool
    ) -> ScoreBreakdown:
        return self.scoring.score_text(
            text,
            content_type=request.content_type,
            tone=request.tone,
            platform=request.platform,
            emotions=emotions,
            brand_terms=request.brand_terms,
            use_judge=use_judge,
        )

    @staticmethod
    def _quality_args(request: OptimizeRequest) -> tuple[list[str], str, str, str]:
        return request.brand_terms, request.content_type, request.tone, request.platform

    def _eligible(self, variant: VariantOut, request: OptimizeRequest) -> bool:
        return variant.is_safe and passes_minimum_naturalness(variant.content, *self._quality_args(request))

    def _selection_score(self, variant: VariantOut, request: OptimizeRequest) -> float:
        args = self._quality_args(request)
        return (
            self._attention(variant)
            - quality_penalty(variant.content, *args)
            + instagram_persuasive_quality_bonus(variant.content, *args)
        )
