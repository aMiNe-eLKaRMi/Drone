"""Resolve the sortie planning ceiling without changing battery safety gates."""
import math


def resolve_sortie_flight_budget(environment_id, *, test_mode=False,
                                 configured=None, override=None):
    """Use a battery-calibrated Saada ceiling; keep test runs explicitly bounded."""
    if override not in (None, ''):
        try:
            budget = float(override)
        except (TypeError, ValueError) as exc:
            raise ValueError('SAADA_SORTIE_FLIGHT_BUDGET_S must be numeric') from exc
    elif test_mode:
        budget = min(float(configured or 600.0), 600.0)
    elif environment_id == 'residence_saada':
        # The preflight estimate over-predicts armed time by ~1.9x (run
        # 134353: 921 s estimated, 492 s armed at the return trigger), so the
        # former 1,600 s ceiling still ended sorties at 50-65 % battery. With
        # SIM_BAT_DRAIN=1200 s, 2,200 s of estimate (~1,180 s armed) lets the
        # reserve-aware battery gate end the sortie, as specified (15 %
        # nominal, raised for the live return reserve). The battery,
        # return-reserve, watchdog and landing gates remain authoritative;
        # unvisited selected points stay pending for the next sortie.
        budget = 2200.0
    else:
        budget = float(configured or 600.0)
    if not math.isfinite(budget) or budget <= 45:
        raise ValueError('Sortie flight budget must be finite and greater than 45 seconds')
    if test_mode and budget > 600:
        raise ValueError('Test mode sortie budget may not exceed 600 seconds')
    return budget
