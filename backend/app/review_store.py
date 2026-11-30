"""Atomic canonical review drafts, independent of lossy symbol substitution.

All review exports use this same Circuit. Native workspace edits are separate;
drafts are explicitly reopened and never silently substituted for native edits.
"""
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import quote

from PIL import Image
from pydantic import ValidationError

from .engine import OperationError,atomic_text,project_lock
from .ingestion import Circuit


def load(project):
    path=Path(project)/'.review/circuit.json'
    if not path.exists():raise OperationError('No saved review draft. Analyze a source and save its review first.')
    data=path.read_bytes()
    return {'circuit':Circuit.model_validate_json(data).model_dump(),
            'revision':hashlib.sha256(data).hexdigest()}


def save(project,circuit,expected=None):
    project=Path(project);path=project/'.review/circuit.json'
    graph=circuit.model_dump()
    with project_lock(project):
        previous=path.read_bytes() if path.exists() else None
        if expected is not None and (previous is None or hashlib.sha256(previous).hexdigest()!=expected):
            raise OperationError('Review draft changed. Reopen the saved review before overwriting it.')
        path.parent.mkdir(exist_ok=True)
        if previous is not None:
            history=path.parent/'history';history.mkdir(exist_ok=True)
            atomic_text(history/f'{time.time_ns()}.json',previous.decode('utf-8'))
            for old in sorted(history.glob('*.json'))[:-50]:old.unlink()
        atomic_text(path,json.dumps(graph,ensure_ascii=False,indent=2))
        return {'circuit':graph,'revision':hashlib.sha256(path.read_bytes()).hexdigest()}


def import_recognition(project,project_id,data):
    try:
        circuit=Circuit.model_validate_json(data)
    except ValidationError as exc:
        problem=exc.errors(include_input=False,include_context=False,include_url=False)[0]
        field=' → '.join(map(str,problem['loc']))
        detail=f"{field}: {problem['msg']}" if field else problem['msg']
        raise OperationError('Invalid recognition JSON. '+detail) from exc

    supplied=circuit.image_metadata.get('review_source')
    name=supplied.get('name') if isinstance(supplied,dict) else None
    if not isinstance(name,str) or Path(name).name!=name or not name.startswith('review-'):
        raise OperationError('Choose the matching source sheet again.')
    folder=(Path(project)/'references').resolve()
    source=(folder/name).resolve()
    if source.parent!=folder or not source.is_file():
        raise OperationError('The matching source sheet could not be read. Choose it again.')

    if source.suffix.lower()=='.pdf':
        with source.open('rb') as stream:
            if b'%PDF-' not in stream.read(1024):
                raise OperationError('Choose a readable PDF source sheet.')
    else:
        try:
            with Image.open(source) as image:
                size=image.size
        except (OSError,Image.DecompressionBombError) as exc:
            raise OperationError('Choose a readable image for the source sheet.') from exc
        frames=circuit.image_metadata.get('source_frames')
        if isinstance(frames,list) and frames and isinstance(frames[0],dict):
            expected=frames[0].get('width'),frames[0].get('height')
            if all(isinstance(value,(int,float)) and value>0 for value in expected) and size!=expected:
                raise OperationError(f'The recognition was saved for a {expected[0]:g} × {expected[1]:g} sheet. Choose the matching source used for recognition.')

    circuit.image_metadata['review_source']={'name':name,'path':f'/projects/{project_id}/file?name='+quote('references/'+name,safe='')}
    return save(project,circuit)


def undo(project,expected):
    project=Path(project)
    with project_lock(project):
        current=load(project)
        if current['revision']!=expected:raise OperationError('Review draft changed. Reopen it before undo.')
        history=project/'.review/history';files=sorted(history.glob('*.json'))
        if not files:raise OperationError('No earlier saved review.')
        restored=Circuit.model_validate_json(files[-1].read_bytes())
        atomic_text(project/'.review/circuit.json',restored.model_dump_json(indent=2));files[-1].unlink()
        return load(project)
