import pytest
from train_vlm_ocr import parse_answer, routed


def test_literal_text_parser_rejects_duplicate_keys_and_nonobjects():
    assert parse_answer('```json\n{"text":"LM358"}\n```') == 'LM358'
    for raw in ['[{"text":"LM358"}]', '{"text":"A","text":"B"}', '{"text":3}', '{"text":"A","guess":"B"}']:
        with pytest.raises(ValueError):
            parse_answer(raw)


def test_vlm_text_routing_keeps_confident_baseline_and_counts_lost_facts():
    def value(identity,text,truth,confidence):
        return {'sample_id':identity,'text':text,'truth':truth,'confidence':confidence}
    before=[value('one','R1','R1',.99),value('two','5V','5V',.1)]
    after=[value('one','R7','R1',.99),value('two','6V','5V',.99)]
    result=routed(before,after,.5,.95)
    assert result['checks'][0]['ensemble']=='R1'
    assert result['lost_correct']==1
