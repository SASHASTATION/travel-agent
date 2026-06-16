from __future__ import annotations

import re
from pathlib import Path

from travel_agent.schemas import PolicyChunk, model_to_dict


DEFAULT_DOCUMENTS_DIR = Path(__file__).resolve().parent.parent / "data" / "documents"

TOPIC_ALIASES: dict[str, list[str]] = {
    "booking": ["booking", "change", "dates", "reservation", "бронир", "дат", "измен"],
    "dates": ["dates", "start_date", "end_date", "дат", "вылет", "возвращ"],
    "cancellation": ["cancellation", "refund", "отмен", "возврат"],
    "baggage": ["baggage", "luggage", "fare", "багаж", "тариф"],
    "fares": ["fare", "price", "тариф", "цен"],
    "night_arrival": ["night", "arrival", "ночн", "прил"],
    "children": ["children", "child", "kids", "дет", "ребен", "ребён"],
    "hotel_children": ["family", "room", "child", "семейн", "ребен", "ребён"],
    "hotel_breakfast": ["hotel", "breakfast", "meal", "отел", "завтрак", "питан"],
    "hotel_cancellation": ["hotel", "cancellation", "отел", "отмен"],
    "package_tours": ["package", "tour", "transfer", "пакет", "тур", "трансфер"],
    "direct_flight": ["direct", "nonstop", "прям", "пересад"],
    "beach": ["beach", "sea", "пляж", "мор"],
    "city_break": ["city", "center", "город", "центр"],
    "visas": ["visa", "manual", "виз", "ручн"],
    "manual_review": ["manual", "review", "risk", "ручн", "провер"],
}

FILE_TOPIC_HINTS: dict[str, list[str]] = {
    "01_booking_rules.md": ["booking", "dates", "cancellation"],
    "02_baggage_and_fares.md": ["baggage", "fares", "night_arrival", "direct_flight"],
    "03_hotel_policy.md": [
        "children",
        "hotel_children",
        "hotel_breakfast",
        "hotel_cancellation",
        "beach",
        "city_break",
    ],
    "04_package_tours.md": ["package_tours"],
}


def retrieve_policy(
    query: str,
    policy_topics: list[str] | None = None,
    *,
    documents_dir: Path | str | None = None,
    top_k: int = 4,
    min_score: float = 0.0,
) -> list[PolicyChunk]:
    chunks = load_policy_chunks(documents_dir=documents_dir)
    topics = _dedupe([*(policy_topics or []), *_infer_topics(query)])
    query_terms = _tokenize(query)

    scored = [
        _score_chunk(chunk, topics=topics, query_terms=query_terms)
        for chunk in chunks
    ]
    scored = [chunk for chunk in scored if chunk.score >= min_score]
    scored.sort(key=lambda chunk: (-chunk.score, chunk.source, chunk.chunk_id))
    return scored[: max(top_k, 0)]


def load_policy_chunks(
    *,
    documents_dir: Path | str | None = None,
) -> list[PolicyChunk]:
    base = Path(documents_dir) if documents_dir is not None else DEFAULT_DOCUMENTS_DIR
    if base.name in {"qa", "reference"}:
        raise ValueError("Policy retrieval must not read data/qa or data/reference")

    chunks: list[PolicyChunk] = []
    for path in sorted(base.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        chunks.extend(_split_markdown(path, text))
    return chunks


def format_policy_chunks(chunks: list[PolicyChunk]) -> str:
    parts = []
    for chunk in chunks:
        parts.append(
            f"[{chunk.chunk_id}] {chunk.heading} ({chunk.source})\n{chunk.text.strip()}"
        )
    return "\n\n".join(parts)


def _split_markdown(path: Path, text: str) -> list[PolicyChunk]:
    title = path.stem
    sections: list[PolicyChunk] = []
    current_heading = title
    current_lines: list[str] = []

    for line in text.splitlines():
        heading = re.match(r"^(#{1,3})\s+(.+?)\s*$", line)
        if heading:
            if current_lines:
                sections.append(_build_chunk(path, current_heading, current_lines, len(sections)))
            current_heading = heading.group(2)
            current_lines = [line]
            continue
        current_lines.append(line)

    if current_lines:
        sections.append(_build_chunk(path, current_heading, current_lines, len(sections)))

    return sections


def _build_chunk(
    path: Path,
    heading: str,
    lines: list[str],
    index: int,
) -> PolicyChunk:
    text = "\n".join(line for line in lines).strip()
    topics = _topics_for_text(path.name, f"{heading}\n{text}")
    chunk_id = f"{path.stem}#{index + 1}"
    return PolicyChunk(
        chunk_id=chunk_id,
        source=path.name,
        heading=heading.strip(),
        text=text,
        topics=topics,
    )


def _score_chunk(
    chunk: PolicyChunk,
    *,
    topics: list[str],
    query_terms: set[str],
) -> PolicyChunk:
    haystack = f"{chunk.source} {chunk.heading} {chunk.text}".lower()
    haystack_terms = _tokenize(haystack)
    score = 0.0

    for topic in topics:
        if topic in chunk.topics:
            score += 5.0
        for alias in TOPIC_ALIASES.get(topic, [topic]):
            if alias.lower() in haystack:
                score += 2.0

    score += len(query_terms & haystack_terms)

    data = model_to_dict(chunk)
    data["score"] = score
    return PolicyChunk(**data)


def _topics_for_text(source: str, text: str) -> list[str]:
    lowered = text.lower()
    topics = list(FILE_TOPIC_HINTS.get(source, []))
    for topic, aliases in TOPIC_ALIASES.items():
        if any(alias.lower() in lowered for alias in aliases):
            topics.append(topic)
    return _dedupe(topics)


def _infer_topics(query: str) -> list[str]:
    lowered = query.lower()
    topics: list[str] = []
    for topic, aliases in TOPIC_ALIASES.items():
        if any(alias.lower() in lowered for alias in aliases):
            topics.append(topic)
    return topics


def _tokenize(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9_]+", text.lower())
        if len(token) > 2
    }


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


__all__ = [
    "DEFAULT_DOCUMENTS_DIR",
    "format_policy_chunks",
    "load_policy_chunks",
    "retrieve_policy",
]
