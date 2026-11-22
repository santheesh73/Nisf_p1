"""Compatibility re-export; the implementation lives in ``app.prompts.prompt_builder``."""

from app.prompts.prompt_builder import DATA_NOTICE, PromptBuilder, escape_data, wrap_data

__all__ = ["DATA_NOTICE", "PromptBuilder", "escape_data", "wrap_data"]
