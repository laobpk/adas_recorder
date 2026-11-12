"""Local color emission experiment; does not establish lamp identity or facing."""
import cv2
import numpy as np
from signal_color_baseline import color_evidence


def emission_evidence(rgb):
    baseline = color_evidence(rgb)  # validates input
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h,s,v = cv2.split(hsv)
    bright = (s >= 80) & (v >= 180)
    masks = {'red': ((h <= 10) | (h >= 170)) & bright,
             'yellow': (h >= 15) & (h <= 35) & bright,
             'green': (h >= 40) & (h <= 100) & bright}
    height,width = v.shape
    components=[]
    for color,mask in masks.items():
        count,labels,stats,_ = cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
        for label in range(1,count):
            x,y,w,hh,area = map(int,stats[label])
            if area < 6:
                continue
            region = (labels == label).astype(np.uint8)
            ring = (cv2.dilate(region,np.ones((7,7),np.uint8))>0) & (region==0)
            contrast = float(np.median(v[region>0])-np.median(v[ring])) if ring.any() else 0.
            reasons=[]
            if x==0 or y==0 or x+w==width or y+hh==height: reasons.append('crop_edge')
            if area/(height*width)>.35: reasons.append('broad_region')
            if not .4 <= w/hh <= 2.5: reasons.append('elongated')
            if area/(w*hh)<.35: reasons.append('sparse')
            if contrast<35: reasons.append('weak_local_contrast')
            components.append(dict(color=color,box=[x/width,y/height,(x+w)/width,(y+hh)/height],
                                   pixels=area,contrast=contrast,rejectedBy=reasons))
    colors={c['color'] for c in components if not c['rejectedBy']}
    return dict(colorCue=next(iter(colors)) if len(colors)==1 else 'unknown',
                reason='localized_emission' if len(colors)==1 else 'mixed_or_no_supported_emission',
                baselineColor=baseline['colorCue'],components=components,
                facing='unknown',trafficLightType='unverified',signalState='unknown',applicability='unknown')
