import av
import cv2
import numpy as np

import hug_boundary as hb
import speed_signs as ss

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
crop = rgb[320:395, 295:380]
mask = ss.red_mask(crop)
print('crop red pixels', int((mask > 0).sum()), 'of', mask.size)
cv2.imwrite('reports/20261111_speed_signs/crop-sign.png', cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
cv2.imwrite('reports/20261111_speed_signs/crop-mask.png', mask)
contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
for contour in contours:
    x, y, w, h = cv2.boundingRect(contour)
    if w * h > 40:
        print('contour', x, y, w, h, 'area', cv2.contourArea(contour))
full = ss.candidates(rgb)
print('full candidates', len(full))
