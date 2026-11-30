import asyncio
import json

import httpx
import pytest
from PIL import Image

from app import circuit_vision, ingestion, model_runtime, ocr_runtime
from app.engine import OperationError


MODE = 'hybrid_max_accuracy'
WARNING = 'Read by general vision model — check every part and connection'


@pytest.fixture
def readers(tmp_path, monkeypatch):
    env = tmp_path / '.env'
    env.write_text(
        'VISION_FALLBACK_URL=https://provider.example/v1/\n'
        'VISION_FALLBACK_MODEL=schematic-vision\n'
        'VISION_FALLBACK_API_KEY=test-key\n',
        encoding='utf-8',
    )
    monkeypatch.setattr(model_runtime, 'VISION_FALLBACK_ENV', env, raising=False)
    monkeypatch.setenv('S2SDN_ANALOG_FALLBACK', 'on')
    calls = []

    def digital(path):
        calls.append(('hybrid', path.suffix))
        raise ocr_runtime.RecognitionError('hybrid refused')

    def analog(path):
        calls.append(('analog', path.suffix))
        raise OperationError('analog refused')

    monkeypatch.setattr(ocr_runtime, 'extract_digital', digital)
    monkeypatch.setattr(circuit_vision, 'extract', analog)
    image = tmp_path / 'page.png'
    Image.new('RGB', (64, 48), 'white').save(image)
    return image, env, calls


@pytest.fixture
def retry_clock(monkeypatch):
    now = [0]
    delays = []

    async def sleep(delay):
        delays.append(delay)
        now[0] += delay

    monkeypatch.setattr(model_runtime, 'sleep', sleep)
    monkeypatch.setattr(model_runtime, 'monotonic', lambda: now[0])
    return now, delays


def mock_provider(monkeypatch, calls, content=None, *, timeout=False, statuses=()):
    constructor = model_runtime.httpx.AsyncClient
    outcomes = iter(statuses)

    def handle(request):
        calls.append(('vision', request.url.path))
        assert str(request.url) == 'https://provider.example/v1/chat/completions'
        assert request.headers['authorization'] == 'Bearer test-key'
        payload = json.loads(request.content)
        assert payload['model'] == 'schematic-vision'
        assert payload['response_format'] == {'type': 'json_object'}
        assert payload['messages'][1]['content'][0]['type'] == 'image_url'
        assert 'Match this circuit JSON schema' in payload['messages'][1]['content'][-1]['text']
        status = next(outcomes, 200)
        if timeout or status is None:
            raise httpx.ReadTimeout('mock timeout', request=request)
        if status != 200:
            return httpx.Response(status, json={'error': 'mock provider refusal'})
        return httpx.Response(200, json={'choices': [{'message': {'content': content}}]})

    monkeypatch.setattr(
        model_runtime.httpx, 'AsyncClient',
        lambda **kwargs: constructor(transport=httpx.MockTransport(handle), **kwargs),
    )


@pytest.mark.parametrize('base, expected', [
    ('https://provider.example', 'https://provider.example/v1'),
    ('https://generativelanguage.googleapis.com/v1beta/openai/',
     'https://generativelanguage.googleapis.com/v1beta/openai'),
])
def test_hosted_provider_keeps_explicit_base_path(readers, base, expected):
    _, env, _ = readers
    env.write_text(f'VISION_FALLBACK_URL={base}\nVISION_FALLBACK_MODEL=vision\n'
                   'VISION_FALLBACK_API_KEY=test-key\n', encoding='utf-8')
    endpoint, model, _ = model_runtime.vision_fallback_provider()
    assert (endpoint, model) == (expected, 'vision')


def analog_proposal(count):
    return ingestion.Circuit(
        components=[{'ref': 'R1', 'value': '10k'}],
        image_metadata={'visible_symbol_count': count},
    )


def test_last_resort_uses_hosted_transport_and_validates_grouped_graph(readers, monkeypatch):
    image, _, calls = readers
    graph = {
        'components': [
            {'ref': 'IC1A', 'value': '40106', 'x': .25, 'y': .5},
            {'ref': 'IC1B', 'value': '40106'},
            {'ref': 'R1', 'value': '10k'},
        ],
        'nets': [
            {'name': 'OUT', 'confidence': .9, 'nodes': [
                {'ref': 'IC1A', 'pin': '1', 'confidence': .1},
                {'ref': 'IC1A', 'pin': '1'},
                {'ref': 'R1', 'pin': '1', 'confidence': .9},
            ]},
            {'name': 'IN', 'nodes': [{'ref': 'IC1B', 'pin': '3'}]},
        ],
        'physical_pins': [{'ref': 'IC1B', 'pin': '3', 'confidence': .8}],
    }
    mock_provider(monkeypatch, calls, json.dumps(graph))
    result = asyncio.run(ingestion.extract_image(image, MODE))
    assert calls == [('hybrid', '.png'), ('analog', '.png'), ('vision', '/v1/chat/completions')]
    assert [component.ref for component in result.components] == ['IC1', 'R1']
    assert result.image_metadata['units'] == {'IC1': ['A', 'B']}
    assert result.image_metadata['source_size'] == [64, 48]
    assert result.warnings[0] == WARNING
    assert any('ERC:' in warning for warning in result.warnings)
    assert [node.confidence for node in result.nets[0].nodes] == [.1, .3]
    assert all(net.confidence == .3 for net in result.nets)
    assert result.physical_pins[0].confidence == .3
    assert result.image_metadata['erc_actions'][0]['confidence'] == .3
    assert result.review_hotspots[0].ref == 'IC1'
    assert result.review_hotspots[0].confidence == .3


