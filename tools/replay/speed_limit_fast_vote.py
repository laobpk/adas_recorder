"""Vote the fast-scan crops into a speed-limit timeline."""
import argparse
import json
import re

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261111_speed_signs'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='20261106_073531')
    args = parser.parse_args()
    out = OUT / args.session
    rows = json.loads((out / 'fast_candidates.json').read_text(encoding='utf-8'))
    ocr = {item['file']: item['text'] for item in json.loads((out / 'fast_ocr.json').read_text(encoding='utf-8-sig'))}
    hits = []
    for row in rows:
        text = ocr.get(row['crop'], '')
        numbers = re.findall(r'\d{2,3}', text.replace(' ', ''))
        if not numbers:
            continue
        value = int(numbers[0])
        if not 5 <= value <= 200:
            continue
        x1, y1, x2, y2 = row['box']
        hits.append({'time': row['time'], 'value': value, 'width': row['width'], 'ocr': text,
                     'cx': (x1 + x2) / 2, 'cy': (y1 + y2) / 2})
    hits.sort(key=lambda item: item['time'])
    clusters = []
    for hit in hits:
        placed = False
        for cluster in clusters:
            last = cluster[-1]
            if hit['time'] - last['time'] <= 3.0 and abs(hit['cx'] - last['cx']) <= 110 and abs(hit['cy'] - last['cy']) <= 110:
                cluster.append(hit)
                placed = True
                break
        if not placed:
            clusters.append([hit])
    timeline = []
    for cluster in clusters:
        weighted = {}
        for hit in cluster:
            weighted[hit['value']] = weighted.get(hit['value'], 0) + hit['width']
        value, weight = max(weighted.items(), key=lambda item: item[1])
        votes = sum(1 for hit in cluster if hit['value'] == value)
        width = max(hit['width'] for hit in cluster)
        if votes < 2 and width < 26:
            continue
        timeline.append({'t': round(cluster[0]['time'], 3), 'value': value, 'votes': votes,
                         'widthPx': width, 'end': round(cluster[-1]['time'], 3),
                         'samples': len(cluster)})
    timeline.sort(key=lambda item: item['t'])
    merged = []
    for entry in timeline:
        if merged and entry['value'] == merged[-1]['value'] and entry['t'] - merged[-1]['t'] <= 5:
            continue
        merged.append(entry)
    (out / 'fast_timeline.json').write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'hits': len(hits), 'clusters': len(clusters), 'timeline': len(merged)}, ensure_ascii=False))
    for entry in merged[:30]:
        print(f"{entry['t']:8.1f}  {entry['value']:3d}  votes {entry['votes']}  w{entry['widthPx']}")


if __name__ == '__main__':
    main()
