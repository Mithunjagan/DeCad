import hashlib
import io
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import zipfile

import pytest

from app import orcad_pcb_netlist
from app.capture_netlist import audit_native,read_pstxnet
from app.engine import OperationError
from test_operations import client,create


def pstxnet(*groups):
    return 'FILE_TYPE = EXPANDEDNETLIST;\n'+''.join(
        f"NET_NAME\n'{name}'\n"+''.join(f'NODE_NAME\t{ref} {pin}\n' for ref,pin in pins)
        for name,pins in groups)


@pytest.fixture
def design(tmp_path, monkeypatch):
    root = tmp_path / 'capture'
    executable = root / 'tools/bin/pstswp.exe'
    configuration = root / 'tools/capture/allegro.cfg'
    for file in (executable, configuration):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    dsn = tmp_path / 'project' / 'orcad' / 'schematic.DSN'
    dsn.parent.mkdir(parents=True)
    dsn.write_bytes(b'saved capture design')
    monkeypatch.setattr(orcad_pcb_netlist, 'orcad_root', lambda: root)
    return dsn, executable, configuration


def test_native_pcb_netlist_runs_capture_and_publishes_checked_files(design, monkeypatch):
    dsn, executable, configuration = design
    saved = dsn.read_bytes()

    def fake_netlister(command, **options):
        assert command[0] == str(executable)
        assert command[1:3] == ['-pst', '-d']
        assert command[6:8] == ['-c', str(configuration)]
        assert command[-4:] == ['-j', 'PCB Footprint', '-hpath', 'HPathForCollision']
        assert options['timeout'] == 180
        snapshot = Path(command[3])
        assert snapshot.name == dsn.name
        assert snapshot.parent == Path(options['cwd'])
        assert snapshot.parent.parent == dsn.parent.parent
        assert snapshot.parent != dsn.parent
        assert snapshot.read_bytes() == saved
        snapshot.write_bytes(b'netlister modified the snapshot')
        output = Path(command[5])
        for file in orcad_pcb_netlist.ARTIFACTS:
            (output / file).write_text('FILE_TYPE = EXPANDEDNETLIST;\n')
        (output / 'netlist.log').write_text('PST netlisting completed.\n')
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    monkeypatch.setattr(orcad_pcb_netlist.subprocess, 'run', fake_netlister)
    result = orcad_pcb_netlist.generate(dsn)
    assert result['text'] == 'FILE_TYPE = EXPANDEDNETLIST;\n'
    assert dsn.read_bytes() == saved
    revision_dir = dsn.parent / 'pcb-netlist' / hashlib.sha256(saved).hexdigest()
    assert {p.name for p in revision_dir.glob('*.dat')} == set(orcad_pcb_netlist.ARTIFACTS)


def test_capture_save_during_netlisting_keeps_outputs_under_snapshot_revision(design, monkeypatch):
    dsn, _, _ = design
    initial_hash = hashlib.sha256(dsn.read_bytes()).hexdigest()

    def fake_netlister(command, **options):
        snapshot = Path(command[3])
        new_save = b'changed by Capture after the snapshot'
        dsn.write_bytes(new_save)
        assert snapshot.read_bytes() != new_save
        output = Path(command[5])
        for file in orcad_pcb_netlist.ARTIFACTS:
            (output / file).write_text(pstxnet(('SAVED', [('U1','1')])))
        (output / 'netlist.log').write_text('PST netlisting completed.\n')
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    monkeypatch.setattr(orcad_pcb_netlist.subprocess, 'run', fake_netlister)
    assert orcad_pcb_netlist.generate(dsn)['text'] == pstxnet(('SAVED',[('U1','1')]))
    assert [p.name for p in (dsn.parent / 'pcb-netlist').iterdir()] == [initial_hash]


@pytest.mark.parametrize('log', ['ERROR(ORNET-1193): PCB Footprint missing.', '1 error'])
def test_native_pcb_netlist_rejects_capture_errors_even_with_a_zero_exit(design, monkeypatch, log):
    dsn, _, _ = design

    def rejected(command, **options):
        output = Path(command[5])
        (output / 'netlist.log').write_text(log)
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    monkeypatch.setattr(orcad_pcb_netlist.subprocess, 'run', rejected)
    with pytest.raises(OperationError, match='netlisting failed') as error:
        orcad_pcb_netlist.generate(dsn)
    assert log in str(error.value)
    assert not (dsn.parent / 'pcb-netlist').exists()


