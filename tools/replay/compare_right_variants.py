"""Compare right-boundary calibration variants on the same session.

Variants: default, the manual click at 341 s (current file), and the automatic fit at
the hug moment (336.684 s). For each variant the same LDW state machine runs and the
event/status counts are compared.
"""
import json
from pathlib import Path

import hug_boundary as hb
import shadow_ldw as sl

OUT = hb.ROOT / 'reports/20261111_calibration_compare'
SESSION_FILE = hb.ROOT / 'calibration/sessions/20261106_073531.json'


def run(lines, records, speeds):
    frames = []
    for time, rows in records:
        speed = sl.speed_at(speeds, time)
        sides = {side: sl.side_state(rows, side, lines[side], speed) for side in sl.SIDES}
        frames.append({'time': round(time, 3),
                       'distance': {side: sides[side]['distancePx'] for side in sl.SIDES},
                       'sides': sides, 'status': sl.frame_status(sides)})
    events = sl.build_events(frames)
    status = {}
    for frame in frames:
        status[frame['status']] = status.get(frame['status'], 0) + 1
    return {'events': len(events), 'bySide': {side: sum(1 for e in events if e['side'] == side) for side in sl.SIDES},
            'status': status, 'eventsDetail': events}


def main():
    records = hb.load_rows()
    speeds = sl.load_speeds()
    current = json.loads(SESSION_FILE.read_text(encoding='utf-8'))
    rows_by_time = dict(records)
    hug_time = min(rows_by_time, key=lambda value: abs(value - 336.684))
    auto_fit, reason = sl.fit_side(rows_by_time[hug_time], sl.SIDES['right'], 'right')
    if auto_fit is None:
        raise SystemExit(f'right fit failed at hug moment: {reason}')

    variants = {
        'default': {'left': current['left'], 'right': sl.SIDES['right']},
        'click-341-snapped': {'left': current['left'], 'right': current['right']},
        'auto-336.684': {'left': current['left'],
                         'right': {'slope': auto_fit['slope'], 'intercept': auto_fit['intercept']}},
    }
    result = {}
    for name, lines in variants.items():
        data = run(lines, records, speeds)
        result[name] = {
            'rightLine': {'slope': round(lines['right']['slope'], 4), 'intercept': round(lines['right']['intercept'], 4)},
            'events': data['events'], 'bySide': data['bySide'], 'status': data['status'],
            'rightHugEvents': [e for e in data['eventsDetail'] if e['side'] == 'right' and 330 <= e['start'] <= 345],
        }
    (OUT / 'right-variants.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({name: {'events': value['events'], 'bySide': value['bySide'],
                             'near': value['status'].get('near'), 'unknown': value['status'].get('unknown')}
                      for name, value in result.items()}, ensure_ascii=False, indent=1))
    print('auto fit at hug', round(hug_time, 3), auto_fit)


if __name__ == '__main__':
    main()
