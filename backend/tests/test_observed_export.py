import io
import json
import zipfile

import pytest

from app import orcad_capture as oc
from app.observed_export import compare,write_kicad


def test_pcb_readiness_distinguishes_suggestions_and_native_properties():
    from app.observed_export import footprint_readiness
    plan={'IC7':('dip16','standard (by package and pin count)'),
          'R7':('res400','component')}
    summary={'not_in_library':[]}
    missing=footprint_readiness(plan,{'R7':'res400'},summary)
    assert missing['missing']==['IC7'] and not missing['footprint_properties_complete']
    assigned=footprint_readiness(plan,{'IC7':'dip16','R7':'res400'},summary)
    assert assigned['footprint_properties_complete'] and assigned['needs_review']==['IC7']
    assert not assigned['ready'] and not assigned['native_pcb_netlisting_verified']
    wrong=footprint_readiness(plan,{'IC7':'dip14','R7':'res400'},summary)
    assert wrong['readback_mismatches']==['IC7'] and not wrong['ready']


def test_exact_observed_footprint_plan_keeps_explicit_packages(tmp_path,monkeypatch):
    from app.observed_export import footprint_plan
    from app import orcad_library as ol
    monkeypatch.setattr(oc,'library_index',lambda path:{})
    monkeypatch.setattr(ol,'footprint_catalog',lambda root:{'custom_package':'uploaded'})
    source={'components':[{'ref':'IC7','value':'UNLISTED','footprint':'CUSTOM_PACKAGE'}]}
    assert footprint_plan(source,{'IC7':{'3','7'}},tmp_path,tmp_path)=={'IC7':('CUSTOM_PACKAGE','component')}


def graph():
    return {'components':[{'ref':'J1','value':'Header'},{'ref':'U1','value':'UNKNOWN'},
                           {'ref':'R1','value':'unconnected'}],
            'nets':[{'name':'/RESET','nodes':[{'ref':'J1','pin':'B12'},{'ref':'U1','pin':'0'}]},
                    {'name':'a','nodes':[{'ref':'J1','pin':'00'}]},
                    {'name':'A','nodes':[{'ref':'U1','pin':'01'}]}]}


def test_complete_comparison_rejects_extra_connections_and_changed_values():
    source=graph()
    from app.observed_export import facts
    parts,pins=facts(source)
    assert compare(source,parts,pins)['passed']
    assert not compare(source,parts,{**pins,('U1','99'):'a'})['passed']
    assert not compare(source,{**parts,'R1':'changed'},pins)['passed']


def test_exact_orcad_dispatch_does_not_rewrite_reviewed_pin_ids(tmp_path,monkeypatch):
    from app import catalog_pin_solver,observed_export,wire_graph
    source=graph()
    monkeypatch.setattr(catalog_pin_solver,'normalize_graph',lambda graph:pytest.fail('Exact export normalized the review'))
    monkeypatch.setattr(wire_graph,'recover_unlabelled_trees',lambda graph:pytest.fail('Exact export regrouped the review'))
    def export(name,graph,cache_dir,**options):
        assert graph==source and options['preserve_connections']
        raise RuntimeError('Native dispatch verified')
    monkeypatch.setattr(observed_export,'orcad_bundle',export)
    with pytest.raises(RuntimeError,match='Native dispatch verified'):
        oc.save_to_project(tmp_path,'exact',source,tmp_path,preserve_connections=True)


def test_observed_routing_names_all_reviewed_singletons_and_reserves_nc():
    from app.orcad_source_wires import named_nets
    source={'nets':[{'name':'N_IMPLICIT_R1_1','nodes':[{'ref':'R1','pin':'1'}]},
                    {'name':'N_LOCAL','nodes':[{'ref':'R1','pin':'2'},{'ref':'U1','pin':'1'}]},
                    {'name':'NC','nodes':[{'ref':'U1','pin':'2'}]}]}
    assert named_nets(source,include_singletons=True)=={'N_IMPLICIT_R1_1','NC'}
    assert oc.net_aliases(source)['NC']=='NC_2'


