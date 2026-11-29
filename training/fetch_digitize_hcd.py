"""Fetch the authors' real handwritten-circuit data and verify its published SHA256."""
import argparse
import hashlib
import json
from pathlib import Path
import requests

SOURCE = 'https://data.mendeley.com/datasets/rngcz5wtv8/1'
FILES = 'https://data.mendeley.com/public-api/datasets/rngcz5wtv8/files'


def fetch(output):
    output.mkdir(parents=True, exist_ok=True)
    response = requests.get(FILES, params={'folder_id':'root', 'version':1, '$start':0, '$limit':1000},
                            headers={'Accept':'application/vnd.mendeley-public-dataset.1+json'}, timeout=30)
    response.raise_for_status()
    files = response.json()
    (output / 'source-files.json').write_text(json.dumps(files, indent=2))
    item, = files
    details = item['content_details']
    if details['size'] > 3 * 1024**3: raise ValueError('Unexpected archive size.')
    target = output / 'Digitize-HCD-Dataset.zip'
    if not target.exists():
        temporary = target.with_suffix('.zip.part')
        with requests.get(details['download_url'], stream=True, timeout=(30, 60)) as download:
            download.raise_for_status()
            count, reported = 0, 0
            with temporary.open('wb') as stream:
                for block in download.iter_content(2**20):
                    count += len(block)
                    if count > details['size']: raise ValueError('Download exceeds source size.')
                    stream.write(block)
                    if count-reported >= 128*2**20:
                        print(json.dumps({'downloaded_bytes':count,'expected_bytes':details['size']}),flush=True)
                        reported = count
        if temporary.stat().st_size != details['size']: raise ValueError('Incomplete source download.')
        temporary.rename(target)
    checksum = hashlib.sha256()
    with target.open('rb') as stream:
        while block := stream.read(2**20): checksum.update(block)
    if checksum.hexdigest() != details['sha256_hash']:
        raise ValueError('Source checksum mismatch; do not use this archive.')
    report = {'source':SOURCE,'doi':'10.17632/rngcz5wtv8.1','license':'CC BY 4.0',
              'attribution':'Ahmed et al., Digitize-HCD: A Dataset for Digitization of Handwritten Circuit Diagrams, 2024.',
              'archive':target.name,'bytes':target.stat().st_size,'sha256':checksum.hexdigest(),
              'upstream_checksum_verified':True,'real_scanned_handwritten_images':True,
              'ai_generated_images':False,'training_ready':False,
              'note':'Inspect annotations and prepare disjoint source-image groups before OCR training.'}
    (output / 'download-audit.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    fetch(parser.parse_args().output)
