"""Two-layer speed-limit evidence.

recognizedValue is what the OCR/投票 currently supports inside a window; applicableLimit
is deliberately None until lane/road applicability is verified. Callers must not turn the
recognized value into a driving limit on their own.
"""
DEFAULT_REASON = 'lane_assignment_unverified'


def evidence(hits, start, end, reason=DEFAULT_REASON):
    selected = [hit for hit in hits
                if start <= hit.get('time', -1) <= end and hit.get('value')]
    if not selected:
        return {'window': [start, end], 'recognizedValue': None, 'candidates': [],
                'applicableLimit': None, 'applicability': 'unknown', 'reason': 'no_readings'}
    weighted, votes, widths, times = {}, {}, {}, {}
    for hit in selected:
        value = int(hit['value'])
        width = float(hit.get('width', 0))
        weighted[value] = weighted.get(value, 0.0) + width
        votes[value] = votes.get(value, 0) + 1
        widths[value] = max(widths.get(value, 0.0), width)
        times.setdefault(value, []).append(round(float(hit['time']), 3))
    candidates = [{'value': value, 'votes': votes[value], 'widthPx': widths[value],
                   'weight': round(weighted[value], 1), 'sourceTimes': sorted(times[value])}
                  for value in weighted]
    candidates.sort(key=lambda item: (item['weight'], item['votes'], item['widthPx']), reverse=True)
    return {'window': [start, end], 'recognizedValue': candidates[0]['value'],
            'candidates': candidates, 'applicableLimit': None,
            'applicability': 'unknown', 'reason': reason}


def from_fast_scan(rows, ocr, start, end):
    """Build hits from fast_candidates.json + fast_ocr.json style data."""
    import re
    hits = []
    for row in rows:
        text = ocr.get(row['crop'], '')
        numbers = re.findall(r'\d{2,3}', text.replace(' ', ''))
        if not numbers:
            continue
        value = int(numbers[0])
        if 5 <= value <= 200:
            hits.append({'time': row['time'], 'value': value, 'width': row.get('width', 0), 'ocr': text})
    return evidence(hits, start, end)


REPLAY_WINDOW_S = 2.5


def for_replay(fast_timeline, legacy_timeline, time):
    """Show completed OCR tracks near the playhead as readings, with unknown applicability."""
    start = max(0.0, time - REPLAY_WINDOW_S)
    for source, timeline in (('fast_scan', fast_timeline), ('legacy_scan', legacy_timeline)):
        hits = []
        for event in timeline:
            end = event.get('end', event['t'])
            if not start <= end <= time:
                continue
            hits.append({'time': end, 'value': event['value'], 'width': event.get('widthPx', 0)})
        if hits:
            result = evidence(hits, start, time)
            # The offline scan has already merged per-track OCR observations.
            result['source'] = source
            return result
    return evidence([], start, time)
