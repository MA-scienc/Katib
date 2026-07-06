"""LOCATE -> SCOPE -> PLACE -> VALIDATE orchestration."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from statistics import median
from typing import Any, Iterable

from katib.anchoring.config import AnchorConfig
from katib.anchoring.models import AnchorResult, LessonRange, Segment, Span, parse_spans
from katib.anchoring.normalize import normalize
from katib.anchoring.retrieval import (
    build_window_filter,
    fetch_range_context,
    fetch_window_verses,
    fragment_contain_score,
    scoped_search,
)
from katib.anchoring.surah_lengths import get_surah_lengths


@dataclass
class Location:
    surah_id: int | None = None
    start: int | None = None
    end: int | None = None
    confidence: str = "failed"
    review_notes: list[str] = field(default_factory=list)
    conflicting_spoken_numbers: set[int] = field(default_factory=set)


def _payload(point: Any) -> dict[str, Any]:
    return dict(point.payload or {})


def _score(point: Any) -> float:
    return float(point.score or 0.0)


def _rank_is_unique(points: list[Any]) -> bool:
    if not points or _score(points[0]) <= 0.0:
        return False
    return len(points) == 1 or _score(points[0]) > _score(points[1])


def locate_range(
    spans: list[Span],
    client: Any,
    dense_model: Any | None,
    sparse_model: Any,
    surah_lengths: dict[int, int],
    config: AnchorConfig,
) -> Location:
    """Find a defensible surah and provisional search window."""

    candidates: list[tuple[int, int]] = []
    notes: list[str] = []
    quotes = [span for span in spans if span.type == "ayah_quote"]
    if not quotes:
        return Location(review_notes=["no ayah_quote spans were provided"])

    for index, quote in enumerate(quotes):
        compact = normalize(quote.text).replace(" ", "")
        if len(compact) < config.locate_min_fragment_chars:
            notes.append(f"quote {index}: too short to participate in LOCATE")
            continue
        points = scoped_search(client, dense_model, sparse_model, quote.text, None, config)
        if not _rank_is_unique(points):
            notes.append(f"quote {index}: sparse LOCATE result was empty or ambiguous")
            continue
        payload = _payload(points[0])
        try:
            surah_id = int(payload["surah_id"])
            ayah_id = int(payload["ayah_id"])
        except (KeyError, TypeError, ValueError):
            notes.append(f"quote {index}: LOCATE result had invalid Quran coordinates")
            continue
        if surah_id not in surah_lengths or not 1 <= ayah_id <= surah_lengths[surah_id]:
            notes.append(f"quote {index}: LOCATE result was outside Quran bounds")
            continue
        candidates.append((surah_id, ayah_id))

    if not candidates:
        return Location(review_notes=notes or ["no usable LOCATE hits"])

    counts = Counter(surah_id for surah_id, _ in candidates)
    ranked = counts.most_common()
    top_surah, top_count = ranked[0]
    runner_up_count = ranked[1][1] if len(ranked) > 1 else 0
    if top_count - runner_up_count < config.min_dominance:
        notes.append("LOCATE failed: surah vote was tied or weakly dominant")
        return Location(review_notes=notes)

    ayahs = [ayah for surah_id, ayah in candidates if surah_id == top_surah]
    center = float(median(ayahs))
    surviving = [ayah for ayah in ayahs if abs(ayah - center) <= config.outlier_ayah_dist]
    if not surviving:
        notes.append("LOCATE failed: all dominant-surah hits were outliers")
        return Location(review_notes=notes)

    center_ayah = int(round(median(surviving)))
    surah_max = surah_lengths[top_surah]
    start = max(1, center_ayah - config.search_window)
    end = min(surah_max, center_ayah + config.search_window)

    all_spoken = sorted(
        {
            span.spoken_ayah_number
            for span in quotes
            if span.spoken_ayah_number is not None and span.spoken_ayah_number <= surah_max
        }
    )
    invalid_spoken = sorted(
        {
            span.spoken_ayah_number
            for span in quotes
            if span.spoken_ayah_number is not None and span.spoken_ayah_number > surah_max
        }
    )
    for spoken in invalid_spoken:
        notes.append(f"spoken ayah {spoken} is invalid for surah {top_surah} and was ignored")

    valid_spoken = [spoken for spoken in all_spoken if start <= spoken <= end]
    conflicts: set[int] = set()
    if all_spoken and all_spoken[-1] - all_spoken[0] >= config.max_lesson_span:
        conflicts = set(all_spoken)
        notes.append("conflicting spoken ayah numbers exceed the maximum lesson span")
    elif valid_spoken:
        spoken_center = int(round(median(valid_spoken)))
        start = max(1, spoken_center - config.search_window)
        end = min(surah_max, spoken_center + config.search_window)

    spread = max(surviving) - min(surviving)
    confidence = (
        "high"
        if len(surviving) >= 2
        and spread <= config.cluster_agreement_dist
        and not conflicts
        and not config.use_dense_fallback
        else "low"
    )
    return Location(
        surah_id=top_surah,
        start=start,
        end=end,
        confidence=confidence,
        review_notes=notes,
        conflicting_spoken_numbers=conflicts,
    )


def _verse_segment(
    order: int,
    quote: Span,
    payload: dict[str, Any],
    method: str,
    score: float,
    *,
    needs_review: bool = False,
    review_note: str | None = None,
) -> Segment:
    return Segment(
        order=order,
        type="verse",
        verse_key=payload["verse_key"],
        surah_name=payload["surah_name"],
        arabic_text=payload.get("arabic_text"),
        transliteration=payload.get("transliteration"),
        english_translation=payload.get("english_translation"),
        roman_urdu=payload.get("roman_urdu"),
        quoted_fragment=quote.text,
        match_method=method,
        match_score=score,
        needs_review=needs_review,
        review_note=review_note,
    )


def _unanchored_segment(
    order: int,
    quote: Span,
    possible_verse_key: str | None = None,
    match_score: float | None = None,
    review_note: str | None = None,
) -> Segment:
    return Segment(
        order=order,
        type="unanchored_quote",
        quoted_fragment=quote.text,
        possible_verse_key=possible_verse_key,
        match_score=match_score,
        needs_review=True,
        review_note=review_note,
    )


def _record_by_ayah(records: Iterable[Any]) -> dict[int, Any]:
    return {int(record.payload["ayah_id"]): record for record in records}


def place_quotes(
    spans: list[Span],
    location: Location,
    window_verses: list[Any],
    client: Any,
    dense_model: Any | None,
    sparse_model: Any,
    config: AnchorConfig,
) -> list[Segment]:
    """Place each quote independently within the located window."""

    assert location.surah_id is not None
    assert location.start is not None
    assert location.end is not None
    by_ayah = _record_by_ayah(window_verses)
    flt = build_window_filter(location.surah_id, location.start, location.end)
    segments: list[Segment] = []

    for order, span in enumerate(spans):
        if span.type == "commentary":
            segments.append(
                Segment(order=order, type="commentary", text=span.text, needs_review=False)
            )
            continue

        spoken = span.spoken_ayah_number
        if spoken is not None and spoken in by_ayah:
            payload = _payload(by_ayah[spoken])
            conflict = spoken in location.conflicting_spoken_numbers
            segments.append(
                _verse_segment(
                    order,
                    span,
                    payload,
                    "spoken_number",
                    1.0,
                    needs_review=conflict,
                    review_note="conflicting spoken ayah number" if conflict else None,
                )
            )
            continue

        normalized = normalize(span.text)
        eligible = (
            len(normalized.replace(" ", "")) >= config.min_fragment_chars
            and len(normalized.split()) >= config.min_fragment_tokens
        )
        containment = sorted(
            (
                (
                    fragment_contain_score(
                        span.text,
                        str(record.payload.get("transliteration") or ""),
                    ),
                    record,
                )
                for record in window_verses
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        best_contain = containment[0] if containment else None
        second_contain_score = containment[1][0] if len(containment) > 1 else 0.0
        if (
            eligible
            and best_contain is not None
            and best_contain[0] >= config.containment_accept
            and best_contain[0] - second_contain_score >= config.containment_margin
        ):
            segments.append(
                _verse_segment(
                    order,
                    span,
                    _payload(best_contain[1]),
                    "containment",
                    best_contain[0],
                )
            )
            continue

        points = scoped_search(client, dense_model, sparse_model, span.text, flt, config)
        top_score = _score(points[0]) if points else 0.0
        second_score = _score(points[1]) if len(points) > 1 else 0.0
        margin = top_score - second_score
        if config.use_dense_fallback:
            calibrated = config.hybrid_thresholds_calibrated
            accepted = (
                calibrated
                and bool(points)
                and top_score >= config.hybrid_accept
                and margin >= config.hybrid_margin
            )
            if accepted:
                segments.append(
                    _verse_segment(
                        order,
                        span,
                        _payload(points[0]),
                        "windowed_hybrid",
                        top_score,
                        needs_review=True,
                        review_note="dense fallback is advisory",
                    )
                )
                continue
        else:
            calibrated = config.sparse_thresholds_calibrated
            accepted = (
                calibrated
                and bool(points)
                and top_score >= config.sparse_accept
                and margin >= config.sparse_margin
            )
            if accepted:
                segments.append(
                    _verse_segment(
                        order,
                        span,
                        _payload(points[0]),
                        "windowed_sparse",
                        top_score,
                    )
                )
                continue

        possible_key: str | None = None
        possible_score: float | None = None
        if best_contain is not None and best_contain[0] > 0:
            possible_key = _payload(best_contain[1]).get("verse_key")
            possible_score = best_contain[0]
        elif points:
            possible_key = _payload(points[0]).get("verse_key")
            possible_score = top_score
        reason = (
            "sparse thresholds are uncalibrated"
            if not config.use_dense_fallback and not calibrated
            else "quote placement was below threshold or ambiguous"
        )
        segments.append(_unanchored_segment(order, span, possible_key, possible_score, reason))

    return segments


def _ayah_id(segment: Segment) -> int:
    assert segment.verse_key is not None
    return int(segment.verse_key.split(":", maxsplit=1)[1])


def _append_review(segment: Segment, note: str) -> None:
    segment.needs_review = True
    segment.review_note = f"{segment.review_note}; {note}" if segment.review_note else note


def _largest_valid_cluster(segments: list[Segment], max_span: int) -> list[Segment]:
    """Choose the largest deterministic cluster whose inclusive width is capped."""

    ordered = sorted(segments, key=lambda segment: (_ayah_id(segment), segment.order))
    best: list[Segment] = []
    for left in range(len(ordered)):
        cluster: list[Segment] = []
        for right in range(left, len(ordered)):
            if _ayah_id(ordered[right]) - _ayah_id(ordered[left]) + 1 > max_span:
                break
            cluster.append(ordered[right])
        if len(cluster) > len(best):
            best = cluster
        elif len(cluster) == len(best) and cluster and best:
            cluster_width = _ayah_id(cluster[-1]) - _ayah_id(cluster[0])
            best_width = _ayah_id(best[-1]) - _ayah_id(best[0])
            if (cluster_width, _ayah_id(cluster[0])) < (best_width, _ayah_id(best[0])):
                best = cluster
    return best


def validate_sequence(
    segments: list[Segment],
    location: Location,
    config: AnchorConfig,
) -> tuple[LessonRange | None, list[str]]:
    """Flag sequence breaks and derive a bounded range from trusted placements."""

    notes: list[str] = []
    placed = [segment for segment in segments if segment.type == "verse"]

    previous: Segment | None = None
    for segment in sorted(placed, key=lambda item: item.order):
        if previous is not None:
            backward = _ayah_id(previous) - _ayah_id(segment)
            if backward > config.back_ref_slack:
                note = (
                    f"span {segment.order}: backward jump "
                    f"{_ayah_id(previous)}->{_ayah_id(segment)} flagged"
                )
                _append_review(segment, note)
                notes.append(note)
        previous = segment

    trusted = [segment for segment in placed if not segment.needs_review]
    if not trusted:
        notes.append("no trusted verse placements remained after validation")
        return None, notes

    core = _largest_valid_cluster(trusted, config.max_lesson_span)
    core_ids = {id(segment) for segment in core}
    core_lo = min(_ayah_id(segment) for segment in core)
    core_hi = max(_ayah_id(segment) for segment in core)
    for segment in trusted:
        if id(segment) not in core_ids:
            distance = max(core_lo - _ayah_id(segment), _ayah_id(segment) - core_hi, 0)
            kind = "distant placement" if distance > config.sequence_slack else "placement"
            note = f"span {segment.order}: {kind} excluded from lesson range"
            _append_review(segment, note)
            notes.append(note)

    trusted_core = [segment for segment in core if not segment.needs_review]
    if not trusted_core:
        notes.append("no trusted core remained for a lesson range")
        return None, notes

    lo = min(_ayah_id(segment) for segment in trusted_core)
    hi = max(_ayah_id(segment) for segment in trusted_core)
    if hi - lo + 1 > config.max_lesson_span:
        notes.append("trusted placements exceeded the maximum lesson span")
        return None, notes

    surah_name = next(
        (segment.surah_name for segment in trusted_core if segment.surah_name),
        f"Surah {location.surah_id}",
    )
    assert location.surah_id is not None
    return (
        LessonRange(
            surah_id=location.surah_id,
            surah_name=surah_name,
            start_ayah=lo,
            end_ayah=hi,
        ),
        notes,
    )


def _failure_result(spans: list[Span], notes: list[str]) -> dict[str, Any]:
    segments = [
        Segment(order=index, type="commentary", text=span.text, needs_review=False)
        if span.type == "commentary"
        else _unanchored_segment(index, span, review_note="lesson range could not be located")
        for index, span in enumerate(spans)
    ]
    return AnchorResult(
        lesson_range=None,
        anchor_confidence="failed",
        segments=segments,
        context_ayahs=[],
        review_notes=notes,
    ).model_dump()


def anchor_lesson(
    spans: list[dict[str, Any]] | list[Span],
    client: Any,
    dense_model: Any | None,
    sparse_model: Any,
    surah_lengths: dict[int, int] | None = None,
    config: AnchorConfig | None = None,
) -> dict[str, Any]:
    """Anchor tagged transcript spans without any LLM or generative-model call."""

    parsed = parse_spans(spans)
    lengths = surah_lengths or get_surah_lengths()
    settings = config or AnchorConfig()
    if not parsed:
        return _failure_result([], ["empty spans payload"])

    location = locate_range(
        parsed,
        client,
        dense_model,
        sparse_model,
        lengths,
        settings,
    )
    if location.confidence == "failed":
        return _failure_result(parsed, location.review_notes)

    assert location.surah_id is not None
    assert location.start is not None
    assert location.end is not None
    window_verses = fetch_window_verses(
        client,
        location.surah_id,
        location.start,
        location.end,
        settings,
    )
    segments = place_quotes(
        parsed,
        location,
        window_verses,
        client,
        dense_model,
        sparse_model,
        settings,
    )
    lesson_range, validation_notes = validate_sequence(segments, location, settings)
    notes = [*location.review_notes, *validation_notes]

    confidence = location.confidence
    if lesson_range is None:
        confidence = "low"

    context = []
    # Context expansion is intentionally separate and only safe from a trusted,
    # high-confidence range.
    if settings.fetch_full_range and lesson_range is not None and confidence == "high":
        placed_keys = {
            segment.verse_key
            for segment in segments
            if segment.type == "verse" and segment.verse_key is not None
        }
        context = fetch_range_context(
            client,
            lesson_range.surah_id,
            lesson_range.start_ayah,
            lesson_range.end_ayah,
            placed_keys,
            settings,
        )

    return AnchorResult(
        lesson_range=lesson_range,
        anchor_confidence=confidence,
        segments=segments,
        context_ayahs=context,
        review_notes=notes,
    ).model_dump()
