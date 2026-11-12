import copy
import unittest
from sign_conditions import observation_id,records


class ConditionTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(sessionId='s',time=1,rgbSha256='a',boxes=[[.1,.2,.2,.3]],reason='joint_candidate',value=80,rawIntegerReading=80)
        self.sig={'hash':'x'}
        self.c=dict(id='note',kind='branch',source='user',status='scene_context_only',value='main_road',
            scope=dict(sessionId='s',sourceSignature=self.sig,observationIds=[observation_id(self.row)]))
    def get(self,row=None,sig=None):return records([row or self.row],sig or self.sig,[self.c])[0]
    def test_scoped_but_unknown(self):
        r=self.get();self.assertEqual(len(r['conditions']),1);self.assertIsNone(r['applicability']['effectiveSpeedLimitKmh'])
    def test_same_number_different_sign_not_inherited(self):
        for key,value in [('time',2),('rgbSha256','b'),('boxes',[[.6,.2,.7,.3]]),('sessionId','other')]:
            row=copy.deepcopy(self.row);row[key]=value
            self.assertEqual(self.get(row)['conditions'],[])
    def test_source_changed(self):self.assertEqual(self.get(sig={'hash':'changed'})['conditions'],[])
    def test_conflict_not_upgraded(self):
        row=copy.deepcopy(self.row);row.update(reason='type_conflict',value=None)
        r=self.get(row);self.assertEqual(r['conditions'],[]);self.assertIsNone(r['observation']['acceptedReading'])
    def test_empty(self):self.assertEqual(records([],self.sig,[self.c]),[])
    def test_no_mutation(self):
        old=copy.deepcopy(self.c);r=self.get();r['conditions'][0]['value']='other';self.assertEqual(self.c,old)
    def test_future_kinds_still_unknown(self):
        for kind in ('vehicle_class','sequential'):
            self.c['kind']=kind;self.assertIsNone(self.get()['applicability']['effectiveSpeedLimitKmh'])
    def test_conflict_retains_all(self):
        other=copy.deepcopy(self.c);other.update(id='second',value='ramp')
        r=records([self.row],self.sig,[self.c,other])[0]
        self.assertEqual(r['conditionAssessment']['status'],'conflict')
        self.assertEqual(len(r['conditions']),2)
        self.assertEqual(r['applicability']['reason'],'condition_conflict')
        self.assertIsNone(r['applicability']['effectiveSpeedLimitKmh'])
    def test_agreement_not_confirmation(self):
        other=copy.deepcopy(self.c);other['id']='second'
        r=records([self.row],self.sig,[self.c,other])[0]
        self.assertEqual(r['conditionAssessment']['status'],'unverified')
    def test_different_kinds_do_not_conflict(self):
        other=copy.deepcopy(self.c);other.update(id='vehicle',kind='vehicle_class',value='passenger_car')
        r=records([self.row],self.sig,[self.c,other])[0]
        self.assertEqual(r['conditionAssessment']['conflicts'],[])
    def test_out_of_scope_conflict_ignored(self):
        other=copy.deepcopy(self.c);other.update(id='other',value='ramp');other['scope']['observationIds']=[]
        r=records([self.row],self.sig,[self.c,other])[0]
        self.assertEqual(len(r['conditions']),1)

if __name__=='__main__':unittest.main()
