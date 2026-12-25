"""Regression checks for the lightweight Docker encoder and guest privacy."""
from types import SimpleNamespace

import numpy as np

from app.assistant import minilm
from app.assistant.rag import RAGDocument, RAGService, RetrievedChunk
from app.assistant.service import AssistantService
from app.core.config import get_settings


def test_onnx_pooling_masks_padding_and_normalizes_batches():
    encoder = minilm.MiniLMEncoder.__new__(minilm.MiniLMEncoder)
    token = SimpleNamespace(ids=[1, 2, 0], attention_mask=[1, 1, 0], type_ids=[0, 0, 0])
    encoder.tokenizer = SimpleNamespace(encode_batch=lambda batch: [token] * len(batch))
    batches = []

    def run(outputs, inputs):
        size = len(inputs["input_ids"])
        batches.append(size)
        assert all(value.dtype == np.int64 for value in inputs.values())
        hidden = np.asarray([[[3, 0], [0, 4], [900, 900]]], dtype=np.float32)
        return [np.repeat(hidden, size, axis=0)]

    encoder.session = SimpleNamespace(run=run)
    vectors = encoder.encode(["query"] * 5)
    assert batches == [4, 1]
    assert vectors.dtype == np.float32
    np.testing.assert_allclose(vectors, [[0.6, 0.8]] * 5)


def test_onnx_guide_index_reopens_and_rejects_another_encoder(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "rag_onnx_directory", tmp_path)
    monkeypatch.setattr(get_settings(), "rag_embedding_model", minilm.MODEL)
    encoder = SimpleNamespace(encode=lambda texts: np.array([[0, 1]] * len(texts), dtype=np.float32))
    monkeypatch.setattr(minilm, "MiniLMEncoder", lambda directory: encoder)
    rag = RAGService(index_directory=tmp_path)
    rag.ingest([RAGDocument("plan", "guide", "Careers", "Career transitions")], replace=True)
    fresh = RAGService(index_directory=tmp_path)
    assert fresh.retrieval_mode == "semantic"
    assert fresh.retrieve("switch professions")[0].source_id == "plan"
    monkeypatch.setattr(get_settings(), "rag_onnx_directory", None)
    assert not RAGService(index_directory=tmp_path).ready


def test_guest_uses_guide_without_calling_configured_gemini():
    class PrivateModel:
        def generate(self, **kwargs):
            raise AssertionError("Guest questions must remain local")

    guide = RetrievedChunk("interviews", "guide", "Interviews", "Practise explaining your work.", 0)
    rag = SimpleNamespace(retrieve=lambda query, top_k: [guide])
    result = AssistantService(rag=rag, llm=PrivateModel()).answer_public(
        None, content="How do I prepare for an interview?"
    )
    assert result["answer"] == guide.text
    assert result["model_name"] is None
    assert result["citations"][0]["title"] == guide.title
