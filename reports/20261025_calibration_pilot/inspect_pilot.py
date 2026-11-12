import json
import argparse
from pathlib import Path
import av
import cv2
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--session', default='20261025_170333')
parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent)
parser.add_argument('--every', type=float, default=2)
args = parser.parse_args()
OUT = args.output.resolve()
OUT.mkdir(parents=True, exist_ok=True)
ROOT = Path(__file__).resolve().parents[3]
cv2.setNumThreads(2)
records, thumbs, points = [], [], []
target = 0
decoded = 0
with av.open(str(ROOT / args.session / 'camera.mp4')) as container:
    for frame in container.decode(video=0):
        decoded += 1
        t = float(frame.time)
        if t < target:
            continue
        target += args.every
        bgr = frame.to_ndarray(format='bgr24')
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        found, corners = cv2.findChessboardCornersSB(gray, (9, 6), flags=cv2.CALIB_CB_NORMALIZE_IMAGE)
        row = {'time': t, 'found': bool(found)}
        if found:
            xy = corners.reshape(-1, 2)
            row.update(center=xy.mean(axis=0).tolist(), bounds=[xy.min(axis=0).tolist(), xy.max(axis=0).tolist()])
            row['distinct'] = not any(min(float(np.sqrt(np.mean((corners-p)**2))),float(np.sqrt(np.mean((corners[::-1]-p)**2)))) < 3 for p in points)
            if row['distinct']:
                points.append(corners)
            cv2.drawChessboardCorners(bgr, (9, 6), corners, found)
        cv2.imwrite(str(OUT / f'frame_{t:06.2f}.jpg'), bgr)
        small = cv2.resize(bgr, (384,216))
        cv2.putText(small, f'{t:.2f}s board={found}', (8,20), cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,255),1)
        thumbs.append(small)
        records.append(row)
        print(f'{t:.2f} {found}', flush=True)
for start in range(0,len(thumbs),12):
    batch = thumbs[start:start+12]
    while len(batch)%3: batch.append(np.zeros_like(batch[0]))
    sheet = np.vstack([np.hstack(batch[i:i+3]) for i in range(0,len(batch),3)])
    cv2.imwrite(str(OUT/f'contact_{start//12+1}.jpg'),sheet)
summary = {'decodedFrames': decoded, 'sampledFrames': len(records), 'detectedFrames': sum(r['found'] for r in records), 'distinctDetectedPoses':len(points),'frames':records}
if points:
    xy = np.concatenate(points).reshape(-1,2)
    summary['cornerHullFraction'] = cv2.contourArea(cv2.convexHull(xy))/(1280*720)
    summary['centroidGridCells'] = len({(min(2,int(p[:,0,0].mean()/1280*3)),min(2,int(p[:,0,1].mean()/720*3))) for p in points})
(OUT/'inspection.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
np.savez(OUT/'detected_points.npz', points=np.array(points))
print(json.dumps({k:v for k,v in summary.items() if k != 'frames'}))
