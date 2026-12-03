import numpy as np
from app import digital_vision as dv
from app import orcad_capture as oc


def test_pin_numbers_repair_ocr_confusions():
    assert dv.as_number('11') == '11'
    assert dv.as_number('1!') == '11'
    assert dv.as_number('1!1') == '111'          # impossible pins are removed later by the library check
    assert dv.as_number('O7') == '07'
    assert dv.as_number('YD') is None
    assert dv.as_number('0') is None


def test_word_runs_split_on_wide_gaps_only():
    mask = np.zeros((10, 60), np.uint8)
    mask[:, 0:8] = 255; mask[:, 11:19] = 255     # one word: 3 px gap
    mask[:, 40:50] = 255                         # next word: 21 px gap
    assert dv._runs(mask, 0, 10) == [(0, 19), (40, 50)]
    assert dv._runs(mask, 1, 2) == [(0, 10)]


def test_reference_normalization():
    assert dv.normalize_ref('U15') == 'U15'
    assert dv.normalize_ref('UO7') == 'U07'
    assert dv.normalize_ref('NAMUT15') is None
    assert dv.normalize_ref('R5') == 'R5'


def test_segment_distance_and_bridge():
    s = dv.Seg(0, 10, 100, 10, 2.0, True)
    assert s.dist(50, 13) == 3 and s.dist(110, 10) == 10
    page = dv.Page(gray=None, binary=None, hlines=None, vlines=None, text=np.zeros((5, 5), np.uint8))
    merged = dv._bridge([dv.Seg(0, 10, 100, 10, 2, True), dv.Seg(110, 11, 200, 11, 2, True), dv.Seg(400, 10, 500, 10, 2, True)], page)
    assert [(m.x0, m.x1) for m in merged] == [(0, 200), (400, 500)]


def test_inline_connector_label_joins_one_facing_unlabelled_stub():
    port = {'ref': 'J1', 'pin': '3'}
    signal = {'ref': 'U1', 'pin': '7'}
    nearby = {'ref': 'U2', 'pin': '2'}
    graph = {
        'components': [{'ref': 'J1', 'value': 'CONNECTOR'}],
        'nets': [{'name': name, 'nodes': [pin]} for name, pin in
                 [('SYNC', port), ('N00010', signal), ('N00011', nearby)]],
        'image_metadata': {
            'character_height': 20,
            'pin_anchors': [{**pin, 'wire': i, 'x': x, 'y': y} for i, (pin, x, y) in
                            enumerate([(port, 210, 100), (signal, 20, 100), (nearby, 20, 115)])],
            'wires': [{'id': i, 'p0': [x, y], 'p1': [right, y]} for i, (x, y, right) in
                      enumerate([(210, 100, 264), (20, 100, 122), (20, 115, 122)])],
            'external_labels': [{'text': 'SYNC', 'bbox': [130, 90, 230, 110], 'confidence': .95, 'wire': 0}],
        },
    }
    joined = dv.join_connector_end_labels(graph)
    assert [(n['name'], n['nodes']) for n in joined['nets']] == [('SYNC', [port, signal]), ('N00011', [nearby])]

    graph['image_metadata']['wires'][2]['p0'][1] = 104
    graph['image_metadata']['wires'][2]['p1'][1] = 104
    graph['image_metadata']['pin_anchors'][2]['y'] = 104
    assert dv.join_connector_end_labels(graph) is graph


def test_ground_symbol_requires_three_parallel_hatches_on_wire_end():
    import cv2

    mask = np.zeros((180, 240), np.uint8)
    ground = dv.Seg(30, 96, 90, 96, 3, True)
    elbow = dv.Seg(150, 96, 210, 96, 3, True)
    leads = [dv.Seg(x, 20, x, 96, 3, False) for x in (60, 180)]
    for line in (*leads, ground, elbow):
        cv2.line(mask, *line.ends(), 255, 3)
    for x in (30, 60, 90):
        cv2.line(mask, (x, 96), (x - 15, 130), 255, 2)
    cv2.line(mask, (180, 96), (165, 130), 255, 2)

    assert dv.ground_symbol_wires(mask, [ground, elbow], leads, 36) == {0: (60, 96, 60)}
    turned = np.ascontiguousarray(mask.T)
    transpose = lambda s: dv.Seg(s.y0, s.x0, s.y1, s.x1, s.thick, not s.horizontal)
    assert dv.ground_symbol_wires(turned, list(map(transpose, [ground, elbow])), list(map(transpose, leads)), 36) == {
        0: (96, 60, 60),
    }


