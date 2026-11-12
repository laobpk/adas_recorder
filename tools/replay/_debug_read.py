import cv2
import numpy as np

import hug_boundary as hb
import speed_signs as ss

rgb = ss.frame_at(hb.ROOT.parent / '20261106_073531', 1097.9)
box = [326, 338, 360, 380]
x1, y1, x2, y2 = box
crop = rgb[y1:y2, x1:x2]
gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
gray = cv2.resize(gray, (gray.shape[1] * 4, gray.shape[0] * 4), interpolation=cv2.INTER_LANCZOS4)
_, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
print('gray min/mean/max', gray.min(), round(float(gray.mean()), 1), gray.max())
out = hb.ROOT / 'reports/20261111_speed_signs'
out.mkdir(parents=True, exist_ok=True)
cv2.imwrite(str(out / 'read-crop.png'), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
cv2.imwrite(str(out / 'read-binary.png'), binary)
contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
for contour in contours:
    x, y, w, h = cv2.boundingRect(contour)
    if w * h >= 20:
        print('contour', x, y, w, h, 'area', round(cv2.contourArea(contour), 1))
