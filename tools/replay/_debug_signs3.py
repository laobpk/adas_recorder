import av
import cv2
import numpy as np

import hug_boundary as hb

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
out = hb.ROOT / 'reports/20261111_speed_signs'
out.mkdir(parents=True, exist_ok=True)
crop = rgb[315:400, 285:390]
cv2.imwrite(str(out / 'crop-sign.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV)
for sat, val in ((40, 40), (70, 50), (90, 60)):
    mask = cv2.bitwise_or(cv2.inRange(hsv, (0, sat, val), (14, 255, 255)),
                          cv2.inRange(hsv, (166, sat, val), (180, 255, 255)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cv2.imwrite(str(out / f'crop-mask-{sat}.png'), mask)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    big = [(cv2.boundingRect(c), round(cv2.contourArea(c), 1)) for c in contours if cv2.contourArea(c) > 60]
    print('sat', sat, 'red', int((mask > 0).sum()), 'big', big[:6])
