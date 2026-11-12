"""Track speed-limit sign candidates across frames and vote per track.

Clustering by fixed distance mixes signs on the same gantry; tracking keeps one box
identity over time, so each physical sign gets its own vote even when two signs sit
side by side and move at different speeds.
"""
import argparse
import json
import re

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261111_speed_signs'


def centre(box):
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


def size(box):
    return (box[2] - box[0], box[3] - box[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--gap', type=float, default=1.6)
    parser.add_argument('--distance', type=float, default=90.0)
    parser.add_argument('--ratio', type=float, default=0.65)
    args = parser.parse_args()
    out = OUT / args.session
    rows = json.loads((out / 'candidates.json').read_text(encoding='utf-8'))
    ocr = {item['file']: item['text'] for item in json.loads((out / 'ocr.json').read_text(encoding='utf-8-sig'))}
    dense = out / 'dense_candidates.json'
    dense_ocr = out / 'dense_ocr.json'
    if dense.is_file() and dense_ocr.is_file():
        rows += json.loads(dense.read_text(encoding='utf-8'))
        ocr.update({item['file']: item['text']
                    for item in json.loads(dense_ocr.read_text(encoding='utf-8-sig'))})
    hits = []
    for row in rows:
        text = ocr.get(row['crop'], '')
        numbers = re.findall(r'\d{2,3}', text.replace(' ', ''))
        cx, cy = centre(row['box'])
        w, h = size(row['box'])
        hits.append({'time': row['time'], 'box': row['box'], 'cx': cx, 'cy': cy, 'w': w, 'h': h,
                     'value': int(numbers[0]) if numbers and 5 <= int(numbers[0]) <= 200 else None,
                     'ocr': text})
    hits.sort(key=lambda item: item['time'])

    tracks = []
    for hit in hits:
        best, best_distance = None, None
        for track in tracks:
            last = track[-1]
            if hit['time'] - last['time'] > args.gap:
                continue
            distance = ((hit['cx'] - last['cx']) ** 2 + (hit['cy'] - last['cy']) ** 2) ** 0.5
            if distance > args.distance:
                continue
            ratio = hit['w'] / max(1.0, last['w'])
            if not args.ratio <= ratio <= 1 / args.ratio:
                continue
            if best_distance is None or distance < best_distance:
                best, best_distance = track, distance
        if best is None:
            tracks.append([hit])
        else:
            best.append(hit)

    events = []
    for track in tracks:
        values = [hit['value'] for hit in track if hit['value']]
        if not values:
            continue
        votes = {}
        for value in values:
            votes[value] = votes.get(value, 0) + 1
        value, count = max(votes.items(), key=lambda item: item[1])
        widths = sorted(hit['w'] for hit in track)
        width = widths[len(widths) // 2]
        confidence = 'high' if count >= 2 or width >= 26 else 'low'
        events.append({'start': track[0]['time'], 'end': track[-1]['time'], 'frames': len(track),
                       'value': value, 'votes': count, 'voteCounts': votes, 'widthPx': width,
                       'confidence': confidence,
                       'cx': sum(hit['cx'] for hit in track) / len(track),
                       'cy': sum(hit['cy'] for hit in track) / len(track),
                       'ocr': sorted({hit['ocr'].strip() for hit in track if hit['ocr'].strip()})})
    events = [event for event in events if event['confidence'] == 'high' and event['votes'] >= 2]
    events.sort(key=lambda item: item['votes'], reverse=True)
    kept = []
    for event in events:
        if any(not (event['end'] < other['start'] - 1.0 or event['start'] > other['end'] + 1.0) for other in kept):
            continue
        kept.append(event)
    kept.sort(key=lambda item: item['start'])
    timeline = []
    for event in kept:
        if timeline and event['value'] == timeline[-1]['value'] and event['start'] - timeline[-1]['t'] <= 5:
            continue
        timeline.append({'t': round(event['start'], 3), 'value': event['value'], 'votes': event['votes'],
                         'widthPx': event['widthPx'], 'end': round(event['end'], 3)})
    (out / 'tracks.json').write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding='utf-8')
    (out / 'timeline.json').write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'tracks': len(tracks), 'events': len(kept), 'timeline': len(timeline)}, ensure_ascii=False))
    for entry in timeline:
        print(f"{entry['t']:8.1f}  {entry['value']:3d}  votes {entry['votes']}  w{entry['widthPx']}")


if __name__ == '__main__':
    main()
