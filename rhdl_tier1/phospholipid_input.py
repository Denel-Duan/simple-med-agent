"""Align complete user recipes with the phospholipid ordering in the source table."""
import math


def normalize_phospholipid_input(row):
    """Move identity/amount pairs together; preserve incomplete recipes unchanged.

    All 610 source recipes use descending phospholipid ratio, with name as the
    deterministic tie-breaker. This is an input convention, not addition order.
    Counts, totals, cargo slots, process fields, and original caller data are kept.
    """
    result = dict(row)
    pairs = []
    for slot in ('primary','secondary','tertiary'):
        name = row.get(f'phos_{slot}_type')
        if name is None or str(name).strip() in ('','not_reported'):
            return result
        amount = row.get(f'phos_{slot}_ratio')
        try:
            value = float(amount)
        except (TypeError,ValueError):
            return result
        if not math.isfinite(value) or value < 0:
            return result
        # Inconsistent absent-component input is left to existing validation.
        if str(name).strip() == 'none' and value != 0:
            return result
        pairs.append((name,amount,value))
    pairs.sort(key=lambda pair:(str(pair[0]).strip()=='none',-pair[2],str(pair[0]).strip().casefold()))
    for slot,(name,amount,_) in zip(('primary','secondary','tertiary'),pairs):
        result[f'phos_{slot}_type'] = name
        result[f'phos_{slot}_ratio'] = amount
    return result
