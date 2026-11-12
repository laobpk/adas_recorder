import cv2
import numpy as np

import hug_boundary as hb
import speed_signs as ss

frame = cv2.cvtColor(cv2.imread(str(hb.ROOT / 'reports/20261111_speed_signs/crop-sign.png')), cv2.COLOR_BGR2RGB)
mask = ss.red_mask(frame)
gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
for contour in contours:
    x, y, w, h = cv2.boundingRect(contour)
    if w * h < 200:
        continue
    red_fraction = float((mask[y:y + h, x:x + w] > 0).mean())
    inner = gray[y + h // 4:y + 3 * h // 4, x + w // 4:x + 3 * w // 4]
    brightness = float(inner.mean()) / 255 if inner.size else 0
    inner_red = float((mask[y + h // 3:y + 2 * h // 3, x + w // 3:x + 2 * w // 3] > 0).mean())
    print(x, y, w, h, 'red', round(red_fraction, 3), 'bright', round(brightness, 3), 'innerRed', round(inner_red, 3),
          'aspect', round(w / h, 2))
