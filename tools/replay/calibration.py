"""Versioned installation preparation; never certifies a camera calibration."""
import json
import hashlib
import math
import uuid
from datetime import datetime, timezone

VEHICLES = {"toyota_levin_hybrid": "雷凌双擎", "lynkco_03": "领克03"}
LIMITS = {"heightM": (.1, 3), "offsetRightM": (-2, 2),
          "yawRightDeg": (-180, 180), "pitchDownDeg": (-90, 90),
          "rollClockwiseDeg": (-180, 180)}


def history(root, session):
    directory = root / '.adas-analysis' / 'installations' / session
    if not directory.exists():
        return []
    return sorted((json.loads(p.read_text(encoding='utf-8')) for p in directory.glob('*.json')),
                  key=lambda r: r['createdAt'], reverse=True)


def save(root, session, payload, session_data):
    if not isinstance(payload, dict):
        raise ValueError('Expected a JSON object')
    vehicle = payload.get('vehicleId')
    label = payload.get('mountLabel')
    if vehicle not in VEHICLES or not isinstance(label, str) or not 1 <= len(label.strip()) <= 80:
        raise ValueError('Vehicle and installation name are required')
    original = session_data.get('profile')
    if original and (vehicle != original.get('vehicleId') or label.strip() != original.get('mountLabel')):
        raise ValueError('Recorded vehicle and installation must not be changed')
    values = {}
    for key, (minimum, maximum) in LIMITS.items():
        value = payload.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)
                                  or not minimum <= value <= maximum):
            raise ValueError(f'{key} must be finite and within [{minimum}, {maximum}]')
        values[key] = value
    reference = payload.get('referenceSeconds')
    if reference is not None and (type(reference) not in (int, float) or not math.isfinite(reference)
                                  or not 0 <= reference <= session_data['duration']
                                  or not session_data['hasVideo']):
        raise ValueError('Invalid video reference time')
    notes = payload.get('notes', '')
    if not isinstance(notes, str) or len(notes) > 2000:
        raise ValueError('Notes must be text, at most 2000 characters')
    prior = history(root, session)
    mount_id = original.get('mountId') if original else None
    if not mount_id and prior and prior[0]['vehicleId'] == vehicle and prior[0]['mountLabel'] == label.strip():
        mount_id = prior[0]['mountId']
    record = dict(schemaVersion=1, id=str(uuid.uuid4()), sessionId=session,
                  createdAt=datetime.now(timezone.utc).isoformat(), vehicleId=vehicle,
                  vehicleName=VEHICLES[vehicle], mountId=mount_id or str(uuid.uuid4()),
                  mountLabel=label.strip(), source='recorded_profile' if original else 'manual_session_annotation',
                  status='draft', calibrationStatus='uncalibrated', calibrationId=None,
                  referenceSeconds=reference, measurements=values, notes=notes,
                  missingMeasurements=[key for key, value in values.items() if value is None],
                  blockers=['camera_intrinsics', 'distortion', 'extrinsic_validation', 'mount_photo'])
    folder = root / session
    record['sourceFiles'] = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
                             for name in ('session.json', 'camera_capabilities.txt')
                             if (folder / name).is_file()}
    record['recordingMode'] = next((event.get('message') for event in session_data.get('events', [])
                                    if event.get('type') == 'recording_mode'), None)
    directory = root / '.adas-analysis' / 'installations' / session
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / (record['id'] + '.tmp')
    destination = directory / (record['id'] + '.json')
    try:
        with temporary.open('x', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False, allow_nan=False, indent=2)
        temporary.rename(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return record