def test_connector_pins_map_din96_rows():
    assert oc.connector_package(['B12', 'C5']) == ('Connector.olb', 'DIN96')
    assert oc.connector_package(['22', '40']) == ('Connector.olb', 'CON40A')
    assert oc.connector_pin('DIN96', 'A1') == '1'
    assert oc.connector_pin('DIN96', 'B12') == '44'
    assert oc.connector_pin('DIN96', 'C32') == '96'
    assert oc.connector_pin('CON40A', '7') == '7'


def test_part_number_repair_needs_a_unique_library_match():
    index = {'74F08': [], '74F32': [], '74LS85': [], '74LS86': []}
    assert oc.correct_value('74508', index) == '74F08'
    assert oc.correct_value('74LS8X', index) == '74LS8X'   # two candidates: left for review
    assert oc.correct_value('74F32', index) == '74F32'


def test_tied_wire_labels_use_the_printed_baseline_independent_of_order():
    wire = dv.Seg(0, 100, 300, 100, 2, True)
    above = ('DATA5', dv.Token('DATA5', .85, 120, 80, 160, 102))
    below = ('DATA4', dv.Token('DATA4', .99, 120, 100, 160, 120))
    assert dv.choose_wire_label([above, below], wire) == 'DATA5'
    assert dv.choose_wire_label([below, above], wire) == 'DATA5'
    # A real majority continues to beat a single geometrically better reading.
    assert dv.choose_wire_label([above, below, below], wire) == 'DATA4'


def test_tied_vertical_wire_labels_use_the_right_edge():
    wire = dv.Seg(100, 0, 100, 300, 2, False)
    left = ('BUS7', dv.Token('BUS7', .85, 80, 120, 102, 160, True))
    right = ('BUS6', dv.Token('BUS6', .99, 100, 120, 120, 160, True))
    assert dv.choose_wire_label([right, left], wire) == 'BUS7'


def test_literal_bus_ranges_and_entry_labels_keep_the_index_and_scope():
    from app.bus_members import expand_bus_range

    assert expand_bus_range('D[0..7]') == tuple(f'D{i}' for i in range(8))
    assert expand_bus_range('A0-A15') == tuple(f'A{i}' for i in range(16))
    assert expand_bus_range('D0..D7') == expand_bus_range('D[0..7]')
    assert expand_bus_range('DATA<3:0>') == ('DATA3', 'DATA2', 'DATA1', 'DATA0')
    assert expand_bus_range('D0-A7') == ()
    tokens = [dv.Token('P2.D[0..7]', .95, 0, 0, 80, 20)]
    assert {'P2.D0', 'P2.D7'} <= dv.label_vocabulary(tokens)
    assert dv.strip_label_options(['P2.D[04]:7'], dv.label_vocabulary(tokens)) == ['P2.D4']
    assert dv.normalize_pin_label('A[08]') == 'A8'


def test_bus_spelling_correction_requires_one_declared_family_and_a_lone_alias():
    from app.bus_members import apply_declared_bus_names

    def declaration(text):
        return dv.Token(text, .95, 0, 0, 100, 20)

    graph = {'nets': [{'name': 'IN3', 'nodes': [{'ref': 'U1', 'pin': '5'}]},
                      {'name': 'LN3', 'nodes': [{'ref': 'U2', 'pin': '1'}]}]}
    updated = apply_declared_bus_names(graph, [declaration('IN[0..7]')])
    assert updated['nets'] == [{'name': 'IN3', 'nodes': [{'ref': 'U1', 'pin': '5'}, {'ref': 'U2', 'pin': '1'}]}]
    assert apply_declared_bus_names(graph, [declaration('IN[0..7]'), declaration('LN[0..7]')]) is graph
    graph['nets'].append({'name': 'LN4', 'nodes': [{'ref': 'U3', 'pin': '1'}]})
    assert apply_declared_bus_names(graph, [declaration('IN[0..7]')]) is graph


