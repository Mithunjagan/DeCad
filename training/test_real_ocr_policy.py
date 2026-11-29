"""Real-only input restrictions and group leakage checks, without loading model weights."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from train_real_ocr import load_dataset


class RealOCRPolicyChecks(unittest.TestCase):
    def test_original_pdf_text_requires_matching_source_document(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'audit.json').write_text(json.dumps({'source_archive_checksum_verified':True,
                'synthetic_records':0,'manual_spot_review_pending':False}))
            (root/'original.pdf').write_bytes(b'%PDF- changed original source')
            row={'image_origin':'real_document','annotation_source':'source_document_text',
                 'source_document':'original.pdf','source_document_sha256':'wrong',
                 'source_document_git_blob_sha1':'wrong','group':'one','image_sha256':'one'}
            for split in ('train','validation','test'):
                (root/(split+'.jsonl')).write_text(json.dumps(row)+'\n')
            with self.assertRaisesRegex(ValueError,'Original PDF does not match'):
                load_dataset(root)

    def test_author_only_training_rejects_legacy_label_without_author_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'audit.json').write_text(json.dumps({'source_archive_checksum_verified':True,
                'synthetic_records':0,'manual_spot_review_pending':False,
                'training_annotation_policy':'original_author_ground_truth_or_original_document_text'}))
            row={'image_origin':'real_document','annotation_source':'visually_reviewed_existing_annotation',
                 'group':'one','image_sha256':'one'}
            for split in ('train','validation','test'):
                (root/(split+'.jsonl')).write_text(json.dumps(row)+'\n')
            with self.assertRaisesRegex(ValueError,'stricter author-only'):
                load_dataset(root)

    def test_synthetic_flags_unknown_origins_and_case_rewrites_rejected(self):
        for change in ({'synthetic':True},{'ai_generated':True},{'image_origin':'unknown'},
                       {'annotation_source':'pseudo_label'},{'text':'10mA'}):
            with tempfile.TemporaryDirectory() as folder:
                root=Path(folder)
                (root/'audit.json').write_text(json.dumps({'source_archive_checksum_verified':True,
                    'synthetic_records':0,'manual_spot_review_pending':False}))
                image=root/'crop.png'; Image.new('RGB',(64,32),'white').save(image)
                row={'sample_id':'example','group':'source-one','image':'crop.png',
                     'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),'text':'10A',
                     'image_origin':'real_scan','annotation_source':'dataset_author_ground_truth'}
                row.update(change)
                for split in ('train','validation','test'):
                    (root/(split+'.jsonl')).write_text(json.dumps(row)+'\n')
                with self.assertRaises(ValueError): load_dataset(root)

    def test_original_image_group_overlap_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'audit.json').write_text(json.dumps({'source_archive_checksum_verified':True,
                'synthetic_records':0,'manual_spot_review_pending':False}))
            for index,split in enumerate(('train','validation','test')):
                path=root/(split+'.png');Image.new('RGB',(64+index,32),'white').save(path)
                row={'sample_id':split,'group':'same-original-image','image':path.name,
                     'image_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'text':'10A',
                     'image_origin':'real_scan','annotation_source':'dataset_author_ground_truth'}
                (root/(split+'.jsonl')).write_text(json.dumps(row)+'\n')
            with self.assertRaisesRegex(ValueError,'cross dataset splits'): load_dataset(root)


if __name__=='__main__': unittest.main()
