"""Add a floating ADAS-mode link to generated replay pages (idempotent)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = ('20261106_commute', '20261107_ldw_shadow', '20261108_ldw_state',
         '20261111_run_demo/20261106_073531')
LINK = ('<a href="/adas/" style="position:fixed;right:18px;bottom:18px;z-index:99;padding:10px 16px;'
        'background:#1f7a4d;color:#fff;border-radius:8px;text-decoration:none;font:15px system-ui;'
        'box-shadow:0 2px 8px rgba(0,0,0,.4)">ADAS 模式</a>')


def main():
    for name in PAGES:
        path = ROOT / 'reports' / name / 'index.html'
        if not path.is_file():
            print('missing', name)
            continue
        text = path.read_text(encoding='utf-8')
        if 'ADAS 模式' in text:
            print('already', name)
            continue
        text = text.replace('</body>', LINK + '</body>', 1) if '</body>' in text else text + LINK
        path.write_text(text, encoding='utf-8')
        print('patched', name)


if __name__ == '__main__':
    main()
