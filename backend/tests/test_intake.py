"""Upload intake: every awkward file is refused with a reason or normalised; clean sheets pass untouched."""
import asyncio

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app import ingestion, intake
from app.engine import OperationError


def schematic(width=1800, height=1200, angle=0.0):
    """Synthetic sheet: boxes, long wires and labels, enough structure to pass the schematic check."""
    image = Image.new('L', (width, height), 255)
    draw = ImageDraw.Draw(image)
    for i in range(6):
        x = 150 + i * 260
        draw.rectangle([x, 300, x + 140, 520], outline=0, width=4)
        for k in range(5):
            y = 330 + k * 40
            draw.line([x - 120, y, x, y], fill=0, width=3)
            draw.text((x - 110, y - 14), f'P{k}', fill=0)
        draw.text((x + 20, 530), f'U{i + 1}', fill=0)
    for y in (150, 800, 1000):
        draw.line([80, y, width - 80, y], fill=0, width=3)
    for x in (100, width - 100):
        draw.line([x, 150, x, 1000], fill=0, width=3)
    return image.rotate(angle, expand=True, fillcolor=255, resample=Image.BICUBIC) if angle else image


def save(tmp_path, name, image, **kw):
    path = tmp_path / name
    image.save(path, **kw)
    return path


@pytest.mark.parametrize('name,content,message', [
    ('empty.jpg', b'', 'empty'),
    ('text.png', b'hello world\n' * 50, 'not a readable image'),
    ('photo.heic', b'\x00\x00\x00\x18ftypheic' + b'\x00' * 64, 'HEIC'),
    ('archive.jpg', b'PK\x03\x04' + b'\x00' * 64, 'Office or archive'),
    ('pdf.png', b'%PDF-1.4\n' + b'\x00' * 64, 'Rename it to .pdf'),
])
def test_wrong_formats_are_refused_with_a_reason(tmp_path, name, content, message):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(OperationError, match=message):
        intake.prepare_image(path)


def test_truncated_tiny_and_huge_images_are_refused(tmp_path):
    good = save(tmp_path, 'good.jpg', schematic().convert('RGB'), quality=90)
    truncated = tmp_path / 'cut.jpg'
    truncated.write_bytes(good.read_bytes()[:2000])
    with pytest.raises(OperationError, match='damaged or incomplete'):
        intake.prepare_image(truncated)
    with pytest.raises(OperationError, match='too small'):
        intake.prepare_image(save(tmp_path, 'tiny.png', Image.new('L', (120, 80), 255)))
    huge = tmp_path / 'huge.png'
    Image.new('1', (11000, 10000), 1).save(huge)
    with pytest.raises(OperationError, match='100 megapixels'):
        intake.prepare_image(huge)


def test_blank_dark_and_non_schematic_images_are_refused(tmp_path):
    with pytest.raises(OperationError, match='blank'):
        intake.prepare_image(save(tmp_path, 'blank.png', Image.new('L', (1600, 1200), 255)))
    noise = Image.fromarray(np.random.default_rng(0).integers(0, 255, (1200, 1600), dtype=np.uint8))
    with pytest.raises(OperationError, match='does not look like a schematic'):
        intake.prepare_image(save(tmp_path, 'noise.png', noise))


def test_clean_sheet_passes_through_unchanged(tmp_path):
    path = save(tmp_path, 'clean.png', schematic().convert('RGB'))
    prepared = intake.prepare_image(path)
    assert prepared.path == path and prepared.notes == []
    assert prepared.metadata['quality']['line_fraction'] > 0.005


def test_skew_alpha_and_16_bit_are_normalised(tmp_path):
    skewed = intake.prepare_image(save(tmp_path, 'skew.png', schematic(angle=4)))
    assert skewed.path.name == 'skew.prepared.png' and any('Straightened' in n for n in skewed.notes)
    rgba = schematic().convert('RGBA')
    rgba.putalpha(Image.eval(schematic(), lambda v: 255 - v))
    alpha = intake.prepare_image(save(tmp_path, 'alpha.png', rgba))
    assert np.asarray(Image.open(alpha.path)).mean() > 200  # transparent background became white
    deep = Image.fromarray(np.asarray(schematic()).astype(np.uint16) * 257)
    wide = intake.prepare_image(save(tmp_path, 'deep.png', deep))
    assert np.asarray(Image.open(wide.path)).min() < 50  # 16-bit ink survived as dark pixels


