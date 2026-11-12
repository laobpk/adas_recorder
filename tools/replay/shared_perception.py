"""Experimental hybrid engine: one YOLOP call for lanes and vehicles."""
import numpy as np

from perception import Engine, letterbox, lane_polygons
from experiment_yolop_objects import decode
from combine_vehicle_detectors import REPLACED_CLASSES


class SharedEngine(Engine):
    def infer(self, rgb, params):
        image, transform = letterbox(rgb, True)
        image = (image / 255 - np.array([.485, .456, .406], dtype=np.float32)) / np.array([.229, .224, .225], dtype=np.float32)
        outputs=self.lanes.run(['lane_line_seg', 'det_out']+(['drive_area_seg'] if getattr(self,'include_road',False) else []),
            {self.lanes.get_inputs()[0].name: np.ascontiguousarray(image.transpose(2, 0, 1)[None])})
        lanes,raw=outputs[:2]
        if raw.shape != (1, 25200, 6) or lanes.shape != (1, 2, 640, 640) or not np.isfinite(lanes).all():
            raise ValueError('Unexpected shared YOLOP outputs')
        polygons, coverage = lane_polygons(lanes, transform, params['roiTop'], params['roiBottom'])
        vehicles = decode(raw[0], (rgb.shape[1], rgb.shape[0]), transform, params['threshold'])
        others = self.infer_objects(rgb, params['threshold'])
        objects = [dict(o, detectorSource='yolop_vehicle') for o in vehicles]
        objects += [dict(o, detectorSource='yolox_nonvehicle') for o in others if o['classId'] not in REPLACED_CLASSES]
        result=dict(objects=objects, lanes=polygons, lanePixelFraction=round(coverage, 6))
        if getattr(self,'include_road',False):
            from road_context import polygons as road_polygons
            road=outputs[2]
            if road.shape!=(1,2,640,640) or not np.isfinite(road).all():raise ValueError('Invalid road output')
            _,left,top,w,h=transform
            mask=(road[0,1,top:top+h,left:left+w]>road[0,0,top:top+h,left:left+w]).astype(np.uint8)
            result.update(_roadMask=mask,roadContext=dict(polygons=road_polygons(mask),coverage=float(mask.mean()),maskSize=[w,h]))
        return result


class CombinedEngine(SharedEngine):
    include_road=True
