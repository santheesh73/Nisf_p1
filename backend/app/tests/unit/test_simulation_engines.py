import sys
import types

import pytest

from app.providers.nlp import transformer_registry
from app.providers.nlp.emotion_provider import EmotionProvider
from app.providers.nlp.heuristics import heuristic_emotions, heuristic_sentiment
from app.providers.nlp.sentiment_provider import SentimentProvider
from app.services.simulation import SimulationService


def test_heuristic_engine_is_labelled_everywhere():
    result = SimulationService().simulate("Discover faster, smarter growth today")
    assert result.sentiment.engine == "heuristic" and result.emotion_engine == "heuristic"
    assert result.sentiment.label == "positive"
    assert set(result.emotions) == {"joy", "anger", "fear", "sadness", "disgust", "surprise", "neutral"}


def test_heuristics_use_word_boundaries_not_substrings():
    assert heuristic_emotions("I know the answer")["surprise"] == 0.05  # "now" inside "know" is not a match
    assert heuristic_emotions("Act now")["surprise"] == 0.25
    assert heuristic_sentiment("It is a plain statement")["label"] == "neutral"
    assert heuristic_sentiment("A slow, confusing problem")["label"] == "negative"
    assert heuristic_emotions("The risk is real")["fear"] == 0.28


@pytest.fixture
def fake_transformers(monkeypatch, settings_override):
    """Install a fake `transformers` module whose pipeline() records how often it loads."""
    loads = []

    def pipeline(task, model=None, **kwargs):
        loads.append((task, model))
        if task == "sentiment-analysis":
            return lambda text: [{"label": "POSITIVE", "score": 0.97}]
        return lambda text: [[{"label": "Joy", "score": 0.7}, {"label": "anger", "score": 0.1}]]

    module = types.ModuleType("transformers")
    module.pipeline = pipeline
    monkeypatch.setitem(sys.modules, "transformers", module)
    monkeypatch.setattr(transformer_registry, "transformers_available", lambda: True)
    settings_override(enable_transformers=None)
    transformer_registry.reset_registry()
    return loads


def test_transformer_is_the_real_path_when_installed_and_loaded_once(fake_transformers):
    service = SimulationService()
    for _ in range(5):
        result = service.simulate("Great product")
    assert result.sentiment.engine == "transformer" and result.sentiment.confidence == 0.97
    assert result.emotion_engine == "transformer" and result.emotions["joy"] == 0.7 and result.emotions["fear"] == 0.0
    assert sorted(fake_transformers) == sorted(set(fake_transformers))  # each (task, model) loaded exactly once
    assert len(fake_transformers) == 2
    SimulationService().simulate("again")  # a fresh service/provider must reuse the singleton
    assert len(fake_transformers) == 2


def test_explicitly_disabled_transformers_use_heuristics(fake_transformers, settings_override):
    settings_override(enable_transformers=False)
    assert SimulationService().simulate("x").sentiment.engine == "heuristic"
    assert fake_transformers == []


def test_label_mapping_for_neutral_and_negative(monkeypatch, fake_transformers):
    transformer_registry._pipelines[("sentiment-analysis", "m")] = lambda text: [{"label": "LABEL_0", "score": 0.6}]
    assert SentimentProvider("m").analyze("x")["label"] == "negative"
    transformer_registry._pipelines[("sentiment-analysis", "m")] = lambda text: [{"label": "mixed", "score": 0.6}]
    assert SentimentProvider("m").analyze("x")["label"] == "neutral"


def test_pipeline_runtime_error_falls_back_to_heuristic(fake_transformers):
    def broken(text):
        raise RuntimeError("cuda oom")

    transformer_registry._pipelines[("sentiment-analysis", "m")] = broken
    transformer_registry._pipelines[("text-classification", "m")] = broken
    assert SentimentProvider("m").analyze("Great")["engine"] == "heuristic"
    assert EmotionProvider("m").analyze_with_engine("Great")[1] == "heuristic"


def test_failed_model_load_is_remembered_and_not_retried(monkeypatch, fake_transformers):
    attempts = []

    def failing(task, model=None, **kwargs):
        attempts.append(model)
        raise OSError("download failed")

    sys.modules["transformers"].pipeline = failing
    transformer_registry.reset_registry()
    assert transformer_registry.get_pipeline("sentiment-analysis", "bad-model") is None
    assert transformer_registry.get_pipeline("sentiment-analysis", "bad-model") is None
    assert attempts == ["bad-model"]
    assert transformer_registry.get_pipeline("sentiment-analysis", "") is None


def test_transformers_unavailable_means_heuristics(monkeypatch, settings_override):
    monkeypatch.setattr(transformer_registry, "transformers_available", lambda: False)
    settings_override(enable_transformers=True)
    assert transformer_registry.transformers_enabled() is False
    assert EmotionProvider("m").analyze("Win big")["joy"] == 0.48
