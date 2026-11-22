from app.utils.text_utils import clamp, count_syllables, sentence_count, words

LONG_SENTENCE_WORDS = 24
# Calibrated so plain-English copy (Flesch ~60) scores ~85 and difficult copy (Flesch ~30) ~50.
FLESCH_OFFSET = 15.0
FLESCH_SLOPE = 1.15


class ReadabilityScorer:
    """Flesch Reading Ease, with an extra penalty for run-on sentences."""

    def score(self, text: str, **kwargs: object) -> float:
        tokens = words(text)
        if not tokens:
            return 0.0
        avg_sentence = len(tokens) / sentence_count(text)
        syllables_per_word = sum(count_syllables(token) for token in tokens) / len(tokens)
        flesch = 206.835 - 1.015 * avg_sentence - 84.6 * syllables_per_word
        run_on = max(0.0, avg_sentence - LONG_SENTENCE_WORDS) * 2
        return clamp(FLESCH_OFFSET + FLESCH_SLOPE * flesch - run_on)
