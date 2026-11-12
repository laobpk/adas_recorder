import av
import cv2
import numpy as np

import hug_boundary as hb
import scan_speed_signs as scan

time = 1097.9
with av.open(str(hb.SESSION / 'camera.mp4')) as container:
    stream = container.streams.video[0]
    container.seek(int(max(0.0, time - 0.1) / float(stream.time_base)), stream=stream, backward=True)
    best, delta = None, 1e9
    for frame in container.decode(stream):
        pts = float(frame.pts * stream.time_base)
        if abs(pts - time) < delta:
            best, delta = frame, abs(pts - time)
        if pts > time + 0.07:
            break
    rgb = best.to_ndarray(format='rgb24')
gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
mask = scan.red_mask(rgb)
print('red pixels', int((mask > 0).sum()), 'shape', rgb.shape)
for p1, p2 in ((90, 26), (60, 18), (100, 12)):
    circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, dp=1.2, minDist=20,
                               param1=p1, param2=p2, minRadius=6, maxRadius=60)
    print('hough', p1, p2, 'circles', 0 if circles is None else len(circles[0]))
    if circles is not None:
        for cx, cy, radius in np.round(circles[0]).astype(int)[:8]:
            score = scan.score_circle(mask, gray, cx, cy, radius)
            print('  ', cx, cy, radius, 'score', score)
cv2.imwrite(str(hb.ROOT / 'reports/20261111_speed_signs/debug-frame.png'), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