def test_phone_photo_is_cropped_to_the_page(tmp_path):
    page = np.asarray(schematic(1500, 1000))
    desk = np.full((1600, 2200), 60, np.uint8)
    desk[300:1300, 350:1850] = page
    prepared = intake.prepare_image(save(tmp_path, 'photo.jpg', Image.fromarray(desk), quality=92))
    assert any('Photo detected' in n for n in prepared.notes)
    width, height = Image.open(prepared.path).size
    assert abs(width - 1500) < 60 and abs(height - 1000) < 60


def test_rotate_upload_turns_clockwise(tmp_path):
    path = save(tmp_path, 'wide.png', schematic())
    turned = intake.rotate_upload(path, 1)
    assert turned.name == 'wide.rot90.png' and Image.open(turned).size == (1200, 1800)


def test_damaged_pdf_is_refused_before_recognition(tmp_path):
    path = tmp_path / 'bad.pdf'
    path.write_bytes(b'%PDF-1.7\n' + bytes(range(256)) * 8)
    with pytest.raises(OperationError, match='damaged PDF'):
        asyncio.run(ingestion.ingest(path))


def test_unexpected_recognizer_errors_become_clear_messages(tmp_path, monkeypatch):
    async def broken(path, mode=None):
        raise KeyError('pins')
    monkeypatch.setattr(ingestion, '_extract_image', broken)
    path = save(tmp_path, 'clean.png', schematic())
    with pytest.raises(OperationError, match='Recognition stopped on this file'):
        asyncio.run(ingestion.extract_upload(path))


def test_multi_unit_references_become_one_part():
    graph = {'components': [{'ref': 'IC1A', 'value': '40106'}, {'ref': 'IC1B', 'value': '40106'}, {'ref': 'R1', 'value': '10M'}],
             'nets': [{'name': 'OSC', 'nodes': [{'ref': 'IC1A', 'pin': '1'}, {'ref': 'R1', 'pin': '1'}]},
                      {'name': 'OUT', 'nodes': [{'ref': 'IC1B', 'pin': '4'}, {'ref': 'R1', 'pin': '2'}]}],
             'image_metadata': {'pin_anchors': [{'ref': 'IC1A', 'pin': '1', 'x': 1, 'y': 1}]}}
    circuit = ingestion.Circuit.from_image_graph(graph)
    assert [c.ref for c in circuit.components] == ['IC1', 'R1']
    assert {(n.ref, n.pin) for net in circuit.nets for n in net.nodes} == {('IC1', '1'), ('R1', '1'), ('IC1', '4'), ('R1', '2')}
    assert circuit.image_metadata['units'] == {'IC1': ['A', 'B']}
    clash = {**graph, 'nets': [{'name': 'A', 'nodes': [{'ref': 'IC1A', 'pin': '1'}]}, {'name': 'B', 'nodes': [{'ref': 'IC1B', 'pin': '1'}]}]}
    pins = {(n.ref, n.pin) for net in ingestion.Circuit.from_image_graph(clash).nets for n in net.nodes}
    assert pins == {('IC1', '1'), ('IC1', '1/B')}


def test_hybrid_refusal_falls_back_to_the_discrete_reader_with_low_confidence(monkeypatch, tmp_path):
    from app import ocr_runtime, circuit_vision
    def refuse(path):
        raise ocr_runtime.RecognitionError('no part references with part numbers were readable.')
    found = ingestion.Circuit(components=[ingestion.Component(ref='R1', value='10k'), ingestion.Component(ref='C1', value='100n')],
                              nets=[ingestion.Net(name='OUT', nodes=[ingestion.Node(ref='R1', pin='2'), ingestion.Node(ref='C1', pin='1')])])
    monkeypatch.setattr(ocr_runtime, 'extract_digital', refuse)
    monkeypatch.setattr(circuit_vision, 'extract', lambda path: found.model_copy(deep=True))
    circuit = asyncio.run(ingestion._extract_image(tmp_path / 'x.png', 'hybrid_max_accuracy'))
    assert circuit.image_metadata['recognizer'] == 'analog_fallback'
    assert circuit.nets[0].confidence == 0.35 and all(n.confidence == 0.35 for n in circuit.nets[0].nodes)
    assert circuit.warnings[0].startswith('Low confidence')
    def unreadable(path):
        raise OperationError('No supported R/C/V symbols and reference/value pairs found.')
    monkeypatch.setattr(circuit_vision, 'extract', unreadable)
    with pytest.raises(OperationError, match='no part references.*analog/discrete reader could not read it either'):
        asyncio.run(ingestion._extract_image(tmp_path / 'x.png', 'hybrid_max_accuracy'))
