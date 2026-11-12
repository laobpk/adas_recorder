"""Summarize recorded Camera2 request/readback telemetry without modifying a session."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path


def number(row, key, cast=float):
    value = row.get(key, '')
    try:
        return cast(value) if value != '' else None
    except ValueError:
        return None


def stats(values):
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    if not values:
        return None
    def percentile(p):
        index = (len(values)-1)*p
        lo, hi = math.floor(index), math.ceil(index)
        return values[lo] if lo == hi else values[lo]*(hi-index)+values[hi]*(index-lo)
    return {'min': values[0], 'p05': percentile(.05), 'median': percentile(.5),
            'p95': percentile(.95), 'max': values[-1]}


def audit(folder):
    with (folder/'camera_timestamps.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    pairs = [('af_mode', 'requested_af_mode'), ('ae_compensation_steps', 'requested_ae_compensation_steps')]
    return {'session': folder.name, 'frames': len(rows),
            'focus_policy': dict(Counter(r['af_mode'] for r in rows)),
            'focus_state': dict(Counter(r['af_state'] for r in rows)),
            'lens_state': dict(Counter(r['lens_state'] for r in rows)),
            'focus_distance_diopters': stats(number(r, 'focus_distance') for r in rows),
            'ae_mode': dict(Counter(r['ae_mode'] for r in rows)),
            'ae_state': dict(Counter(r['ae_state'] for r in rows)),
            'ae_compensation_steps': dict(Counter(r['ae_compensation_steps'] for r in rows)),
            'ae_step_ev': dict(Counter(r['ae_compensation_step_ev'] for r in rows)),
            'exposure_ms': stats((number(r, 'exposure_time_ns') or float('nan'))/1e6 for r in rows),
            'iso': stats(number(r, 'sensitivity_iso') for r in rows),
            'request_readback_mismatches': {actual: sum(r[actual] != r[requested] for r in rows)
                                            for actual, requested in pairs}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sessions', nargs='+', type=Path)
    print(json.dumps([audit(p) for p in parser.parse_args().sessions], ensure_ascii=False, indent=2))
