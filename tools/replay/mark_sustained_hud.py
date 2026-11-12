"""Backfill crossedSustained into existing HUD json files (no re-inference)."""
import json
from pathlib import Path

import build_hud
import hug_boundary as hb

ROOT = hb.ROOT / 'reports/20261111_hud'


def main():
    for folder in sorted(path for path in ROOT.iterdir() if path.is_dir()):
        hud = folder / 'hud.json'
        if not hud.is_file():
            continue
        data = json.loads(hud.read_text(encoding='utf-8'))
        build_hud.mark_sustained(data['frames'])
        hud.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        crossed = sum(1 for frame in data['frames']
                      for side in frame.get('ldw', {}).values() if side.get('crossedSustained'))
        print('updated', folder.name, 'sustainedFrames', crossed)


if __name__ == '__main__':
    main()
