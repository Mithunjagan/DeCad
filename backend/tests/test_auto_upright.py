import asyncio
from types import SimpleNamespace

from PIL import Image

from app import ingestion, intake


def _circuit(values):
    return SimpleNamespace(components=[SimpleNamespace(value=v) for v in values], warnings=[], image_metadata={})


def _run(tmp_path, monkeypatch, size, upright_values):
    source = tmp_path / 'sheet.png'
    Image.new('L', size, 255).save(source)
    prepared = intake.Prepared(source, [], {})
    seen = []

    async def fake_extract(path, mode=None):
        seen.append(path.name)
        return _circuit(upright_values)
    monkeypatch.setattr(ingestion, 'extract_image', fake_extract)
    monkeypatch.setattr(intake, 'prepare_image', lambda path: intake.Prepared(path, [], {}))
    first = _circuit(['UNKNOWN', '74F244'])
    return asyncio.run(ingestion._upright_if_sideways(source, prepared, first, None)), first, seen


def test_landscape_upload_is_not_turned(tmp_path, monkeypatch):
    result, first, seen = _run(tmp_path, monkeypatch, (300, 200), ['74F244'] * 9)
    assert result is first and seen == []


def test_sideways_upload_keeps_the_upright_reading(tmp_path, monkeypatch):
    result, first, seen = _run(tmp_path, monkeypatch, (200, 300), ['74F244'] * 9)
    assert result is not first and seen == ['sheet.rot90.png']
    assert result.image_metadata['prepared_source'] == 'sheet.rot90.png'
    assert 'sideways' in result.warnings[0]


def test_portrait_drawing_that_reads_worse_turned_stays(tmp_path, monkeypatch):
    result, first, seen = _run(tmp_path, monkeypatch, (200, 300), ['UNKNOWN'])
    assert result is first and seen == ['sheet.rot90.png', 'sheet.rot270.png']
