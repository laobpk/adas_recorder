import unittest
from diagnose_tracking_regressions import category,diagnose
from run_tracking import track
from tracking_source_adapter import SourceByteTrack


class RegressionTests(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(category([]),'no_retained_current_association')
        self.assertEqual(category([{'state':'tracked','activated':False}]),'awaiting_track_confirmation')
        self.assertEqual(category([{'state':'tracked','activated':True}]),'unexpected_active_without_output')
        self.assertEqual(category([{'state':'removed','activated':False}]),'current_association_not_tracked')

    def test_new_track_unconfirmed(self):
        run={'status':'complete','params':{'fps':15},'imageSize':[1280,720],
             'frames':[{'time':0,'objects':[]},{'time':1/15,'objects':[{'classId':2,'score':.9,'box':[.1,.1,.2,.2]}]}]}
        side=track(run,tracker_factory=SourceByteTrack)
        changes=[{'time':1/15,'objectIndex':0,'denseTrackId':None,'sparseTrackId':'0:1'}]
        result=diagnose(run,side,changes)
        self.assertEqual(result['summary'],{'awaiting_track_confirmation':1})
        self.assertTrue(result['framesUnchanged'])

    def test_changed_sidecar_rejected(self):
        run={'status':'complete','params':{'fps':15},'imageSize':[1280,720],
             'frames':[{'time':0,'objects':[]}]}
        with self.assertRaises(AssertionError):diagnose(run,{'frames':[]},[])


if __name__=='__main__':unittest.main()
