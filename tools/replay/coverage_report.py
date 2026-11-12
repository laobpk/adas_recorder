"""Coverage report: how many frames each stage actually uses, with two denominators."""
import json
from pathlib import Path

import hug_boundary as hb

OUT = hb.ROOT / 'reports/20261107_coverage'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ldw = [json.loads(line) for line in (hb.ROOT / 'reports/20261107_ldw_shadow/frames.jsonl').read_text(encoding='utf-8').splitlines()]
    fcw = [json.loads(line) for line in (hb.ROOT / 'reports/20261107_fcw_shadow/frames.jsonl').read_text(encoding='utf-8').splitlines()]
    total = len(ldw)
    both = sum(1 for f in ldw if f['distance']['left'] is not None and f['distance']['right'] is not None)
    left = sum(1 for f in ldw if f['distance']['left'] is not None)
    right = sum(1 for f in ldw if f['distance']['right'] is not None)
    judged = sum(1 for f in ldw if f['distance']['left'] is not None or f['distance']['right'] is not None)
    lead = sum(1 for f in fcw if f['lead'] is not None)
    ttc = sum(1 for f in fcw if f['ttc'] is not None)
    report = {
        'session': '20261106_073531',
        'frames': total,
        'stage': {
            'laneLeftFit': {'frames': left, 'ofTotal': round(left / total, 3)},
            'laneRightFit': {'frames': right, 'ofTotal': round(right / total, 3)},
            'laneBothFits': {'frames': both, 'ofTotal': round(both / total, 3)},
            'laneAnyFit': {'frames': judged, 'ofTotal': round(judged / total, 3)},
            'leadVehicle': {'frames': lead, 'ofTotal': round(lead / total, 3)},
            'ttcComputed': {'frames': ttc, 'ofTotal': round(ttc / total, 3)},
        },
        'note': 'two denominators: of all recorded frames, and of the frames the stage could evaluate; percentages on evaluated frames must not be quoted as session-wide accuracy',
    }
    (OUT / 'coverage.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
