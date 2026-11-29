"""Offline checks: no GPU, model download, production writes or Kaggle account."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kaggle_tools as kt


def report(f1=0.5, failed=False):
    metrics = {'component_ref_value_library': {'precision': f1, 'recall': f1, 'f1': f1},
               'exact_graph_match': False}
    return {'dataset_sha256': 'abc', 'split': 'validation', 'profile': '7b-t4',
            'protocol': 'same', 'complete': True,
            'checks': [{'sample_id': 'a', 'metrics': metrics, 'failed': failed}]}


class KaggleChecks(unittest.TestCase):
    def test_conversion_cannot_self_approve_image_review(self):
        sys.path.insert(0, str(kt.ROOT))
        from tools.convert_amsnet import convert_amsnet
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = root / 'raw' / 'AMSnet1.0' / '0'
            raw.mkdir(parents=True)
            (raw / '0.cir').write_text('R1 IN 0 1k\n.end\n')
            # Deliberately unrelated image: parsing valid SPICE cannot review it.
            Image.new('RGB', (64, 64), 'white').save(raw / '0.jpg')
            convert_amsnet(root / 'raw', root / 'converted')
            row = json.loads((root / 'converted/0/circuit.json').read_text())
            self.assertEqual(row['image_source_review'], 'required')

    def test_gate_requires_improvement_and_rejects_regression(self):
        self.assertFalse(kt.compare_reports(report(), report())['measured_gate_passed'])
        self.assertTrue(kt.compare_reports(report(), report(.6))['measured_gate_passed'])
        result = kt.compare_reports(report(.8), report(.6))
        self.assertFalse(result['measured_gate_passed'])
        self.assertEqual(result['regressions'][0]['sample_id'], 'a')
        self.assertFalse(result['release_approved'])

    def test_synthetic_origin_and_pseudo_labels_are_rejected(self):
        for update in ({'image_origin':'ai_generated'}, {'ai_generated':True},
                       {'annotation_source':'pseudo_label'}):
            with tempfile.TemporaryDirectory() as temp:
                data=self.make_dataset(Path(temp))
                path=data/'train.jsonl'; row=json.loads(path.read_text())
                row.update(update); path.write_text(json.dumps(row)+'\n')
                with self.assertRaises(ValueError): kt.dataset_audit(data)

    def test_aggregate_improvement_cannot_hide_one_sample_regression(self):
        old, new = report(.5), report(.4)
        second = copy.deepcopy(report(.1)['checks'][0]); second['sample_id'] = 'b'
        old['checks'].append(second)
        second = copy.deepcopy(report(.9)['checks'][0]); second['sample_id'] = 'b'
        new['checks'].append(second)
        self.assertFalse(kt.compare_reports(old, new)['measured_gate_passed'])

    def test_failed_prediction_never_passes(self):
        self.assertFalse(kt.compare_reports(report(failed=True), report(failed=True))['measured_gate_passed'])

    def test_incomparable_runs_rejected(self):
        for key in ('dataset_sha256', 'split', 'profile', 'protocol'):
            after = report(); after[key] = 'different'
            with self.assertRaises(ValueError): kt.compare_reports(report(), after)
        after = report(); after['checks'].append(copy.deepcopy(after['checks'][0]))
        with self.assertRaises(ValueError): kt.compare_reports(report(), after)

    def make_dataset(self, root):
        data = root / 'data'; data.mkdir()
        for i, split in enumerate(kt.SPLITS):
            image = data / f'{i}.png'; image.write_bytes(f'image-{i}'.encode())
            row = {'sample_id': str(i), 'group': str(i), 'image': image.name,
                   'image_origin': 'real_document',
                   'image_sha256': kt.sha256(image), 'netlist_equivalence_verified': True,
                   'image_source_review': 'verified',
                   'circuit': {'components': [{'ref': 'R1', 'value': '1k'}],
                               'nets': [{'name': 'GND', 'nodes': [{'ref': 'R1', 'pin': '1'}]}]}}
            (data / f'{split}.jsonl').write_text(json.dumps(row) + '\n')
        return data

    def test_audit_flags_absent_ic_coverage_and_rejects_leakage(self):
        with tempfile.TemporaryDirectory() as temp:
            data = self.make_dataset(Path(temp))
            result = kt.dataset_audit(data)
            self.assertEqual(result['component_reference_prefixes'], {'R': 3})
            self.assertEqual(result['splits']['train']['records_with_U_or_IC_references'], 0)
            path = data / 'test.jsonl'; row = json.loads(path.read_text()); row['group'] = '0'
            path.write_text(json.dumps(row))
            with self.assertRaises(ValueError): kt.dataset_audit(data)

    def test_rejected_source_review_blocks_training_data(self):
        with tempfile.TemporaryDirectory() as temp:
            data = self.make_dataset(Path(temp))
            path = data / 'train.jsonl'
            row = json.loads(path.read_text()); row['image_source_review'] = 'required'
            path.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, 'annotation review'):
                kt.dataset_audit(data)

    def test_bundle_is_allowlisted_and_integrity_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); data = self.make_dataset(root)
            training = root / 'training'; training.mkdir()
            names = ('finetune.py', 'serve.py', 'prompts.py', 'profiles.json', 'evaluate.py',
                     'kaggle_tools.py', 'dataset_tools.py', 'requirements-kaggle.txt',
                     'Train_Schematic2SDN_Kaggle.ipynb', 'KAGGLE.md')
            for name in names: (training / name).write_text('test source')
            app = root / 'backend/app'; app.mkdir(parents=True)
            (app / '__init__.py').write_text('')
            (root / 'backend/.env').write_text('private credential must not be bundled')
            adapter = root / 'checkpoints/circuit-lora/adapter'; adapter.mkdir(parents=True)
            (adapter / 'adapter_model.safetensors').write_bytes(b'example adapter')
            (adapter / 'adapter_config.json').write_text('{}')
            (adapter / 'unexpected-secret.txt').write_text('do not include')
            output = root / 'bundle.zip'
            with patch.object(kt, 'ROOT', root): kt.build_bundle(data, output)
            with zipfile.ZipFile(output) as archive:
                self.assertFalse(any('.env' in name or 'secret' in name for name in archive.namelist()))
                self.assertFalse(any(name.endswith('.onnx') for name in archive.namelist()))
                manifest = json.loads(archive.read('Schematic2SDN/bundle-manifest.json'))
                for name, digest in manifest.items():
                    self.assertEqual(hashlib.sha256(archive.read('Schematic2SDN/' + name)).hexdigest(), digest)

    def test_notebook_code_cells_compile(self):
        notebook = json.loads((kt.ROOT / 'training/Train_Schematic2SDN_Kaggle.ipynb').read_text())
        for i, cell in enumerate(notebook['cells']):
            if cell['cell_type'] == 'code': ast.parse(cell['source'], filename=f'cell-{i}')


class GraphChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(kt.ROOT / 'backend'))
        from app.ingestion import Circuit
        cls.Circuit = Circuit

    def circuit(self, joined=True, ground='GND'):
        components = [{'ref': f'R{i}', 'value': '1k'} for i in (1, 2)]
        pins = [{'ref': f'R{i}', 'pin': '1'} for i in (1, 2)]
        nets = [{'name': ground, 'nodes': pins}] if joined else [
            {'name': ground, 'nodes': pins[:1]}, {'name': 'N1', 'nodes': pins[1:]}]
        return self.Circuit.model_validate({'components': components, 'nets': nets})

    def test_missing_wire_reduces_pair_recall_and_exact_match(self):
        result = kt.graph_scores(self.circuit(), self.circuit(False))
        self.assertEqual(result['physical_pin_presence']['f1'], 1)
        self.assertEqual(result['connected_pin_pairs']['recall'], 0)
        self.assertFalse(result['exact_graph_match'])

    def test_false_short_reduces_pair_precision(self):
        result = kt.graph_scores(self.circuit(False), self.circuit())
        self.assertEqual(result['connected_pin_pairs']['precision'], 0)

    def test_ground_is_required_and_renamed_nonground_nets_are_equivalent(self):
        a = self.circuit(ground='signal'); b = self.circuit(ground='other')
        self.assertTrue(kt.graph_scores(a, b)['exact_graph_match'])
        self.assertFalse(kt.graph_scores(self.circuit(), a)['exact_graph_match'])

    def test_invalid_duplicate_pins_do_not_disappear_in_sets(self):
        circuit = self.circuit().model_dump()
        circuit['nets'][0]['nodes'].append({'ref': 'R1', 'pin': '1'})
        with self.assertRaises(ValueError): self.Circuit.model_validate(circuit)


if __name__ == '__main__': unittest.main()
