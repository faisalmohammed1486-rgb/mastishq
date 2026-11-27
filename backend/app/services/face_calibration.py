"""Threshold calibration utilities using genuine and impostor similarity scores."""

from app.schemas.people import ThresholdEvaluationPoint, ThresholdEvaluationResponse


def evaluate_threshold_calibration(
    *,
    genuine_scores: list[float],
    impostor_scores: list[float],
    candidate_thresholds: list[float] | None = None,
) -> ThresholdEvaluationResponse:
    """Evaluate FAR, FRR, TAR, accuracy, and F1 across candidate thresholds.

    Selects the threshold minimizing |FAR - FRR| (Equal Error Rate neighborhood),
    breaking ties toward higher F1 and stricter threshold against false accepts.
    """
    thresholds = sorted(
        candidate_thresholds
        if candidate_thresholds
        else [round(0.20 + 0.05 * idx, 2) for idx in range(13)]
    )

    total_gen = len(genuine_scores)
    total_imp = len(impostor_scores)
    total = total_gen + total_imp

    evaluations: list[ThresholdEvaluationPoint] = []
    best_threshold = thresholds[0]
    best_key: tuple[float, float, float] = (float("inf"), 0.0, 0.0)

    for thresh in thresholds:
        tp = sum(1 for s in genuine_scores if s >= thresh)
        fn = total_gen - tp
        fp = sum(1 for s in impostor_scores if s >= thresh)
        tn = total_imp - fp

        far = fp / total_imp if total_imp else 0.0
        frr = fn / total_gen if total_gen else 0.0
        tar = tp / total_gen if total_gen else 0.0
        accuracy = (tp + tn) / total if total else 0.0
        denom = (2 * tp) + fp + fn
        f1 = (2 * tp) / denom if denom > 0 else 0.0

        point = ThresholdEvaluationPoint(
            threshold=round(thresh, 4),
            false_accept_rate=round(far, 4),
            false_reject_rate=round(frr, 4),
            true_accept_rate=round(tar, 4),
            accuracy=round(accuracy, 4),
            f1_score=round(f1, 4),
        )
        evaluations.append(point)

        eer_gap = abs(far - frr)
        rank_key = (eer_gap, -f1, -thresh)
        if rank_key < best_key:
            best_key = rank_key
            best_threshold = point.threshold

    return ThresholdEvaluationResponse(
        recommended_threshold=best_threshold,
        min_eer_gap=round(best_key[0], 4),
        evaluations=evaluations,
    )
