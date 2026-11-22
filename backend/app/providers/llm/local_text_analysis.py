"""Source-text analysis helpers (subject, features, phrases) for the local provider."""

import re

from app.providers.llm.local_data import LocalProviderData


class TextAnalysisMixin(LocalProviderData):
    def _clean_source(self, source_text: str) -> str:
        if "Source material:" in source_text:
            source_text = source_text.split("Source material:", 1)[1].split("Create exactly", 1)[0]
        clean = " ".join(source_text.replace("Source copy:", "").replace("Campaign brief:", "").split())
        return clean.rstrip(".") or "your product"

    def _subject(self, source_text: str, brand_terms: list[str] | None) -> str:
        brand_subject = self._brand_subject(brand_terms)
        if brand_subject:
            return brand_subject

        phrases = self._phrases(source_text)
        for phrase in phrases:
            if any(term in phrase.lower().split() for term in self.PRODUCT_TERMS):
                return phrase
        return phrases[0] if phrases else self._fallback_subject(source_text)

    def _features(self, source_text: str, subject: str, brand_terms: list[str] | None) -> list[str]:
        phrases = self._phrases(source_text)
        subject_words = set(self._tokens(subject))
        feature_parts: list[str] = []

        for term in brand_terms or []:
            words = set(self._tokens(term))
            if words and not words.issubset(subject_words):
                self._append_unique(feature_parts, term)

        for phrase in phrases:
            words = set(self._tokens(phrase))
            if not words or words.issubset(subject_words):
                continue
            self._append_unique(feature_parts, phrase)

        for token in self._tokens(source_text):
            if token in subject_words or token in self.STOPWORDS:
                continue
            self._append_unique(feature_parts, token)

        if not feature_parts:
            feature_parts = [subject]

        feature_groups = [
            self._join_terms(feature_parts[:3]),
            self._join_terms(feature_parts[1:4] or feature_parts[:3]),
            self._join_terms(feature_parts[2:5] or feature_parts[:3]),
            self._join_terms((feature_parts[:1] + feature_parts[3:5]) or feature_parts[:3]),
            self._join_terms(feature_parts[:2] + feature_parts[-1:]),
        ]
        return [group for group in feature_groups if group]

    def _brand_subject(self, brand_terms: list[str] | None) -> str:
        terms = [term.strip() for term in brand_terms or [] if term.strip()]
        if not terms:
            return ""
        lowered = {term.lower() for term in terms}
        if {"ai-powered", "smartphone"}.issubset(lowered):
            return "an AI-powered smartphone"
        for index, term in enumerate(terms):
            term_words = set(self._tokens(term))
            if not term_words.intersection(self.PRODUCT_TERMS):
                continue
            previous = terms[index - 1] if index > 0 else ""
            previous_words = self._tokens(previous)
            if previous and len(previous_words) <= 2 and not set(previous_words).intersection(self.PRODUCT_TERMS):
                return f"{previous} {term}"
            return term
        return self._brand_phrase(terms)

    def _phrases(self, source_text: str) -> list[str]:
        phrases: list[str] = []
        for segment in re.split(r"[,.;:!?()]+|\s+-\s+", source_text):
            words = self.TOKEN_PATTERN.findall(segment)
            current: list[str] = []
            for word in words:
                normalized = word.lower().strip("-'")
                if normalized in self.STOPWORDS:
                    self._flush_phrase(current, phrases)
                    current = []
                    continue
                current.append(word)
            self._flush_phrase(current, phrases)

        cleaned: list[str] = []
        for phrase in phrases:
            tokens = phrase.split()
            if len(tokens) > 4:
                tokens = tokens[:4]
            self._append_unique(cleaned, " ".join(tokens))
        return cleaned

    def _flush_phrase(self, current: list[str], phrases: list[str]) -> None:
        if not current:
            return
        phrase = " ".join(current).strip(" ,-")
        if len(phrase) >= 3:
            self._append_unique(phrases, phrase)

    def _tokens(self, text: str) -> list[str]:
        return [token.lower().strip("-'") for token in self.TOKEN_PATTERN.findall(text)]

    def _fallback_subject(self, source_text: str) -> str:
        words = [word for word in source_text.split() if word.lower().strip(".,!?") not in self.STOPWORDS]
        return " ".join(words[:4]).strip(" .,!?") or "your offer"

    def _join_terms(self, terms: list[str]) -> str:
        clean_terms = [term for term in terms if term]
        if not clean_terms:
            return ""
        if len(clean_terms) == 1:
            return clean_terms[0]
        if len(clean_terms) == 2:
            return f"{clean_terms[0]} and {clean_terms[1]}"
        return ", ".join(clean_terms[:-1]) + f", and {clean_terms[-1]}"

    def _append_unique(self, values: list[str], value: str) -> None:
        normalized = " ".join(value.split()).strip(" .,-")
        if not normalized:
            return
        lowered = normalized.lower()
        existing_values = [item.lower() for item in values]
        if any(lowered == item or lowered in item or item in lowered for item in existing_values):
            return
        values.append(normalized)

    def _dedupe(self, variants: list[str]) -> list[str]:
        unique: list[str] = []
        seen: set[str] = set()
        for variant in variants:
            key = variant.lower()
            if key not in seen:
                unique.append(variant)
                seen.add(key)
        return unique

    def _capitalize_subject(self, subject: str) -> str:
        return subject[:1].upper() + subject[1:] if subject else subject

    def _brand_phrase(self, brand_terms: list[str] | None) -> str:
        terms = [term.strip() for term in brand_terms or [] if term.strip()]
        if not terms:
            return ""
        lowered = {term.lower() for term in terms}
        if {"ai-powered", "smartphone"}.issubset(lowered):
            return "an AI-powered smartphone"
        if len(terms) == 1:
            return terms[0]
        return ", ".join(terms[:-1]) + f", and {terms[-1]}"