@pytest.mark.parametrize('count, uses_vision', [(2, False), (3, True)])
def test_analog_coverage_threshold(readers, monkeypatch, count, uses_vision):
    image, _, calls = readers

    def analog(path):
        calls.append(('analog', path.suffix))
        return analog_proposal(count)

    monkeypatch.setattr(circuit_vision, 'extract', analog)
    mock_provider(monkeypatch, calls, '{"components":[{"ref":"U1","value":"555"}]}')
    result = asyncio.run(ingestion.extract_image(image, MODE))
    assert [name for name, _ in calls] == ['hybrid', 'analog'] + (['vision'] if uses_vision else [])
    assert result.components[0].ref == ('U1' if uses_vision else 'R1')


def test_no_file_key_disables_hosted_fallback(readers, monkeypatch):
    image, env, calls = readers
    env.write_text('VISION_FALLBACK_URL=https://provider.example/v1\n', encoding='utf-8')
    monkeypatch.setenv('VISION_FALLBACK_API_KEY', 'process-only-key')
    mock_provider(monkeypatch, calls)
    with pytest.raises(OperationError, match='hybrid refused.*analog refused'):
        asyncio.run(ingestion.extract_image(image, MODE))
    assert [name for name, _ in calls] == ['hybrid', 'analog']


@pytest.mark.parametrize('content, timeout, message', [
    ('not circuit JSON', False, 'invalid circuit JSON'),
    ('{"components":[{"ref":"R1","value":"10k"}],"nets":[{"name":"GND","nodes":[{"ref":"X99","pin":"1"}]}]}',
     False, 'invalid circuit JSON'),
    (None, True, 'timed out'),
])
def test_hosted_failure_has_a_clear_message(readers, monkeypatch, retry_clock, content, timeout, message):
    image, _, calls = readers
    mock_provider(monkeypatch, calls, content, timeout=timeout)
    with pytest.raises(OperationError, match=message):
        asyncio.run(ingestion.extract_image(image, MODE))
    attempts = 4 if timeout else 1
    assert [name for name, _ in calls] == ['hybrid', 'analog'] + ['vision'] * attempts


def test_hosted_failure_keeps_partial_analog_with_message(readers, monkeypatch, retry_clock):
    image, _, calls = readers
    monkeypatch.setattr(circuit_vision, 'extract', lambda path: analog_proposal(3))
    mock_provider(monkeypatch, calls, timeout=True)
    result = asyncio.run(ingestion.extract_image(image, MODE))
    assert result.components[0].ref == 'R1'
    assert any('timed out' in warning for warning in result.warnings)


def test_hosted_retries_429_503_and_timeout_in_order(readers, monkeypatch, retry_clock):
    image, _, calls = readers
    _, delays = retry_clock
    mock_provider(monkeypatch, calls, '{"components":[{"ref":"U1","value":"555"}]}',
                  statuses=(429, 503, None, 200))
    result = asyncio.run(ingestion.extract_image(image, MODE))
    assert result.components[0].ref == 'U1'
    assert [name for name, _ in calls] == ['hybrid', 'analog'] + ['vision'] * 4
    assert delays == [2, 5, 10]


@pytest.mark.parametrize('status,attempts,message', [
    (429, 4, 'out of quota'),
    (503, 4, 'temporarily unavailable'),
    (401, 1, 'Check its URL, model, and key'),
])
def test_hosted_http_failure_after_expected_attempts(readers, monkeypatch, retry_clock, status, attempts, message):
    image, _, calls = readers
    mock_provider(monkeypatch, calls, statuses=(status,) * 4)
    with pytest.raises(OperationError, match=message):
        asyncio.run(ingestion.extract_image(image, MODE))
    assert [name for name, _ in calls] == ['hybrid', 'analog'] + ['vision'] * attempts


def test_hosted_request_budget_includes_backoff(readers, monkeypatch, retry_clock):
    image, _, _ = readers
    now, delays = retry_clock
    limits = []

    async def request(client, endpoint, model, key, prompt, images, timeout, *args, **kwargs):
        limits.append(timeout)
        now[0] += timeout
        raise asyncio.TimeoutError

    monkeypatch.setattr(model_runtime, '_openai_vision', request)
    with pytest.raises(OperationError, match='timed out'):
        asyncio.run(ingestion.extract_image(image, MODE))
    assert delays == [2, 5]
    assert limits == [20, 20, 13]
    assert now[0] == 60


@pytest.mark.parametrize('runtime_failed', [False, True])
def test_hybrid_result_or_runtime_failure_stops_the_chain(readers, monkeypatch, runtime_failed):
    image, _, calls = readers

    def digital(path):
        calls.append(('hybrid', path.suffix))
        if runtime_failed:
            raise OperationError('CUDA worker failed')
        return analog_proposal(1)

    monkeypatch.setattr(ocr_runtime, 'extract_digital', digital)
    mock_provider(monkeypatch, calls)
    if runtime_failed:
        with pytest.raises(OperationError, match='CUDA worker failed'):
            asyncio.run(ingestion.extract_image(image, MODE))
    else:
        assert asyncio.run(ingestion.extract_image(image, MODE)).components[0].ref == 'R1'
    assert calls == [('hybrid', '.png')]


def test_pdf_keeps_native_hybrid_then_uses_page_image(readers, monkeypatch):
    import fitz

    image, _, calls = readers
    pdf = image.with_suffix('.pdf')
    with fitz.open() as document:
        document.new_page(width=72, height=72).insert_text((10, 35), 'U1')
        document.save(pdf)
    mock_provider(monkeypatch, calls, '{"components":[{"ref":"U1","value":"555"}]}')
    result = asyncio.run(ingestion.extract_image(pdf, MODE))
    assert result.warnings[0] == WARNING
    assert calls == [('hybrid', '.pdf'), ('analog', '.png'), ('vision', '/v1/chat/completions')]
