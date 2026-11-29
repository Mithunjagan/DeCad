"""Check native physical-pin conversion without GPU or model weights."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_pairs import circuit_from_xml, parse_native


XML = '''<export><design><sheet number="1"/></design><components>
<comp ref="U1"><value>74HC00</value><libsource lib="74xx" part="74HC00"/></comp>
<comp ref="J1"><value>Conn_01x02</value><libsource lib="Connector_Generic" part="Conn_01x02"/></comp>
</components><nets><net name="SIGNAL"><node ref="U1" pin="12"/><node ref="J1" pin="2"/></net>
<net name="GND"><node ref="U1" pin="7"/><node ref="J1" pin="1"/></net></nets></export>'''


class NativePairsChecks(unittest.TestCase):
    def convert(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'netlist.xml'
            path.write_text(text)
            return circuit_from_xml(path)

    def test_physical_pins_are_preserved_without_reordering(self):
        graph = self.convert(XML)
        self.assertEqual(graph.components[0].library, '74xx:74HC00')
        self.assertEqual([(p.ref, p.pin) for p in graph.nets[0].nodes], [('U1', '12'), ('J1', '2')])

    def test_orphan_and_duplicate_pin_connections_are_rejected(self):
        for text in (XML.replace('pin="7"', 'pin="12"'), XML.replace('ref="U1" pin="7"', 'ref="U9" pin="7"')):
            with self.assertRaises(ValueError):
                self.convert(text)

    def test_hierarchical_export_is_rejected(self):
        with self.assertRaises(ValueError):
            self.convert(XML.replace('<sheet number="1"/>', '<sheet number="1"/><sheet number="2"/>'))

    def test_literal_multiline_kicad_text_is_preserved(self):
        self.assertEqual(parse_native('(kicad_sch (text "line 1\nline 2"))')[1][1], 'line 1\nline 2')

    def test_reference_case_mapping_preserves_physical_nodes_and_value_units(self):
        text=XML.replace('U1','Module1').replace('74HC00','10u')
        graph=self.convert(text)
        self.assertEqual(graph.components[0].ref,'MODULE1')
        self.assertEqual(graph.components[0].value,'10u')
        self.assertEqual(graph.nets[0].nodes[0].ref,'MODULE1')
        self.assertEqual(graph.nets[0].nodes[0].pin,'12')

    def test_case_collision_cannot_merge_two_native_components(self):
        with self.assertRaisesRegex(ValueError,'collide'):
            self.convert(XML.replace('<comp ref="J1">','<comp ref="u1">'))


if __name__ == '__main__':
    unittest.main()
