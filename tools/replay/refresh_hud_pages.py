"""Regenerate the static HUD pages from the template without re-running inference."""
from pathlib import Path

import hug_boundary as hb

ROOT = hb.ROOT / 'reports/20261111_hud'


def main():
    template = (hb.ROOT / 'tools/replay/hud_template.html').read_text(encoding='utf-8')
    for folder in sorted(path for path in ROOT.iterdir() if path.is_dir()):
        hud = folder / 'hud.json'
        if not hud.is_file():
            continue
        import json
        session = json.loads(hud.read_text(encoding='utf-8'))['session']
        (folder / 'index.html').write_text(template.replace('SESSION_ID', session), encoding='utf-8')
        print('refreshed', folder.name, session)


if __name__ == '__main__':
    main()
