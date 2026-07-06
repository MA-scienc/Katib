"""Tunable configuration for the deterministic verse-anchoring stage."""

from __future__ import annotations

from pydantic import BaseModel, Field

MAX_AYAH_GLOBAL = 286


class AnchorConfig(BaseModel):
    """All knobs for LOCATE -> SCOPE -> PLACE -> VALIDATE.

    Sparse scores are collection-dependent and are not normalized. The zero
    defaults deliberately mean "uncalibrated": sparse retrieval may propose a
    verse, but it cannot create a trusted placement until both sparse thresholds
    are set to positive values from real transcript measurements.
    """

    collection_name: str = "quran_hybrid"
    dense_vector_name: str = "meaning_dense"
    sparse_vector_name: str = "phonetic_sparse"

    # Deliberate divergence from the original hybrid spec: transliteration BM25
    # is the primary signal. The meaning vector contains unreliable Roman Urdu.
    use_dense_fallback: bool = False

    prefetch_limit: int = Field(15, ge=1)
    query_limit: int = Field(5, ge=2)
    scroll_page: int = Field(64, ge=1)

    search_window: int = Field(15, ge=1)
    outlier_ayah_dist: int = Field(20, ge=0)
    cluster_agreement_dist: int = Field(15, ge=0)
    min_dominance: int = Field(1, ge=1)
    locate_min_fragment_chars: int = Field(4, ge=1)

    sparse_accept: float = Field(0.0, ge=0.0)
    sparse_margin: float = Field(0.0, ge=0.0)
    hybrid_accept: float = Field(0.0, ge=0.0)
    hybrid_margin: float = Field(0.0, ge=0.0)
    containment_accept: float = Field(0.6, ge=0.0, le=1.0)
    containment_margin: float = Field(0.08, gt=0.0, le=1.0)
    min_fragment_chars: int = Field(6, ge=1)
    min_fragment_tokens: int = Field(2, ge=1)

    max_lesson_span: int = Field(15, ge=1)
    sequence_slack: int = Field(2, ge=0)
    back_ref_slack: int = Field(1, ge=0)

    # Deliberate divergence from the original inline-context spec.
    fetch_full_range: bool = True

    @property
    def sparse_thresholds_calibrated(self) -> bool:
        """Whether sparse scores are allowed to create trusted placements."""

        return self.sparse_accept > 0.0 and self.sparse_margin > 0.0

    @property
    def hybrid_thresholds_calibrated(self) -> bool:
        """Whether hybrid scores have explicit, non-zero calibration."""

        return self.hybrid_accept > 0.0 and self.hybrid_margin > 0.0
