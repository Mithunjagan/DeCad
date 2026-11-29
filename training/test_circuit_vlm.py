"""No-GPU checks for conflicting graph outputs and answer-free inputs."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from circuit_vlm import parse_graph, read_manifest


class GraphProtocol(unittest.TestCase):
    def test_shared_wire_preserves_physical_pins_and_value(self):
        graph = parse_graph(json.dumps({'components':[
            {'ref':'U1','value':'UnknownNewIC','pins':{'A1':'DATA','A2':'GND'}},
            {'ref':'J2','value':'CONN','pins':{'4':'DATA'}}], 'warnings':[]}))
        self.assertEqual(graph['nets'][0], {'name':'DATA','nodes':[{'ref':'U1','pin':'A1'}, {'ref':'J2','pin':'4'}]})
        self.assertEqual(graph['components'][0]['value'], 'UnknownNewIC')

    def test_duplicate_pin_cannot_silently_overwrite_a_short(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            parse_graph('{"components":[{"ref":"U1","value":"X","pins":{"1":"GND","1":"VCC"}}],"warnings":[]}')

    def test_duplicate_reference_is_rejected(self):
        item={'ref':'U1','value':'X','pins':{}}
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            parse_graph(json.dumps({'components':[item,item], 'warnings':[]}))

    def test_empty_output_requires_explanation(self):
        with self.assertRaises(ValueError):parse_graph('{"components":[],"warnings":[]}')
        self.assertEqual(parse_graph('{"components":[],"warnings":["unreadable"]}')['nets'], [])

    def test_unresolved_terminals_never_create_a_shared_short(self):
        row={'components':[{'ref':'J1','value':'CONN','pins':{'1':None,'2':None}}],'warnings':[]}
        graph=parse_graph(json.dumps(row))
        self.assertEqual(graph['nets'],[])
        self.assertEqual(len(graph['warnings']),2)
        row['components'][0]['pins']={'1':'UNKNOWN','2':'UNKNOWN'}
        with self.assertRaisesRegex(ValueError,'shared electrical net'):parse_graph(json.dumps(row))

    def test_answers_cannot_enter_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'source.jpg').write_bytes(b'real file bytes')
            row={'id':'heldout','image':'source.jpg','image_sha256':hashlib.sha256(b'real file bytes').hexdigest(),
                 'image_origin':'real_scan'}
            (root/'cases.jsonl').write_text(json.dumps(row)+'\n')
            self.assertEqual(len(read_manifest(root)),1)
            row['circuit']={'components':[]}
            (root/'cases.jsonl').write_text(json.dumps(row)+'\n')
            with self.assertRaisesRegex(ValueError,'answer'):read_manifest(root)


if __name__ == '__main__':unittest.main()
