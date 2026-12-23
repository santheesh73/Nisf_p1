"""
Result service — builds frontend-compatible result payloads from MongoDB
optimization job documents and persists pipeline output into the job.
"""

from app.core.constants import ORIGINAL_ID
from app.core.notices import OFFLINE_PROVIDER_NOTICE
from app.repositories.jobs import JobRepository
from app.schemas.critic_schema import CriticDirectiveSchema
from app.schemas.job_schema import JobResultResponse
from app.schemas.score_schema import ScoreBreakdown
from app.schemas.simulation_schema import SentimentResult, SimulationResultSchema
from app.schemas.variant_schema import VariantOut


class ResultService:
    """Reads/writes optimization results from/to the optimization_jobs collection."""

    def __init__(self, repository: JobRepository | None = None) -> None:
        self.repo = repository or JobRepository()

    # --------------------------------------------------------------------- #
    # Persist pipeline output
    # --------------------------------------------------------------------- #

    @staticmethod
    def _variant_doc(variant: VariantOut, fallback_id: str, context: dict[str, str]) -> dict:
        simulation = None
        if variant.simulation:
            simulation = {
                "sentiment": variant.simulation.sentiment.model_dump(),
                "emotion": variant.simulation.emotions,
                "emotion_engine": variant.simulation.emotion_engine,
            }
        return {
            "id": variant.id or fallback_id,
            "text": variant.content,
            "iteration": variant.iteration,
            "is_safe": variant.is_safe,
            "angle": variant.angle,
            "parent_id": variant.parent_id,
            "fact_check": variant.fact_check.model_dump() if variant.fact_check else None,
            "metadata": {**context, "provider": variant.source},
            "scores": variant.score.model_dump() if variant.score else None,
            "simulation": simulation,
            "is_best": False,
        }

    def persist_result(self, job_id: str, result: dict) -> None:
        """Convert pipeline output into the nested MongoDB document shape and save."""
        context = {key: result.get(key, "") for key in ("content_type", "tone", "platform")}
        variants_out = [
            self._variant_doc(variant, f"v{index}", context)
            for index, variant in enumerate(result["variants"], start=1)
        ]
        original = result.get("original")
        original_out = self._variant_doc(original, ORIGINAL_ID, context) if original else None
        best_variant_id: str | None = None

        # Determine best variant
        best = result.get("best_variant")
        directives_out: list[dict] = []
        scores_out = None

        if best:
            best_id = best.id if hasattr(best, "id") and best.id else variants_out[0]["id"]
            best_variant_id = best_id
            for v in [*variants_out, *([original_out] if original_out else [])]:
                if v["id"] == best_id:
                    v["is_best"] = True
            if best.score:
                scores_out = best.score.model_dump()
            for d in best.critic_directives:
                directives_out.append(d.model_dump())

        update = {
            "variants": variants_out,
            "critic_directives": directives_out,
            "iteration_history": result["iteration_history"],
            "best_variant_id": best_variant_id,
            "scores": scores_out,
            "original": original_out,
            "comparison": result.get("comparison"),
        }
        self.repo.update(job_id, update)

    # --------------------------------------------------------------------- #
    # Build frontend response
    # --------------------------------------------------------------------- #

    def build_job_result(self, job_doc: dict) -> JobResultResponse:
        """Convert a MongoDB job document into a ``JobResultResponse``."""
        directives = [CriticDirectiveSchema(**d) for d in job_doc.get("critic_directives", [])]

        variants: list[VariantOut] = []
        best_variant_id = job_doc.get("best_variant_id")

        for v in job_doc.get("variants", []):
            variants.append(self._variant_out(v, directives if v.get("id") == best_variant_id else []))
        original_doc = job_doc.get("original")
        original = None
        if original_doc:
            original = self._variant_out(original_doc, directives if best_variant_id == ORIGINAL_ID else [])

        everything = [*variants, *([original] if original else [])]
        best = next((v for v in everything if v.id == best_variant_id), None)
        # Older jobs did not always store a winner. Never promote copy that failed a gate.
        usable = [v for v in variants if v.is_safe and not (v.fact_check and v.fact_check.status == "rejected")]
        if best is None and usable:
            best = max(
                usable,
                key=lambda variant: variant.score.attention_coefficient if variant.score else 0.0,
            )

        return JobResultResponse(
            job_id=job_doc["_id"],
            status=job_doc["status"],
            best_variant=best,
            variants=variants,
            scores=best.score if best else None,
            critic_directives=directives,
            iteration_history=job_doc.get("iteration_history", []),
            error=job_doc.get("error_message"),
            provider=self._provider(variants),
            original=original,
            comparison=job_doc.get("comparison"),
            llm_usage=job_doc.get("llm_usage"),
            notices=[OFFLINE_PROVIDER_NOTICE] if self._provider(variants) == "local" else [],
        )

    @staticmethod
    def _variant_out(v: dict, directives: list[CriticDirectiveSchema]) -> VariantOut:
        simulation = None
        sim_data = v.get("simulation")
        if sim_data and sim_data.get("sentiment"):
            simulation = SimulationResultSchema(
                sentiment=SentimentResult(**sim_data["sentiment"]),
                emotions=sim_data.get("emotion", {}),
                emotion_engine=sim_data.get("emotion_engine", "heuristic"),
            )
        return VariantOut(
            id=v.get("id"),
            iteration=v.get("iteration", 1),
            content=v.get("text", ""),
            source=v.get("metadata", {}).get("provider", "local"),
            is_safe=v.get("is_safe", True),
            angle=v.get("angle"),
            parent_id=v.get("parent_id"),
            fact_check=v.get("fact_check"),
            score=ScoreBreakdown(**v["scores"]) if v.get("scores") else None,
            simulation=simulation,
            critic_directives=directives,
        )

    @staticmethod
    def _provider(variants: list[VariantOut]) -> str | None:
        sources = {variant.source for variant in variants}
        if not sources:
            return None
        return sources.pop() if len(sources) == 1 else "mixed"
