import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.faculty_xml import parse,to_circuit,semantic_diff
from test_faculty_xml import FIXTURE
from test_operations import client,create


def test_authenticated_save_edit_reopen_download_and_undo(client):
    create(client);graph=to_circuit(parse(FIXTURE.read_bytes())).model_dump()
    endpoint='/projects/Circuit/review'
    assert TestClient(main.app).get(endpoint).status_code==401
    first=client.put(endpoint,json={'circuit':graph});assert first.status_code==200,first.text
    revision=first.json()['revision']
    for net in graph['nets']:
        if net['name']=='QD0':net['name']='REVIEWED_QD0'
    second=client.put(endpoint,json={'circuit':graph,'expected_revision':revision})
    assert second.status_code==200,second.text
    assert client.put(endpoint,json={'circuit':graph,'expected_revision':revision}).status_code==422
    reopened=client.get(endpoint).json()
    assert any(n['name']=='REVIEWED_QD0' for n in reopened['circuit']['nets'])
    output=client.get('/projects/Circuit/export/faculty-xml')
    assert output.status_code==200,output.text
    assert output.headers['x-xml-fidelity']=='semantic-equal' and output.headers['x-td9-import']=='NOT VERIFIED'
    doc=parse(output.content)
    assert len(doc.nodes)==129 and len(doc.nets)==41
    assert sum(n.attributes.get('NodeNetName')=='REVIEWED_QD0' for n in doc.nodes)==4
    assert client.post(endpoint+'/undo',json={'expected_revision':revision}).status_code==422
    undone=client.post(endpoint+'/undo',json={'expected_revision':reopened['revision']})
    assert undone.status_code==200,undone.text
    output=client.get('/projects/Circuit/export/faculty-xml')
    assert semantic_diff(parse(FIXTURE.read_bytes()),parse(output.content))['equal']


def test_duplicate_assignment_rejected_without_overwriting_saved_graph(client):
    create(client);graph=to_circuit(parse(FIXTURE.read_bytes())).model_dump()
    assert client.put('/projects/Circuit/review',json={'circuit':graph}).status_code==200
    graph['nets'][1]['nodes'].append(graph['nets'][0]['nodes'][0])
    assert client.put('/projects/Circuit/review',json={'circuit':graph}).status_code==422
    assert client.post('/projects/Circuit/export/faculty-xml',json={'circuit':graph}).status_code==422
    assert client.get('/projects/Circuit/export/faculty-xml').status_code==200


def test_import_saved_recognition_binds_source_and_preserves_previous_review(client):
    create(client)
    endpoint='/projects/Circuit/review'
    graph={'components':[{'ref':'U1','value':'74F10'}],
           'nets':[{'name':'Q','nodes':[{'ref':'U1','pin':'1'}]}]}
    original=client.put(endpoint,json={'circuit':graph}).json()
    graph['components'][0]['value']='74F20'
    graph['image_metadata']={'source_frames':[{'width':32,'height':24}],
                             'review_source':{'name':'review-saved sheet.png','path':'/wrong/project'}}
    with io.BytesIO() as image:
        Image.new('RGB',(32,24)).save(image,'PNG')
        assert client.post('/projects/Circuit/attachments',params={'name':'review-saved sheet.png'},content=image.getvalue()).is_success
    assert TestClient(main.app).post(endpoint+'/load',json=graph).status_code==401
    loaded=client.post(endpoint+'/load',json=graph)
    assert loaded.is_success,loaded.text
    result=client.get(endpoint).json()
    source=result['circuit']['image_metadata']['review_source']
    assert loaded.json()=={'revision':result['revision'],'source':source}
    assert source['path']=='/projects/Circuit/file?name=references%2Freview-saved%20sheet.png'
    assert client.get(source['path']).content.startswith(b'\x89PNG')
    assert result['circuit']['components'][0]['value']=='74F20'
    assert result['circuit']['nets'][0]['nodes'][0]['pin']=='1'
    assert client.get(endpoint).json()==result

    graph['image_metadata']['source_frames'][0]['height']=25
    rejected=client.post(endpoint+'/load',json=graph)
    assert rejected.status_code==422 and '32 × 25' in rejected.json()['detail']
    graph['nets'][0]['nodes'][0]['ref']='U2'
    rejected=client.post(endpoint+'/load',json=graph)
    assert rejected.status_code==422 and 'Unknown ref U2' in rejected.json()['detail']
    assert client.get(endpoint).json()==result
    assert client.post(endpoint+'/undo',json={'expected_revision':result['revision']}).json()['circuit']==original['circuit']