def test_wired_export_keeps_singleton_alias_separate_from_capture_numbered_wire(tmp_path, monkeypatch):
    from app import observed_export, orcad_source_layout, orcad_visual_audit

    source = {
        'components': [{'ref': ref, 'value': ref} for ref in ('U1', 'U2', 'U3')],
        'nets': [
            {'name': 'N00100', 'nodes': [{'ref': 'U1', 'pin': '1'}, {'ref': 'U2', 'pin': '2'}]},
            {'name': 'N00835', 'nodes': [{'ref': 'U3', 'pin': '1'}]},
        ],
    }
    labels = []

    def write_design(root, temporary, dsn, library, graph, resolved, generate,
                     expected, footprints, routing_graph, source_image, cache_dir, named_aliases):
        dsn.write_bytes(b'DSN')
        library.write_bytes(b'OLB')
        labels.extend(named_aliases)
        assert expected[('U3', '1')] in named_aliases
        return {}, {}, {}

    def read_design(root, script, dsn):
        # Capture uses N00835 for the anonymous wire independently of our label.
        return '\n'.join([
            'PART U1 U1 U1 dip8', 'PART U2 U2 U2 dip8', 'PART U3 U3 U3 dip8',
            'PIN U1 1 N00835', 'PIN U2 2 N00835', f'PIN U3 1 {labels[0]}',
        ])

    monkeypatch.setattr(oc, 'orcad_root', lambda: tmp_path)
    monkeypatch.setattr(oc, 'drawing', lambda path: [{}])
    monkeypatch.setattr(oc, '_run', read_design)
    monkeypatch.setattr(oc, 'svg', lambda *args, **kwargs: '<svg/>')
    monkeypatch.setattr(oc, 'footprint_summary', lambda *args: {'not_in_library': []})
    monkeypatch.setattr(oc.orcad_library, 'footprint_files', lambda *args: [])
    monkeypatch.setattr(observed_export, 'footprint_plan',
                        lambda graph, *args: {part['ref']: ('dip8', 'component') for part in graph['components']})
    monkeypatch.setattr(observed_export, '_write_wired_design', write_design)
    monkeypatch.setattr(orcad_source_layout, 'verify_positions', lambda *args: {'passed': True})
    monkeypatch.setattr(orcad_visual_audit, 'audit', lambda *args: {})

    data, report = observed_export.orcad_bundle('saved', source, tmp_path, preserve_connections=True)

    assert labels == ['DECAD_N00835']
    assert report['passed'] and report['matched_pins'] == 3
    assert report['electrical_group_errors'] == []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        nets = json.loads(archive.read('netlist.json'))['nets']
    assert {net['name']: net['nodes'] for net in nets} == {
        'N00835': source['nets'][0]['nodes'],
        'DECAD_N00835': source['nets'][1]['nodes'],
    }


def test_actual_kicad_preserves_literal_pins_and_zero_pin_component(tmp_path):
    report=write_kicad(graph(),tmp_path/'native')
    assert report['passed'] and report['components']==3 and report['matched_pins']==4
    assert report['native_readback'] and not report['extra_pins']


@pytest.mark.skipif(not oc.available(),reason='Actual Capture is required')
def test_actual_dsn_preserves_literal_pins_and_reversible_case_aliases(tmp_path):
    data,report=oc.export('observed-edge-cases',graph(),tmp_path,preserve_connections=True)
    assert report['passed'] and report['matched_pins']==4 and not report['extra_pins']
    assert report['net_aliases']['a']!=report['net_aliases']['A']
    assert report['routing']['all_connections_wired']
    assert report['routing']['visible_wire_verification']['passed']
    assert report['routing']['wired_nets']==1
    assert report['routing']['singleton_pins']==2
    assert report['footprints']['placed']==report['footprints']['assigned']
    assert not report['pcb_readiness']['readback_mismatches']
    assert all(report['placed_footprints'].get(ref)==info['footprint']
               for ref,info in json.loads(zipfile.ZipFile(io.BytesIO(data)).read('orcad-mapping.json')).items()
               if info['footprint'])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.read('observed-edge-cases.DSN')
        saved=json.loads(archive.read('verification.json'))
        assert saved['native_readback'] and saved['wrong_values']==[]
