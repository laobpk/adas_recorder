"""Versioned observation/condition records. Does not resolve effective limits."""
import copy
import hashlib
import json


def observation_id(row):
    identity={k:row[k] for k in ('sessionId','time','rgbSha256','boxes','reason','value')}
    return hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def records(rows,source_signature,conditions):
    output=[]
    for row in rows:
        oid=observation_id(row);attached=[]
        for condition in conditions:
            if condition['kind'] not in ('branch','vehicle_class','sequential'):
                raise ValueError('Unsupported condition kind')
            scope=condition['scope']
            if (scope['sessionId']==row['sessionId'] and scope['sourceSignature']==source_signature
                    and oid in scope['observationIds']):
                attached.append(copy.deepcopy(condition))
        conflicts=[]
        for kind in sorted({c['kind'] for c in attached}):
            group=[c for c in attached if c['kind']==kind]
            values={json.dumps(c['value'],sort_keys=True,allow_nan=False) for c in group}
            if len(values)>1:
                conflicts.append(dict(kind=kind,reason='incompatible_values_for_same_condition_kind',
                                      conditionIds=[c['id'] for c in group],values=[json.loads(v) for v in sorted(values)]))
        output.append(dict(schemaVersion=2,observationId=oid,
            observation=dict(sessionId=row['sessionId'],time=row['time'],rgbSha256=row['rgbSha256'],
                boxes=copy.deepcopy(row['boxes']),rawReading=row['rawIntegerReading'],
                acceptedReading=row['value'],reason=row['reason']),
            conditions=attached,conditionAssessment=dict(status='conflict' if conflicts else ('unverified' if attached else 'missing'),conflicts=conflicts),
            applicability=dict(status='unknown',reason='condition_conflict' if conflicts else ('ego_path_and_effective_position_unverified' if attached else 'no_scoped_condition'),
                               effectiveSpeedLimitKmh=None)))
    return output
