import copy
import unittest
from combine_vehicle_detectors import combine


def inputs():
    v={'id':'v','status':'complete','sessionId':'s','sourceSignature':{},'imageSize':[1280,720],
       'params':{},'modelSha256':{'yolop-640.onnx':'a'},'detectorVariant':{'model':'yolop-640.onnx'},
       'frames':[{'time':1,'lanes':[],'objects':[{'classId':2,'score':.7,'box':[.1,.1,.2,.2]}]}]}
    g=copy.deepcopy(v);g['id']='g';g['modelSha256']['yolox.onnx']='b'
    g['frames'][0]['objects']=[{'classId':k,'score':.5} for k in (0,1,2,3,5,6,7,9,11)]
    return v,g


class CombineTests(unittest.TestCase):
    def test_preserve_and_replace(self):
        v,g=inputs();before=copy.deepcopy((v,g));r=combine(v,g)
        self.assertEqual([o['classId'] for o in r['frames'][0]['objects']],[2,0,1,3,9,11])
        self.assertEqual(r['objectCount'],6);self.assertEqual((v,g),before)
        self.assertEqual(r['frames'][0]['objects'][0]['score'],.7)

    def test_alignment(self):
        for key,value in [('sessionId','other'),('sourceSignature',{'x':1}),('imageSize',[1,1]),('params',{'fps':2})]:
            v,g=inputs();g[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):combine(v,g)

    def test_time_and_length(self):
        v,g=inputs();g['frames'][0]['time']=2
        with self.assertRaises(ValueError):combine(v,g)
        g['frames']=[]
        with self.assertRaises(ValueError):combine(v,g)

    def test_model_and_status(self):
        v,g=inputs();g['modelSha256']['yolop-640.onnx']='wrong'
        with self.assertRaises(ValueError):combine(v,g)
        v,g=inputs();v['status']='running'
        with self.assertRaises(ValueError):combine(v,g)


if __name__=='__main__':unittest.main()