def test_pin_evidence_repairs_a_clipped_bus_header_without_extending_outliers():
    toks = [dv.Token('CC1:16]', .98, 0, 0, 100, 20), dv.Token('BB[1:16]', .98, 0, 30, 100, 50)]
    reads = [f'CC{i}' for i in range(11, 17)] + [f'BB{i}' for i in range(1, 17)] + ['BB97']
    vocab = dv.label_vocabulary(toks, reads)
    assert {'CC1', 'CC16', 'BB16'} <= vocab
    assert 'C16' not in vocab and 'BB96' not in vocab and 'BB97' not in vocab


def test_family_repairs_preserve_the_read_index_and_supported_names():
    vocab = {f'{p}{i}' for p in ('CC', 'BB', 'DD', 'AR', 'INADD', 'AAA', 'PRAD') for i in range(17)}
    for text, expected in [('C16', 'CC16'), ('B10', 'BB10'), ('TTTTTD4', 'DD4'), ('ART1', 'AR11')]:
        assert dv.snap_label(text, vocab) == expected
    assert dv.snap_label('C99', vocab) == 'C99'
    assert dv.strip_label_options(['C12', 'CC12'], vocab)[0] == 'CC12'
    assert dv.strip_label_options(['AAAS', 'AAA5'], vocab)[0] == 'AAA5'
    assert dv.strip_label_options(['INADD', '1NADD7'], vocab)[0] == 'INADD7'
    assert dv.strip_label_options(['INADDI0'], vocab)[0] == 'INADD10'
    assert dv.strip_label_options(['PRADS', 'PRAD5'], vocab)[0] == 'PRAD5'


def test_missing_row_index_requires_two_neighbours_and_an_existing_family_member():
    def row(axis, reading, options=None):
        return {'ref': 'U1', 'side': (1, 0), 'edge': 200, 'axis': axis,
                'labels': [reading], 'options': options or [reading], 'fixed': reading}
    vocab = {f'BB{i}' for i in range(1, 17)}
    rows = [row(60, 'BB'), row(100, 'BB7'), row(140, 'BB6')]
    dv.resolve_strip_rows(rows, vocab, 31)
    assert rows[0]['fixed'] == 'BB8'
    rows = [row(60, 'BB'), row(100, 'BB7'), row(140, 'BB6')]
    dv.resolve_strip_rows(rows, vocab - {'BB8'}, 31)
    assert rows[0]['fixed'] == 'BB'
    rows = [row(60, 'BBFLAG'), row(100, 'BB7'), row(140, 'BB6')]
    dv.resolve_strip_rows(rows, vocab, 31)
    assert rows[0]['fixed'] == 'BBFLAG'
    rows = [row(0, 'ADDA15'), row(40, 'ADDA14'), row(80, 'ADDA1', ['ADDA1', 'ADDA13'])]
    dv.resolve_strip_rows(rows, {f'ADDA{i}' for i in range(16)}, 31)
    assert rows[-1]['fixed'] == 'ADDA13'


def test_clipped_prefix_index_correction_requires_three_independent_rows():
    def row(axis, text, options=None):
        return {'ref':'U1','side':(0,1),'edge':200,'axis':axis,
                'labels':[text],'options':options or [text],'fixed':text}
    vocab={f'INST{i}' for i in range(12)} | {'INSI1'}
    rows=[row(0,'INST6'),row(40,'INS1',['INST1','INSI1']),row(80,'INST8'),row(120,'INST9')]
    dv.resolve_strip_rows(rows,vocab,31)
    assert rows[1]['fixed']=='INST7'
    rows=[row(0,'INST6'),row(40,'INS1',['INST1','INSI1']),row(80,'INST8')]
    dv.resolve_strip_rows(rows,vocab,31)
    assert rows[1]['fixed']=='INS1'
    rows=[row(0,'INST6'),row(40,'INST1'),row(80,'INST8'),row(120,'INST9')]
    dv.resolve_strip_rows(rows,vocab,31)
    assert rows[1]['fixed']=='INST1'
    rows=[row(0,'INST6'),row(40,'INS1',['INST1','INSI1']),row(80,'INST8'),row(120,'INST9')]
    rows[-1]['ref']='U2'
    dv.resolve_strip_rows(rows,vocab,31)
    assert rows[1]['fixed']=='INS1'
    rows=[row(0,'INST11',['INST11','INSI11']),row(40,'NST10',['INST10','TNST10']),
          row(120,'INST8'),row(160,'INS1',['INST1','INSI1'])]
    dv.resolve_strip_rows(rows,vocab,31)
    assert rows[-1]['fixed']=='INST7'
    rows[2]['options']=['INST8','INSI8']
    rows[-1]['fixed']='INS1'
    dv.resolve_strip_rows(rows,vocab,31)
    assert rows[-1]['fixed']=='INS1'


