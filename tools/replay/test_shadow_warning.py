import unittest

from shadow_warning import event_levels, matched_speed_drop, ttc_estimate


def rows(*entries):
    return [dict(time=t, ttc=ttc, track=track) for t, ttc, track in entries]


class ShadowWarningTests(unittest.TestCase):
    def test_two_levels_are_confirmed_on_the_second_eligible_sample(self):
        events = event_levels(rows((0,2.9,1),(.2,2.5,1),(.4,1.4,1),(.6,1.1,1)),5,3,1.5)
        self.assertEqual([(e['level'],e['triggerS']) for e in events],
                         [('following',.2),('aeb_shadow',.6)])
        self.assertEqual(events[-1]['firstShortS'],.4)

    def test_no_confirmation_across_change_gap_or_unknown(self):
        frames = rows((0,1,1),(.2,1,2),(.8,1,2),(1,None,2),(1.2,1,2),(1.2,1,2))
        self.assertEqual(event_levels(frames,5,3,1.5),[])

    def test_single_aeb_frame_is_not_an_event(self):
        events = event_levels(rows((0,2.4,1),(.2,1.1,1),(.4,2.2,1)),5,3,1.5)
        self.assertEqual([e['level'] for e in events],['following'])

    def test_speed_drop_is_only_compared_when_close_in_time(self):
        window = {'speedDrop':{'start':10,'end':12}}
        for time,label in ((8,'drop_after_trigger'),(11,'trigger_in_drop_interval'),(14,'drop_before_trigger')):
            self.assertEqual(matched_speed_drop({'triggerS':time},window)['relation'],label)
        self.assertIsNone(matched_speed_drop({'triggerS':20},window))
        self.assertIsNone(matched_speed_drop({'triggerS':8},{}))

    def test_ttc_rejects_levels_or_retreat(self):
        for values in ([.1,.11,.09,.1],[.15,.14,.13,.12]):
            self.assertIsNone(ttc_estimate([(i*.2,v,.5) for i,v in enumerate(values)]))
        self.assertIsNotNone(ttc_estimate([(i*.2,v,.5) for i,v in enumerate([.05,.06,.075,.1])]))


if __name__ == '__main__':
    unittest.main()
