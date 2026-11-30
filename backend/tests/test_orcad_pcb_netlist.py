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
    dsn = tmp_path / 'schematic.DSN'
    dsn.write_bytes(b'saved capture design')
    monkeypatch.setattr(orcad_pcb_netlist, 'orcad_root', lambda: root)
    return dsn, executable, configuration


def test_native_pcb_netlist_runs_capture_and_publishes_checked_files(design, monkeypatch):
    dsn, executable, configuration = design

    def fake_netlister(command, **options):
        assert command[0] == str(executable)
        assert command[1:4] == ['-pst', '-d', str(dsn)]
        assert command[6:8] == ['-c', str(configuration)]
        assert command[-4:] == ['-j', 'PCB Footprint', '-hpath', 'HPathForCollision']
        assert options['timeout'] == 180
        output = Path(command[5])
        for file in orcad_pcb_netlist.ARTIFACTS:
            (output / file).write_text('FILE_TYPE = EXPANDEDNETLIST;\n')
        (output / 'netlist.log').write_text('PST netlisting completed.\n')
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    monkeypatch.setattr(orcad_pcb_netlist.subprocess, 'run', fake_netlister)
    result = orcad_pcb_netlist.generate(dsn)
    assert result['text'] == 'FILE_TYPE = EXPANDEDNETLIST;\n'
    assert len(list(dsn.parent.glob('pcb-netlist/*/*.dat'))) == 3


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
