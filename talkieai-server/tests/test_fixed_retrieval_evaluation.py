"""Synthetic lexical fallback benchmark. Run pytest -s to see local timings."""

from math import ceil
from time import perf_counter

from mas.common.lexical_retriever import LexicalRetriever


# Source, synthetic text, two English and two Chinese relevance judgements.
CASES = (
    ("walk_plan", "Walking route and step count 步行路线和步数",
     "walking route", "STEP count", "步行路线", "步数"),
    ("sleep_log", "Sleep diary and bedtime routine 睡眠日记和就寝时间",
     "sleep diary", "bedtime routine", "睡眠记录", "就寝时间"),
    ("water_log", "Water bottle and hydration reminder 水杯和饮水提醒",
     "water bottle", "hydration reminder", "饮水提醒", "水杯"),
    ("goal_plan", "Weekly goal review and milestone 每周目标回顾和里程碑",
     "weekly goal", "milestone review", "目标回顾", "里程碑"),
    ("cycle_log", "Cycling route and bicycle distance 骑行路线和自行车里程",
     "cycling route", "bicycle distance", "骑行路线", "自行车里程"),
    ("meal_plan", "Weekly meal diary and breakfast 每周膳食日记和早餐",
     "weekly meal", "breakfast diary", "膳食日记", "早餐"),
)
NEGATIVES = ("astronomy", "violin", "submarine", "天文望远镜", "钢琴", "潜艇")


def test_fixed_bilingual_lexical_retrieval():
    retriever = LexicalRetriever([
        {"source_id": source, "content": content, "approved": True, "metadata": {}}
        for source, content, *_ in CASES
    ])
    positives = [(query, source) for source, _, *queries in CASES for query in queries]
    probes = positives + [(query, None) for query in NEGATIVES]
    elapsed = []
    failures = []
    hits = empty = 0
    for query, expected in probes:
        start = perf_counter()
        results = retriever.search(query, top_k=3)
        elapsed.append((perf_counter() - start) * 1000)
        ids = [item["source_id"] for item in results]
        empty += not ids
        if expected is not None and expected in ids:
            hits += 1
        elif expected is not None or ids:
            failures.append((query, expected, ids))
    p95 = sorted(elapsed)[ceil(len(elapsed) * 0.95) - 1]
    print(f"Lexical Recall@3={hits}/{len(positives)} "
          f"no-hit (including negatives)={empty}/{len(probes)} P95={p95:.3f} ms")
    assert not failures, failures
