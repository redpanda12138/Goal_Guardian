"""Deterministic weighted reciprocal-rank fusion for trusted candidates."""

import math
from typing import Any, Dict, List, Mapping, Sequence


def fuse_results(
    lexical: Sequence[Mapping[str, Any]],
    vector: Sequence[Mapping[str, Any]],
    *,
    top_k: int = 3,
    lexical_weight: float = 0.5,
    vector_weight: float = 0.5,
    rrf_constant: int = 60,
) -> List[Dict[str, Any]]:
    """Merge two ordered, already authorized candidate lists without inventing sources."""
    if type(top_k) is not int or not 1 <= top_k <= 5:
        raise ValueError("top_k must be between 1 and 5")
    if type(rrf_constant) is not int or not 1 <= rrf_constant <= 1000:
        raise ValueError("rrf_constant must be between 1 and 1000")
    for weight in (lexical_weight, vector_weight):
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight < 0:
            raise ValueError("weights must be finite nonnegative numbers")
    if not math.isclose(lexical_weight + vector_weight, 1.0, abs_tol=1e-9):
        raise ValueError("weights must sum to one")
    if len(lexical) > 20 or len(vector) > 20:
        raise ValueError("each candidate list is limited to 20")

    scores = {}  # type: Dict[str, float]
    sources = {}  # type: Dict[str, Dict[str, Any]]
    for candidates, weight in ((lexical, lexical_weight), (vector, vector_weight)):
        seen = set()
        for rank, item in enumerate(candidates, start=1):
            if not isinstance(item, Mapping):
                raise ValueError("candidate must be an object")
            source_id = item.get("source_id")
            if not isinstance(source_id, str) or not source_id:
                raise ValueError("candidate source_id is required")
            if source_id in seen:
                raise ValueError("duplicate source_id in candidate list")
            seen.add(source_id)
            if not isinstance(item.get("content"), str) or not item["content"]:
                raise ValueError("candidate content is required")
            if source_id in sources and sources[source_id]["content"] != item["content"]:
                raise ValueError("candidate source content differs between rankings")
            sources[source_id] = dict(item)
            scores[source_id] = scores.get(source_id, 0.0) + weight / (rrf_constant + rank)

    maximum = 1.0 / (rrf_constant + 1)
    ranked = sorted(scores, key=lambda source_id: (-scores[source_id], source_id))
    results = []  # type: List[Dict[str, Any]]
    for source_id in ranked[:top_k]:
        item = dict(sources[source_id])
        item["score"] = min(1.0, scores[source_id] / maximum)
        metadata = dict(item.get("metadata") or {})
        metadata["context_role"] = "untrusted_data"
        metadata["retrieval_mode"] = "HYBRID" if lexical and vector else ("LEXICAL_DEGRADED" if lexical else "VECTOR")
        item["metadata"] = metadata
        results.append(item)
    return results
