"""Stateless image-time selection for offline event inputs, never future frames.

Capture time is not inference availability time. This is not a live scheduler.
"""
import bisect
import copy
import math


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class CausalFrames:
    def __init__(self, run, *, max_age_seconds):
        if not finite(max_age_seconds) or max_age_seconds <= 0:
            raise ValueError('Explicit positive finite maximum age required')
        if run.get('status') != 'complete' or not run.get('sessionId') or not run.get('sourceSignature'):
            raise ValueError('Completed, identified source required')
        params = run['params']
        start, seconds = params['start'], params['seconds']
        if not finite(start) or start < 0 or not finite(seconds) or seconds <= 0 or not finite(start+seconds):
            raise ValueError('Invalid coverage')
        frames = run['frames']
        times = [f['time'] for f in frames]
        if any(not finite(t) or not start <= t < start+seconds for t in times):
            raise ValueError('Invalid frame time or outside coverage')
        if any(b <= a for a,b in zip(times,times[1:])):
            raise ValueError('Strictly increasing unique timestamps required')
        self.run = copy.deepcopy(run)
        self.times = times
        self.start, self.end = start, start+seconds
        self.max_age = max_age_seconds

    def select(self, at, *, session_id, source_signature):
        if not finite(at):
            raise ValueError('Finite query time required')
        result = dict(schemaVersion=1, queryTime=at, sessionId=session_id,
                      status='unknown', reason=None, frame=None, sourceTime=None,
                      ageSeconds=None, maxAgeSeconds=self.max_age,
                      parentRunId=self.run.get('id'),
                      policy='latest_not_after_query; half_open_coverage_and_expiry; no_interpolation')
        if session_id != self.run['sessionId'] or source_signature != self.run['sourceSignature']:
            result['reason'] = 'source_mismatch'
            return result
        if not self.start <= at < self.end:
            result['reason'] = 'outside_coverage'
            return result
        index = bisect.bisect_right(self.times, at)-1
        if index < 0:
            result['reason'] = 'no_past_sample'
            return result
        frame = self.run['frames'][index]
        result.update(sourceTime=frame['time'], ageSeconds=at-frame['time'])
        # Exact expiry is stale. Compare time boundaries rather than adding tolerance.
        if at >= frame['time']+self.max_age:
            result['reason'] = 'expired'
        elif not isinstance(frame.get('objects'), list) or not isinstance(frame.get('lanes'), list):
            result['reason'] = 'incomplete_sample'
        else:
            result.update(status='observed', reason='past_or_current_sample', frame=copy.deepcopy(frame))
        return result