def test_pcb_audit_counts_an_nc_bucket_as_open_pins_and_tracks_saved_net_names():
    reviewed=read_pstxnet(pstxnet(('N_IMPLICIT_R1_1',[('R1','1')]),('A',[('R2','2'),('J1','B01')])))
    old=read_pstxnet(pstxnet(('NC',[('R1','1'),('J1','1')]),('A',[('R2','2'),('J1','B01')])))
    physical=read_pstxnet(pstxnet(('N_IMPLICIT_R1_1',[('R1','1')]),('A',[('R2','2'),('J1','B01')])))
    failure=audit_native(reviewed,old,physical)
    assert not failure['passed'] and failure['missing_pins']==[('R1','1')]
    assert failure['matched_nets']==1 and failure['matched_pins']==2
    assert audit_native(reviewed,physical,physical)['passed']

    renamed=read_pstxnet(pstxnet(('N_IMPLICIT_R1_1',[('R1','1')]),('Z',[('R2','2'),('J1','B01')])))
    failure=audit_native(reviewed,renamed,physical)
    assert not failure['passed'] and failure['name_readback']['renamed_nets']==[('A','Z')]


def test_pcb_parser_rejects_duplicate_pin_membership():
    with pytest.raises(OperationError,match='U1.01 more than once'):
        read_pstxnet(pstxnet(('A',[('U1','01')]),('B',[('U1','01')])))


def test_native_netlister_withholds_mismatched_artifacts(design,monkeypatch):
    dsn,_,_=design
    expected=read_pstxnet(pstxnet(('N_LOCAL',[('R1','1')])))
    review={'revision':hashlib.sha256(dsn.read_bytes()).hexdigest(),'nets':expected,'physical_nets':expected}

    def native(command,**options):
        output=Path(command[5])
        for file in orcad_pcb_netlist.ARTIFACTS:
            (output/file).write_text(pstxnet(('NC',[('R1','1')])))
        (output/'netlist.log').write_text('PST netlisting completed.\n')
        return SimpleNamespace(returncode=0,stdout=b'',stderr=b'')

    monkeypatch.setattr(orcad_pcb_netlist.subprocess,'run',native)
    with pytest.raises(OperationError,match=r'differs.*R1\.1'):
        orcad_pcb_netlist.generate(dsn,review)
    assert not (dsn.parent/'pcb-netlist').exists()


def test_sheet_wiring_edits_reach_saved_dsn_and_native_pstswp(client, monkeypatch):
    from app import main, orcad_capture

    root = orcad_capture.orcad_root()
    if root is None or not all((root / name).is_file() for name in (
        'tools/bin/pstswp.exe', 'tools/capture/allegro.cfg',
    )):
        pytest.skip('Native Capture and pstswp are required')
    frontend = Path(__file__).resolve().parents[2] / 'frontend'
    node = shutil.which('node')
    if not node or not (frontend / 'app/wiring-review.mjs').is_file():
        pytest.skip('Node and the frontend sheet-edit modules are required')

    create(client)
    url = '/projects/Circuit'
    refs = ['R1', 'R2', 'R3', 'R4']
    graph = {
        'components': [{'ref': ref, 'value': '10k', 'library': 'Device:R', 'footprint': 'res400'} for ref in refs],
        'nets': [{'name': name, 'nodes': [{'ref': ref, 'pin': pin} for ref in members]}
                 for name, pin, members in [('CLOCK_TYPO', '1', refs[:2]), ('OTHER', '1', refs[2:]),
                                             ('RETURN', '2', refs)]],
        'image_metadata': {
            'source_size': [100, 100],
            'pin_anchors': [{'ref': ref, 'pin': '1', 'x': x, 'y': y, 'physical_net': physical}
                            for ref, x, y, physical in [('R1', 10, 25, 1), ('R2', 70, 25, 1),
                                                        ('R3', 10, 65, 2), ('R4', 70, 65, 2)]],
            'wires': [{'id': id_, 'p0': [start, 25], 'p1': [end, 25], 'traced_physical_net': 1}
                      for id_, start, end in [(1, 10, 30), (2, 30, 50), (3, 50, 70)]],
        },
    }
    original = client.put(f'{url}/review', json={'circuit': graph})
    assert original.status_code == 200, original.text
    edited = subprocess.run(
        [node, '--input-type=module', '-e', '''
import {readFileSync} from 'node:fs';
import {netOfPin, sheetGeometry} from './app/quick-fix.mjs';
import {connectSheetPins, detachSheetPin, renameSheetNet, splitSheetWire} from './app/wiring-review.mjs';
const graph = JSON.parse(readFileSync(0, 'utf8'));
const pin = ref => ({ref, pin:'1'});
const cut = splitSheetWire(graph, sheetGeometry(graph), 1, 2, 0);
const joined = connectSheetPins(cut, 1, pin('R1'), pin('R3'));
const detached = detachSheetPin(joined, pin('R4'));
console.log(JSON.stringify(renameSheetNet(detached, netOfPin(detached, 'R1', '1'), 'CLOCK')));
'''],
        cwd=frontend, input=json.dumps(original.json()['circuit']), encoding='utf-8',
        capture_output=True, check=True, timeout=15,
    )
    saved = client.put(f'{url}/review', json={
        'circuit': json.loads(edited.stdout), 'expected_revision': original.json()['revision'],
    })
    assert saved.status_code == 200, saved.text
    reviewed = client.get(f'{url}/review').json()
    assert reviewed['revision'] == saved.json()['revision']
    export = client.post(f'{url}/export/orcad-dsn', json={'circuit': reviewed['circuit']})
    assert export.status_code == 200, export.text
    dsn = main.ROOT / 'local' / 'Circuit' / 'orcad' / 'Circuit.DSN'
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        assert archive.read(dsn.name) == dsn.read_bytes()
        pin_rows = [orcad_capture._tcl_list(row) for row in archive.read('readback.txt').decode().splitlines()
                    if row.startswith('PIN ')]
        assert ['PIN', 'R4', '1', ''] in pin_rows

    opened = []
    monkeypatch.setattr(orcad_capture, 'launch', lambda path: opened.append(path) or str(path))
    response = client.post(f'{url}/orcad/open')
    assert response.status_code == 200, response.text
    assert opened == [dsn]

    response = client.post(f'{url}/orcad/netlist/generate')
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['fidelity']['passed']
    assert result['revision'] == hashlib.sha256(dsn.read_bytes()).hexdigest()
    artifact = client.get(f"{url}/orcad/netlist/{result['revision']}/file")
    assert artifact.status_code == 200, artifact.text
    nets = {net['name']: {(node['ref'], node['pin']) for node in net['nodes']}
            for net in read_pstxnet(artifact.text) if net['name'] != 'NC'}
    assert nets == {'CLOCK': {('R1', '1'), ('R3', '1')}, 'SPLIT_1': {('R2', '1')},
                    'RETURN': {(ref, '2') for ref in refs}}


