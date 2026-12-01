from app import review_diagnostics as review


def test_only_recognition_reference_refusal_is_reworded():
    refusal = ('Digital reader: no part references with part numbers were readable. '
               'Try a 300 dpi rescan. The analog/discrete reader could not read it either: no match.')
    result = review.review_refusal(refusal)
    assert 'could not match component references to part numbers' in result
    assert 'also failed' in result
    assert 'dpi' not in result
    genuine = 'The image is only 150x100 pixels, too small to read pin numbers.'
    assert review.review_refusal(genuine) == genuine


def test_package_limits_use_largest_known_exact_alternative(monkeypatch):
    monkeypatch.setattr(review, 'pin_tables', lambda name: [
        {'pins': range(14)}, {'pins': range(16)}, {'pins': []}
    ] if name == '74F00' else [])
    assert review.package_limits(['74f00', '74F00', 'unknown']) == {'74F00': 16}
