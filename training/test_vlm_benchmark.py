"""Evaluation must not hide failures or accept explanatory text as circuit JSON."""
import unittest
from benchmark_vlm import parse_response,prompt
from score_vlm_benchmark import score


class VLMChecks(unittest.TestCase):
    def test_malformed_output_is_rejected_and_prompt_contains_no_answers(self):
        for text in ('Here is the answer: {}','{"pin_nets": []}','{"pin_nets": {}}','{"part_text": 12,"pin_nets": {}}'):
            with self.assertRaises(ValueError):parse_response(text)
        with self.assertRaisesRegex(ValueError,'Duplicate JSON key'):
            parse_response('{"part_text":"IC","pin_nets":{"16":"A","16":"B"}}')
        self.assertEqual(parse_response('```json\n{"part_text":null,"pin_nets":{}}\n```')['pin_nets'],{})
        request=prompt({'target_ref':'U1','requested_pins':['14'],'secret_expected_label':'HIDDEN_TRUTH'})
        self.assertNotIn('HIDDEN_TRUTH',request)

    def test_failed_and_missing_cases_remain_in_denominator(self):
        targets=[{'id':name,'part_text':'74F244','pin_nets':{'14':'DATA'},
                  'review':'assistant_visual_comparison','training_allowed':False} for name in ('A','B')]
        report={'models':[{'model':'test','revision':'fixed','status':'partial_budget',
                          'predictions':[{'id':'A','valid_json':True,
                                          'prediction':{'part_text':'74F244','pin_nets':{'14':'DATA'}}}]}]}
        row=score(report,targets)['models'][0]
        self.assertEqual((row['part_matches'],row['part_cases']),(1,2))
        self.assertEqual((row['labelled_pin_matches'],row['labelled_pin_cases']),(1,2))
        self.assertEqual(row['valid_json_cases'],1)

    def test_pin_numbers_are_not_renumbered_or_near_matched(self):
        targets=[{'id':'A','part_text':None,'pin_nets':{'14':'DATA0'},
                  'review':'assistant_visual_comparison','training_allowed':False}]
        report={'models':[{'model':'test','revision':'fixed','status':'complete',
                          'predictions':[{'id':'A','valid_json':True,
                                          'prediction':{'part_text':None,'pin_nets':{'1':'DATA0','14':'DATAO'}}}]}]}
        row=score(report,targets)['models'][0]
        self.assertEqual(row['labelled_pin_matches'],0)
        self.assertEqual(row['additional_unverified_pin_claims'],1)


if __name__=='__main__':unittest.main()