def test_download_preserves_capture_bytes_and_kicad_xml_assignments(client):
    from app import main
    create(client)
    revision='a'*64
    out=main.ROOT/'local'/'Circuit'/'orcad'/'pcb-netlist'/revision
    out.mkdir(parents=True)
    native=pstxnet(('SUPPLY',[('J1','B01'),('U1','01')]),('NC',[('U1','02')])).replace('\n','\r\n').encode()
    (out/'pstxnet.dat').write_bytes(native)
    (out/'pstxprt.dat').write_text("PART_NAME\n J1 'CONN':;\nPART_NAME\n U1 'LOGIC':;\n")
    (out/'pstchip.dat').write_text("primitive 'CONN';\nVALUE='Connector';\nend_primitive;\n"
                                  "primitive 'LOGIC';\nVALUE='74F08';\nJEDEC_TYPE='dip14';\nend_primitive;\n")
    url=f'/projects/Circuit/orcad/netlist/{revision}/file'
    response=client.get(url)
    assert response.status_code==200 and response.content==native
    assert response.headers['content-disposition']=='attachment; filename="pstxnet.dat"'
    response=client.get(url,params={'format':'kicad-xml'})
    assert response.status_code==200,response.text
    xml=ET.fromstring(response.content)
    assert xml.findtext('./components/comp[@ref="U1"]/value')=='74F08'
    assert xml.findtext('./components/comp[@ref="U1"]/footprint')=='dip14'
    nets=xml.findall('./nets/net')
    assert [net.attrib['name'] for net in nets]==['SUPPLY']
    assert [node.attrib for node in nets[0]]==[{'ref':'J1','pin':'B01'},{'ref':'U1','pin':'01'}]
    assert client.get(url.replace(revision,'b'*64)).status_code==404


def test_design_archive_picks_only_netlists_for_its_saved_dsn_bytes(client):
    from app import main
    create(client)
    folder=main.ROOT/'local'/'Circuit'/'orcad'
    folder.mkdir()
    saved=b'Capture design bytes'
    current=hashlib.sha256(saved).hexdigest()
    (folder/'Circuit.DSN').write_bytes(saved)
    for revision in (current,'b'*64):
        destination=folder/'pcb-netlist'/revision
        destination.mkdir(parents=True)
        (destination/'pstxnet.dat').write_text(revision)
    response=client.get('/projects/Circuit/orcad/download')
    assert response.status_code==200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert set(archive.namelist())=={'Circuit.DSN',f'pcb-netlist/{current}/pstxnet.dat'}
        assert archive.read('Circuit.DSN')==saved
