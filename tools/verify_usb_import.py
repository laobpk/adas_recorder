"""Verify existing local session copies against USB device; never change phone data."""
import argparse
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from audit_camera_controls import audit


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    import av
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--adb', required=True)
    parser.add_argument('--serial', required=True)
    parser.add_argument('sessions', nargs='+')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    records = []
    for sid in args.sessions:
        if not re.fullmatch(r'\d{8}_\d{6}', sid):
            raise ValueError('Invalid session ID')
        folder = args.workspace/sid
        remote = f'/sdcard/Android/data/com.example.adasrecorder/files/ADAS/{sid}'
        raw = subprocess.check_output([args.adb, '-s', args.serial, 'shell', 'sha256sum', remote+'/*'], text=True)
        expected = {}
        for line in raw.splitlines():
            digest, path = line.split(maxsplit=1)
            if not re.fullmatch('[0-9a-f]{64}', digest) or not path.startswith(remote+'/'):
                raise ValueError('Unexpected remote checksum output')
            expected[Path(path).name] = digest
        local_names = {p.name for p in folder.iterdir() if p.is_file()}
        if local_names != set(expected):
            raise ValueError('Local/remote file set differs')
        files = []
        for name,digest in expected.items():
            actual = sha256(folder/name)
            if actual != digest:
                raise ValueError(f'Checksum mismatch: {sid}/{name}')
            files.append({'name': name, 'bytes': (folder/name).stat().st_size, 'sha256': actual})
        controls = audit(folder)
        with (folder/'camera_timestamps.csv').open(newline='',encoding='utf-8') as stream:
            requested = Counter(row['requested_focus_distance'] for row in csv.DictReader(stream))
        with av.open(str(folder/'camera.mp4')) as container:
            video = container.streams.video[0]
            first = next(container.decode(video=0))
            first.to_image().save(args.output/f'{sid}-first.jpg')
            media = {'width': video.width, 'height': video.height, 'durationSeconds': float(video.duration*video.time_base),
                     'frameRate': float(video.average_rate), 'declaredFrames': video.frames, 'firstFrameDecoded': True,
                     'validation': 'Container and first frame only; not a full decode audit'}
        metadata = json.loads((folder/'session.json').read_text(encoding='utf-8'))
        record = {'session': sid, 'status': metadata['status'], 'files': files,
                  'controls': controls, 'requestedFocusDiopters': dict(requested), 'video': media}
        records.append(record)
        print(json.dumps({'session':sid,'verifiedFiles':len(files),'status':metadata['status'],
                          'video':media,'requestedFocus':dict(requested),
                          'actualFocus':controls['focus_distance_diopters'],
                          'exposureSteps':controls['ae_compensation_steps']},ensure_ascii=False),flush=True)
    (args.output/'verification.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
