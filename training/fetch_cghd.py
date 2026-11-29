"""Download a versioned public handwritten-circuit archive and verify its checksum.

Downloaded code is never executed. The archive is not a ready OCR transcription
or physical-pin netlist training set; inspect each annotation task separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import requests

RECORD = 'https://zenodo.org/api/records/10369173'


def fetch(output):
    output.mkdir(parents=True, exist_ok=True)
    response = requests.get(RECORD, timeout=30)
    response.raise_for_status()
    metadata = response.json()
    item, = metadata['files']
    filename = item['key']
    if Path(filename).name != filename or item['size'] > 5 * 1024**3:
        raise ValueError('Unexpected archive filename or size.')
    (output / 'zenodo-record.json').write_text(json.dumps(metadata, indent=2))
    target = output / filename
    temporary = output / (filename + '.part')
    algorithm, expected = item['checksum'].split(':', 1)
    if algorithm != 'md5': raise ValueError('Unexpected upstream checksum algorithm.')
    if not target.exists():
        offset = temporary.stat().st_size if temporary.exists() else 0
        if offset > item['size']: raise ValueError('Partial archive exceeds declared source size.')
        headers = {'Range':f'bytes={offset}-'} if offset else {}
        with requests.get(item['links']['self'], headers=headers, stream=True, timeout=(30, 60)) as download:
            download.raise_for_status()
            if offset and (download.status_code != 206 or
                           not download.headers.get('Content-Range','').startswith(f'bytes {offset}-')):
                raise ValueError('Source did not confirm exact byte-range resume; partial file preserved.')
            count, reported = offset, offset
            with temporary.open('ab' if offset else 'wb') as stream:
                for block in download.iter_content(2**20):
                    stream.write(block); count += len(block)
                    if count > item['size']: raise ValueError('Archive exceeds its declared size.')
                    if count - reported >= 256 * 2**20:
                        print(json.dumps({'downloaded_bytes': count, 'expected_bytes': item['size']}), flush=True)
                        reported = count
        if temporary.stat().st_size != item['size']: raise ValueError('Incomplete archive download.')
        temporary.rename(target)
    checksum, sha = hashlib.md5(), hashlib.sha256()
    with target.open('rb') as stream:
        while block := stream.read(2**20):
            checksum.update(block); sha.update(block)
    if checksum.hexdigest() != expected: raise ValueError('Archive checksum mismatch; do not use it.')
    report = {'source': RECORD, 'record_id': metadata['id'], 'license': metadata['metadata'].get('license'),
              'archive': filename, 'bytes': target.stat().st_size,
              'upstream_checksum_verified': True, 'sha256': sha.hexdigest(),
              'training_ready': False, 'code_executed': False,
              'note': 'Preserve attribution. Inspect symbol boxes, text annotations and available nets before conversion.'}
    (output / 'download-audit.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    fetch(parser.parse_args().output)
