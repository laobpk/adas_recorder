"""Latency statistics for the shadow LDW events.

For each event (a run of frames with the line within 30 px of the tire edge):
- duration: start to end;
- lead time: how long before the event the line was still farther than 60 px;
- approach rate: px per second while it moved from 60 px to 30 px;
- hug comparison: for events near the two hug moments, event start minus the recorded
  tire-on-line time (negative = the warning came before the tire reached the line).
"""
import json
from statistics import median

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261108_latency'
CAUTION_PX = 60.0
LOOKBACK_S = 15.0
HUGS = {'left': 209.577, 'right': 336.684}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    frames = [json.loads(line) for line in (hb.ROOT / 'reports/20261108_ldw_state/frames.jsonl').read_text(encoding='utf-8').splitlines()]
    events = json.loads((hb.ROOT / 'reports/20261108_ldw_state/events.json').read_text(encoding='utf-8'))['events']
    frames.sort(key=lambda frame: frame['time'])

    rows = []
    for event in events:
        side = event['side']
        start = event['start']
        index = min(range(len(frames)), key=lambda i: abs(frames[i]['time'] - start))
        lead = None
        caution_index = None
        for back in range(index, -1, -1):
            frame = frames[back]
            if start - frame['time'] > LOOKBACK_S:
                break
            value = frame['distance'][side]
            if value is None:
                break
            if back < index and frames[back+1]['time'] - frame['time'] > 1.6:
                break
            if value > CAUTION_PX:
                caution_index = back
                break
        if caution_index is not None and caution_index < index:
            lead = round(start - frames[caution_index]['time'], 2)
        approach = None
        if lead and lead > 0:
            first = frames[caution_index]['distance'][side]
            if first is not None:
                approach = round((first - frames[index]['distance'][side]) / lead, 1)
        row = {'side': side, 'start': start, 'end': event['end'],
               'durationS': round(event['end'] - event['start'], 2),
               'minDistancePx': event['minDistancePx'],
               'leadS': lead, 'approachPxPerS': approach}
        for hug_side, hug_time in HUGS.items():
            if hug_side == side and abs(start - hug_time) <= 20:
                row['hugReferenceS'] = hug_time
                row['startMinusHugS'] = round(start - hug_time, 2)
        rows.append(row)

    durations = [row['durationS'] for row in rows]
    leads = [row['leadS'] for row in rows if row['leadS']]
    rates = [row['approachPxPerS'] for row in rows if row['approachPxPerS']]
    summary = {
        'scope': 'latency of shadow LDW events; no ground truth beyond the two hug moments',
        'cautionPx': CAUTION_PX, 'events': len(rows),
        'durationS': {'median': median(durations), 'p90': sorted(durations)[int(0.9 * (len(durations) - 1))], 'max': max(durations)},
        'leadS': {'count': len(leads), 'median': median(leads) if leads else None,
                  'p10': sorted(leads)[int(0.1 * (len(leads) - 1))] if leads else None,
                  'max': max(leads) if leads else None},
        'approachPxPerS': {'count': len(rates), 'median': median(rates) if rates else None},
        'hugComparisons': [row for row in rows if 'startMinusHugS' in row],
        'rows': rows,
    }
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: summary[key] for key in ('events', 'durationS', 'leadS', 'approachPxPerS')}, ensure_ascii=False, indent=1))
    print('hug', json.dumps(summary['hugComparisons'], ensure_ascii=False))


if __name__ == '__main__':
    main()
