"""Cluster speed-limit OCR detections into sign events with a majority vote."""
import argparse
import json
from pathlib import Path

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261111_speed_signs'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    parser.add_argument('--gap', type=float, default=8.0)
    parser.add_argument('--radius', type=float, default=140.0)
    args = parser.parse_args()
    out = OUT / args.session
    rows = json.loads((out / 'candidates.json').read_text(encoding='utf-8'))
    ocr = {item['file']: item['text'] for item in json.loads((out / 'ocr.json').read_text(encoding='utf-8-sig'))}
    import re
    hits = []
    for row in rows:
        text = ocr.get(row['crop'], '')
        numbers = re.findall(r'\d{2,3}', text.replace(' ', ''))
        if numbers and 5 <= int(numbers[0]) <= 200:
            x1, y1, x2, y2 = row['box']
            hits.append({'time': row['time'], 'value': int(numbers[0]), 'ocr': text,
                         'box': row['box'], 'cx': (x1 + x2) / 2, 'cy': (y1 + y2) / 2})
    hits.sort(key=lambda item: item['time'])
    clusters = []
    for hit in hits:
        for cluster in clusters:
            last = cluster[-1]
            if hit['time'] - last['time'] <= args.gap and abs(hit['cx'] - last['cx']) <= args.radius and abs(hit['cy'] - last['cy']) <= args.radius:
                cluster.append(hit)
                break
        else:
            clusters.append([hit])
    events = []
    for cluster in clusters:
        votes = {}
        for hit in cluster:
            votes[hit['value']] = votes.get(hit['value'], 0) + 1
        value, count = max(votes.items(), key=lambda item: item[1])
        widths = sorted(hit['box'][2] - hit['box'][0] for hit in cluster)
        width = widths[len(widths) // 2]
        confidence = 'high' if width >= 26 or count >= 2 else 'low'
        events.append({'start': cluster[0]['time'], 'end': cluster[-1]['time'], 'value': value,
                       'votes': count, 'samples': len(cluster), 'voteCounts': votes, 'widthPx': width,
                       'confidence': confidence,
                       'ocr': sorted({hit['ocr'].strip() for hit in cluster})})
    (out / 'events.json').write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'hits': len(hits), 'clusters': len(events),
                      'high': sum(1 for event in events if event['confidence'] == 'high')}, ensure_ascii=False))
    for event in events:
        print(f"{event['start']:7.1f}-{event['end']:7.1f}  {event['value']:3d}{'*' if event['confidence'] == 'high' else ' '}  "
              f"w{event['widthPx']:3d}  votes {event['votes']}/{event['samples']}  {event['voteCounts']}  {event['ocr']}")


if __name__ == '__main__':
    main()
