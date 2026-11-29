from finish_real_ocr_candidate import compare


def row(text, truth, confidence, identity='one', domain='handwritten'):
    return {'sample_id':identity,'prediction':text,'truth':truth,'confidence':confidence,'domain':domain}


def test_scoped_route_does_not_apply_quantity_training_to_references():
    old=[row('R7','R1',.1),row('5','5V',.1)]
    new=[row('R1','R1',.99),row('5V','5V',.99)]
    scoped=compare(old,new,.4,.95,True)['summary']
    diagnostic=compare(old,new,.4,.95,False)['summary']
    assert scoped['ensemble_exact']==1
    assert diagnostic['ensemble_exact']==2


def test_routing_keeps_correct_confident_baseline_and_reports_losses():
    old=[row('5V','5V',.99),row('2V','2V',.1,identity='two')]
    new=[row('6V','5V',.99),row('3V','2V',.99,identity='two')]
    result=compare(old,new,.4,.95,True)
    assert result['checks'][0]['ensemble']=='5V'
    assert result['summary']['lost_correct_cases']==['two']
