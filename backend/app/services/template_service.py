from app.repositories.templates import TemplateRepository
from app.schemas.template_schema import TemplateOut

DEFAULT_TEMPLATES = [
    {
        "id": "linkedin-ad",
        "name": "LinkedIn Ad",
        "content_type": "ad_copy",
        "description": "Concise B2B campaign copy for LinkedIn.",
        "prompt_pattern": "Audience + pain point + differentiated benefit + CTA",
    },
    {
        "id": "email-subject",
        "name": "Email Subject",
        "content_type": "email",
        "description": "Short subject-line copy optimized for opens.",
        "prompt_pattern": "Specific outcome + curiosity + low friction",
    },
]


class TemplateService:
    def __init__(self, repository: TemplateRepository | None = None) -> None:
        self.repo = repository or TemplateRepository()

    def list_templates(self) -> list[TemplateOut]:
        stored = self.repo.list_all()
        if not stored:
            for template in DEFAULT_TEMPLATES:
                self.repo.upsert(template)
            stored = list(DEFAULT_TEMPLATES)
        return [TemplateOut(**{key: doc[key] for key in TemplateOut.model_fields}) for doc in stored]
