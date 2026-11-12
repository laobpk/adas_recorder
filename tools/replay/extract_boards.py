"""Extract detected checkerboards from a recorder session into a saved revision."""
import argparse
import base64
import json
from pathlib import Path

import cv2
import materials
import calibration


def extract(session, revision, every=2., maximum=40, columns=9, rows=6):
    if not .5 <= every <= 60 or not 12 <= maximum <= 60:
        raise ValueError('every must be 0.5..60 seconds; maximum must be 12..60')
    if not 3 <= columns <= 20 or not 3 <= rows <= 20:
        raise ValueError('Inner corner counts must be 3..20')
    if not any(r['id'] == revision for r in calibration.history(session.parent, session.name)):
        raise ValueError('Save an installation revision for this session first')
    capture = cv2.VideoCapture(str(session / 'camera.mp4'))
    if not capture.isOpened():
        raise ValueError('Unable to open camera.mp4')
    capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 0)
    saved, examined, seconds = [], 0, 0.
    cv2.setNumThreads(2)
    try:
        while len(saved) < maximum:
            capture.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
            ok, frame = capture.read()
            if not ok:
                break
            examined += 1
            found, _ = cv2.findChessboardCornersSB(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                                                  (columns, rows), flags=cv2.CALIB_CB_NORMALIZE_IMAGE)
            if found:
                ok, encoded = cv2.imencode('.png', frame)
                if not ok:
                    raise ValueError('PNG encoding failed')
                try:
                    record = materials.upload(session.parent, session.name, {
                        'revisionId': revision, 'kind': 'board',
                        'name': f'video_requested_{seconds:.3f}s.png',
                        'base64': base64.b64encode(encoded).decode('ascii')})
                    saved.append(record['id'])
                except ValueError as error:
                    if '相同图片' not in str(error):
                        raise
            seconds += every
    finally:
        capture.release()
    return {'examined': examined, 'saved': len(saved), 'imageIds': saved,
            'note': 'Filename time is requested seek position, not an exact sensor timestamp.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--every', type=float, default=2)
    parser.add_argument('--maximum', type=int, default=40)
    parser.add_argument('--columns', type=int, default=9)
    parser.add_argument('--rows', type=int, default=6)
    args = parser.parse_args()
    print(json.dumps(extract(args.session.resolve(), args.revision, args.every, args.maximum,
                             args.columns, args.rows), indent=2))