def test_split_pin_digit_requires_agreeing_readers_duplicate_number_and_row_family():
    rows = {'top':[(k,'U1',k*40) for k in range(4)], 'bottom':[(4,'U1',0)]}
    def original():
        return {0:('1',['7DATA6','7DATA6']),1:('12',['DATA3']),2:('14',['DATA4']),
                3:('16',['DATA5']),4:('1',['OUT0'])}
    reads=original()
    assert dv.recover_split_pin_digits(rows,reads)==[('U1','1','17')]
    assert reads[0]==('17',['DATA6']) and reads[4]==('1',['OUT0'])
    for change in ({0:('1',['7DATA6'])}, {0:('1',['7DATA6','2DATA6'])},
                   {0:('1',['8DATA6','8DATA6'])}, {3:('16',['OTHER5'])},
                   {4:('17',['OUT0'])}, {4:('2',['OUT0'])}):
        reads=original();reads.update(change)
        assert dv.recover_split_pin_digits(rows,reads)==[]


def test_passive_value_slips_and_punctuated_references():
    from app.digital_vision import passive_value, normalize_ref
    assert passive_value('!x00') == '1K00' and passive_value('1K0C') == '1K00' and passive_value('IKOO') == '1K00'
    assert passive_value('330R') == '330R' and passive_value('74F244') == '74F244'
    assert normalize_ref('>R15') == 'R15' and normalize_ref('DD1') is None


def test_wide_value_slips_only_make_standard_values():
    from app.digital_vision import passive_value
    assert passive_value('!4R15') == '!4R15' and passive_value('1K0D') == '1K00'


def test_low_dpi_scan_pages_are_detected_and_missing_sr_model_falls_back(tmp_path, monkeypatch):
    import fitz
    import numpy as np
    from app import digital_vision as dv
    image = tmp_path / 'scan.png'
    import cv2
    cv2.imwrite(str(image), np.full((400, 600), 255, np.uint8))
    for dpi, expected in ((150, True), (300, False)):
        with fitz.open() as doc:
            page = doc.new_page(width=600 / dpi * 72, height=400 / dpi * 72)
            page.insert_image(page.rect, filename=str(image))
            found = dv.scanned_page(page)
            assert (found is not None) == expected
            if found is not None:
                assert found[0].shape == (400, 600) and round(found[1]) == dpi
    monkeypatch.setenv('S2SDN_SR_MODEL', str(tmp_path / 'missing.onnx'))
    dv._SR.clear(); dv.SR_NOTES.clear()
    out = dv.upsample(np.zeros((10, 12), np.uint8), 2.0, 'realesrgan')
    assert out.shape == (20, 24) and dv.SR_NOTES and 'cubic' in dv.SR_NOTES[0]


def _clear_page(h=400, w=400):
    blank = np.zeros((h, w), np.uint8)
    return dv.Page(gray=255 - blank, binary=blank, hlines=blank, vlines=blank, text=blank)


