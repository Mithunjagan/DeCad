import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import orcad_pcb_netlist
from app.engine import OperationError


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
            (output / file).write_bytes(b'output for original save')
        (output / 'netlist.log').write_text('PST netlisting completed.\n')
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    monkeypatch.setattr(orcad_pcb_netlist.subprocess, 'run', fake_netlister)
    assert orcad_pcb_netlist.generate(dsn)['text'] == 'output for original save'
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
