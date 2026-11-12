"""Local polygon cross sections, independent of global shape and lane semantics."""
from lane_relation import describe as relation, spans, shape_evidence


def describe(selection):
    # Reuse validation and the existing nearest pair; never search for a replacement.
    base = relation(selection)
    if base['status'] != 'observed':
        return dict(status='unknown', reason=base['reason'], items=[])
    polygons = selection['frame']['lanes']
    items = []
    for old in base['items']:
        item = dict(objectIndex=old['objectIndex'], status='unknown',
                    reason='existing_pair_missing', egoLane='unknown', collisionRisk='unknown')
        if 'pair' in old:
            pair = old['pair']; y = pair['y']; sides = []
            for index in pair['polygonIds']:
                polygon = polygons[index]
                rows = [dict(y=y+step*.01, spans=spans(polygon,y+step*.01)) for step in range(-4,5)]
                reasons = []
                if any(not .35 <= row['y'] <= .88 for row in rows):
                    reasons.append('outside_analysis_band')
                if any(len(row['spans']) != 1 for row in rows):
                    reasons.append('missing_or_multiple_sections')
                if any(any(not 0 < b-a <= .035 for a,b in row['spans']) for row in rows):
                    reasons.append('wide_section')
                if all(len(row['spans']) == 1 for row in rows):
                    centers = [(row['spans'][0][0]+row['spans'][0][1])/2 for row in rows]
                    if any(abs(b-a)>.04 for a,b in zip(centers,centers[1:])):
                        reasons.append('abrupt_shift')
                sides.append(dict(polygonId=index, supported=not reasons, reasons=reasons,
                                  rows=rows, globalShape=shape_evidence(polygon)))
            item.update(status='supported' if all(s['supported'] for s in sides) else 'unknown',
                        reason='local_cross_sections_only', pair=pair, sides=sides,
                        existingRelation=old['relation'])
        items.append(item)
    return dict(status='observed', sourceTime=selection['sourceTime'], items=items,
                policy='Nine sections at object bottom +/- .04 image height; fixed same polygons; no extrapolation',
                meaning='Local geometric support only: an arrow stem or barrier may also pass; does not confirm a lane')
