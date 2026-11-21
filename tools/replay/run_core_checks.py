"""Selected software regressions; not model accuracy or on-road acceptance."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time
import unittest

GROUPS={
 'vehicles':['test_yolop_objects','test_shared_perception','test_scene_regression','test_causal_frames'],
 'roads':['test_cone_lane_pairs','test_lane_candidate_temporal','test_dense_lane_support','test_lane_row_candidates','test_near_lane_corridor','test_lane_relation','test_lane_shape','test_lane_local_support','test_road_context','test_attention_evidence','test_segmentation_stability'],
 'signals_signs':['test_signal_merge','test_lamp_evidence','test_sign_spatial_context','test_sign_conditions','test_temporal_sign_replay'],
 'recording_quality':['test_cone_quality','test_phone_quality','test_recording_quality','test_compare_recording_quality','test_lane_log'],
 'replay_http':['test_replay','test_service_health'],
 'annotation':['test_annotations','test_phone_eval','test_lane_check','test_nov6_fixed_samples'],
 'calibration':['test_lane_calibration','test_session_calibration'],
 'ldw':['test_shadow_ldw'],
 'fcw':['test_shadow_fcw','test_shadow_warning'],
 'hud':['test_hud','test_speed_limit_state'],
 'adas':['test_adas_api'],
 'limits':['test_speed_limit_evidence'],
}


def run(output, selected=None, strict_skips=False):
    directory=Path(__file__).resolve().parent
    os.chdir(directory)
    summary=dict(scope=__doc__,groups=[],sources={})
    # Capture all local Python implementation/test versions, not just test filenames.
    for p in sorted(directory.glob('*.py')):
        summary['sources'][p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
    for name in selected or GROUPS:
        log=io.StringIO();begun=time.monotonic()
        suite=unittest.defaultTestLoader.loadTestsFromNames(GROUPS[name])
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
        status='failed' if not result.wasSuccessful() or result.testsRun==0 else ('passed_with_skips' if result.skipped else 'passed')
        row=dict(group=name,modules=GROUPS[name],status=status,testsRun=result.testsRun,
            failures=len(result.failures),errors=len(result.errors),unexpectedSuccesses=len(result.unexpectedSuccesses),
            skipped=[dict(test=str(t),reason=why)for t,why in result.skipped],seconds=time.monotonic()-begun)
        output.mkdir(parents=True,exist_ok=True);(output/(name+'.log')).write_text(log.getvalue(),encoding='utf-8')
        summary['groups'].append(row);print(name,status,result.testsRun,flush=True)
    failed=any(g['status']=='failed' or (strict_skips and g['skipped']) for g in summary['groups'])
    summary['status']='failed' if failed else ('passed_with_skips' if any(g['skipped']for g in summary['groups']) else 'passed')
    summary['limitations']=['Selected unit/integration tests only; mocks and synthetic inputs are included.',
        'No model accuracy claim, hardware thermal acceptance, browser screenshot or Android build is implied.']
    (output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return 1 if failed else 0


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--group',action='append',choices=GROUPS)
    parser.add_argument('--strict-skips',action='store_true')
    args=parser.parse_args()
    sys.exit(run(args.output.resolve(),args.group,args.strict_skips))