def test_passive_reference_and_value_rereads(monkeypatch):
    page = _clear_page()
    monkeypatch.setattr(dv, 'read_text_model', lambda page, *a, **k: ('R17', 0.997))
    toks = [dv.Token('>r', 0.87, 100, 100, 150, 130), dv.Token('iKOO', 0.42, 100, 135, 170, 165)]
    assert dv.passive_rereads(page, toks, 30) == ['>r->R17'] and toks[0].text == 'R17'
    monkeypatch.setattr(dv, 'read_text_model', lambda page, *a, **k: ('R17', 0.9))
    toks = [dv.Token('>r', 0.87, 100, 100, 150, 130), dv.Token('iKOO', 0.42, 100, 135, 170, 165)]
    assert dv.passive_rereads(page, toks, 30) == []                                   # not confident enough
    # value line fused into another box: read below the reference, both readers must agree
    monkeypatch.setattr(dv, 'read_text_model', lambda page, *a, **k: ('1K00', 0.97))
    monkeypatch.setattr(dv, '_ocr_box', lambda page, x0, y0, x1, y1, rotate: dv.Token('1Ko', 0.54, x0, y0, x1, y1))
    toks = [dv.Token('>R15', 0.93, 100, 100, 160, 130)]
    assert dv.passive_rereads(page, toks, 30) == ['R15 value 1K00'] and toks[-1].text == '1K00'
    monkeypatch.setattr(dv, '_ocr_box', lambda page, x0, y0, x1, y1, rotate: dv.Token('4K7', 0.54, x0, y0, x1, y1))
    toks = [dv.Token('>R15', 0.93, 100, 100, 160, 130)]
    assert dv.passive_rereads(page, toks, 30) == []                                   # readings disagree
    page.soft = page.gray
    assert dv.passive_rereads(page, [dv.Token('>r', 0.87, 100, 100, 150, 130)], 30) == []   # never on blurred input


def test_switch_terminals_are_aligned_rings_larger_than_glyph_holes():
    import cv2
    binary = np.zeros((400, 400), np.uint8)
    for y in (100, 145, 190):                                  # three open terminal circles, ~0.6 ch
        cv2.circle(binary, (200, y), 10, 255, 3)
    cv2.circle(binary, (300, 300), 5, 255, 2)                  # a glyph-sized hole: ignored
    page = dv.Page(gray=255 - binary, binary=binary, hlines=binary * 0, vlines=binary * 0, text=binary)
    near = dv.Token('S3', 0.9, 225, 90, 260, 115)
    assert len(dv.switch_terminals(page, near, 30)) == 3
    assert dv.switch_terminals(page, dv.Token('S4', 0.9, 280, 290, 310, 310), 30) == []
    page.soft = page.gray
    assert dv.switch_terminals(page, near, 30) == []          # clear sheets only


def test_resistor_reference_read_as_p_needs_its_value_and_the_fine_tuned_reading(monkeypatch):
    page = _clear_page()
    monkeypatch.setattr(dv, 'read_text_model', lambda page, *a, **k: ('R14', 0.61))
    toks = [dv.Token('P14', 0.9, 100, 100, 160, 130), dv.Token('!koo', 0.77, 104, 135, 170, 165)]
    assert dv.passive_rereads(page, toks, 30) == ['P14->R14'] and toks[0].text == 'R14'
    toks = [dv.Token('P14', 0.9, 100, 100, 160, 130)]                         # no value beside it: a connector
    assert dv.passive_rereads(page, toks, 30) == [] and toks[0].text == 'P14'
    monkeypatch.setattr(dv, 'read_text_model', lambda page, *a, **k: ('P14', 0.9))
    toks = [dv.Token('P14', 0.9, 100, 100, 160, 130), dv.Token('!koo', 0.77, 104, 135, 170, 165)]
    assert dv.passive_rereads(page, toks, 30) == []


def test_lowres_74_family_copies_snap_to_a_unique_clean_reading_on_the_sheet():
    T = lambda text, conf=0.8: dv.Token(text, conf, 0, 0, 10, 10)
    toks = [T('74F374', 0.92), T('945374', 0.77), T('74F244', 0.9), T('945244', 0.6), T('7F244', 0.5), T('945240', 0.6)]
    dv.snap_part_numbers(toks)
    assert [t.text for t in toks] == ['74F374', '74F374', '74F244', '74F244', '7F244', '945240']
    toks = [T('74F374', 0.92), T('74S374', 0.9), T('945374', 0.77)]       # two candidates: left alone
    dv.snap_part_numbers(toks)
    assert toks[2].text == '945374'


def test_tiny_sheet_geometry_falls_back_to_cubic_without_the_model(tmp_path, monkeypatch):
    import cv2
    img = np.full((700, 1000), 255, np.uint8)
    for x in range(100, 900, 40):
        cv2.line(img, (x, 100), (x, 600), 0, 1)
        cv2.putText(img, 'A1', (x + 3, 300), cv2.FONT_HERSHEY_PLAIN, 0.5, 0, 1)
    path = tmp_path / 'tiny.png'; cv2.imwrite(str(path), img)
    monkeypatch.setenv('S2SDN_SR_MODEL', str(tmp_path / 'missing.onnx'))
    dv._SR.clear()
    page = dv.prepare(path)
    assert page.scale > 1 and page.faint_lines is not None
    assert any('Super-resolution unavailable' in n for n in page.notes)
    monkeypatch.setenv('S2SDN_LOWRES_GEOMETRY', 'cubic')
    old = dv.prepare(path)
    assert (old.binary == page.binary).all()                                 # same path as before when SR is missing


