"""Per-session quick calibration from one left-hug and one right-hug frame.

The default corridor was measured on 2026-11-06 and loses ~10-25 px when reused on
another day. This script rebuilds both boundaries from frames of the current session
(the line nearest each default boundary at the hug moment) and writes a session file
that shadow_ldw picks up automatically.
"""
import argparse
import json
from pathlib import Path

import hug_boundary as hb
import shadow_ldw as sl

OUT = hb.ROOT / 'calibration/sessions'


def fit_at(rows, side, prior):
    fit, reason = sl.fit_side(rows, prior, side)
    if fit is None:
        raise SystemExit(f'{side}: cannot fit at this time ({reason})')
    return fit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default=None, help='session directory name (default: current hb.SESSION)')
    parser.add_argument('--left', type=float, required=True, help='source seconds of the left hug frame')
    parser.add_argument('--right', type=float, required=True, help='source seconds of the right hug frame')
    parser.add_argument('--output', type=Path, default=None)
    parser.add_argument('--force', action='store_true', help='write even if the fitted line drifts more than 20 px from the default')
    args = parser.parse_args()
    session = hb.SESSION if args.session is None else hb.ROOT.parent / args.session
    origin_rows = hb.load_rows() if session == hb.SESSION else None
    if origin_rows is None:
        raise SystemExit('this tool currently needs the session lane rows (11-06 build)')
    rows_by_time = dict(origin_rows)
    left_time = min(rows_by_time, key=lambda value: abs(value - args.left))
    right_time = min(rows_by_time, key=lambda value: abs(value - args.right))
    left = fit_at(rows_by_time[left_time], 'left', sl.SIDES['left'])
    right = fit_at(rows_by_time[right_time], 'right', sl.SIDES['right'])

    def drift(line, prior, time):
        return round(sum(abs((line['slope'] - prior['slope']) * y + (line['intercept'] - prior['intercept']))
                         for y in hb.ROWS) / len(hb.ROWS) * 1280, 1)

    left_drift = drift(left, sl.SIDES['left'], left_time)
    right_drift = drift(right, sl.SIDES['right'], right_time)
    if max(left_drift, right_drift) > 20 and not args.force:
        raise SystemExit(f'fitted line drifts {left_drift}px (left) / {right_drift}px (right) from the default; '
                         'the fit probably grabbed another line. Use --force only after checking the frame.')

    data = {
        'session': session.name,
        'source': 'per-session hug frames',
        'left': {'slope': round(left['slope'], 4), 'intercept': round(left['intercept'], 4),
                 'sourceSeconds': round(left_time, 3), 'residual': round(left['residual'], 4),
                 'driftFromDefaultPx': left_drift},
        'right': {'slope': round(right['slope'], 4), 'intercept': round(right['intercept'], 4),
                  'sourceSeconds': round(right_time, 3), 'residual': round(right['residual'], 4),
                  'driftFromDefaultPx': right_drift},
        'metricValidated': False,
        'notes': ['image-space only', 'one frame per side; assumes the tire edge was on the line'],
    }
    output = args.output or (OUT / f'{session.name}.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(data, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
