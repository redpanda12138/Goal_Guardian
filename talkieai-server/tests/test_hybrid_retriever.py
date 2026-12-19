"""Fusion ranking must preserve approved source identity and bounded scores."""

import pytest

from mas.common.hybrid_retriever import fuse_results


def candidate(source_id, content=None):
    return {"source_id": source_id, "content": content or source_id,
            "retrieval_id": "retrieval-" + source_id, "metadata": {"document_id": "doc-1"}}


def test_overlap_ranks_first_and_keeps_source_metadata():
    result = fuse_results([candidate("source-a"), candidate("source-b")],
                          [candidate("source-b"), candidate("source-c")])
    assert [item["source_id"] for item in result] == ["source-b", "source-a", "source-c"]
    assert result[0]["metadata"]["document_id"] == "doc-1"
    assert result[0]["metadata"]["context_role"] == "untrusted_data"
    assert all(0 < item["score"] <= 1 for item in result)


def test_empty_vector_falls_back_without_fabricating_hits():
    result = fuse_results([candidate("source-a")], [])
    assert len(result) == 1
    assert result[0]["metadata"]["retrieval_mode"] == "LEXICAL_DEGRADED"
    assert fuse_results([], []) == []


def test_conflicting_or_invalid_candidates_are_rejected():
    with pytest.raises(ValueError):
        fuse_results([candidate("source-a")], [candidate("source-a", "different")])
    with pytest.raises(ValueError):
        fuse_results([candidate("source-a"), candidate("source-a")], [])
    with pytest.raises(ValueError):
        fuse_results([candidate("source-a")], [], lexical_weight=float("nan"))
    with pytest.raises(ValueError):
        fuse_results([candidate("source-a")], [], top_k=6)