def test_resistance_codes_are_no_value_for_capacitors_diodes_or_crystals():
    assert not dv.value_fits_reference('D2', '2K') and not dv.value_fits_reference('C4', '2K')
    assert not dv.value_fits_reference('Y5', '2R50') and not dv.value_fits_reference('C33', '198R888')
    assert dv.value_fits_reference('R5', '1K00') and dv.value_fits_reference('C1', '100N')
    assert dv.value_fits_reference('D3', '1N4148') and dv.value_fits_reference('Y1', '8M')


def test_detector_ic_bodies_only_unnamed_outlines_with_pin_wires(monkeypatch):
    from app import detector_proposals as dp
    blank = np.zeros((1000, 1000), np.uint8)
    page = dv.Page(gray=255 - blank, binary=blank, hlines=blank, vlines=blank, text=blank)
    outline, named = (100, 100, 300, 300), (500, 100, 700, 300)
    monkeypatch.setattr(dp, 'detect', lambda gray: [
        {'cls': 'ic', 'score': 0.7, 'bbox': [90, 90, 310, 310]},       # unnamed traced outline: proposed
        {'cls': 'ic', 'score': 0.9, 'bbox': [490, 90, 710, 310]},      # a recognized body: never proposed
        {'cls': 'ic', 'score': 0.8, 'bbox': [100, 600, 300, 800]},     # no traced outline: nothing to anchor pins
        {'cls': 'resistor', 'score': 0.9, 'bbox': [100, 100, 300, 300]}])
    pins = [dv.Seg(40, y, 100, y, 3, True) for y in (150, 200, 250)] + [dv.Seg(440, y, 500, y, 3, True) for y in (150, 200, 250)]
    assert dv.detected_ic_bodies(page, [outline, named], [named], pins, 30) == [(outline, 0.7)]
    assert dv.detected_ic_bodies(page, [outline, named], [named], pins[:2], 30) == []    # fewer than three pin wires
    monkeypatch.setenv('S2SDN_IC_PROPOSALS', 'off')
    assert dv.detected_ic_bodies(page, [outline, named], [named], pins, 30) == []
    monkeypatch.delenv('S2SDN_IC_PROPOSALS')
    monkeypatch.setattr(dp, 'detect', lambda gray: (_ for _ in ()).throw(RuntimeError('no model')))
    assert dv.detected_ic_bodies(page, [outline, named], [named], pins, 30) == []          # optional; never fails recognition


def test_resistor_hints_are_on_by_default_and_never_near_a_recognized_passive(monkeypatch):
    from app import detector_proposals as dp
    blank = np.zeros((2000, 2000), np.uint8)
    page = dv.Page(gray=255 - blank, binary=blank, hlines=blank, vlines=blank, text=blank)
    monkeypatch.setattr(dp, 'detect', lambda gray: [
        {'cls': 'resistor', 'score': 0.9, 'bbox': [100, 100, 140, 260]},     # a recognized R sits beside it
        {'cls': 'resistor', 'score': 0.85, 'bbox': [1000, 1000, 1040, 1160]}, # nothing recognized nearby: hint
        {'cls': 'resistor', 'score': 0.6, 'bbox': [1500, 100, 1540, 260]},    # below the score threshold
        {'cls': 'ic', 'score': 0.9, 'bbox': [1500, 1500, 1800, 1800]}])
    passives = [(170, 180)]
    monkeypatch.setenv('S2SDN_RESISTOR_HINTS', 'off')
    assert dv.resistor_hints(page, passives) == []
    monkeypatch.delenv('S2SDN_RESISTOR_HINTS')
    hints = dv.resistor_hints(page, passives)
    assert [h['bbox'] for h in hints] == [[1000, 1000, 1040, 1160]]
    assert hints[0]['reason'].startswith('Possible missed part — confirm?') and 'ref' not in hints[0]
    assert hints[0]['confidence'] <= 0.4
