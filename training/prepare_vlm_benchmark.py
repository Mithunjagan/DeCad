"""Prepare an evaluation-only pilot from original scans and licensed native designs.

Model inputs contain target references and requested physical pins, but no answers.
This measures targeted reading, not blind detection or full-netlist accuracy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(output):
    output.mkdir(parents=True, exist_ok=False)
    images = output/'images'
    images.mkdir()
    cases, targets = [], []
    selections = [('S1','U43'),('S1','U11'),('S2','U74'),('S3','U36'),
                  ('S4','U31'),('S4','U33'),('S5','U36')]
    for sample, ref in selections:
        source = ROOT/'samples/orcad'/f'Sample {sample[1:]}.jpg.jpeg'
        accepted = json.loads((ROOT/f'evidence/kaggle-20261021/row-after-confirmed/{sample}/recognized.json').read_text())
        part = next(row for row in accepted['components'] if row['ref']==ref)
        truth = json.loads((ROOT/f'tools/eval/ground_truth/{sample}.json').read_text())
        # Legacy U31 truth denotes an interpreted device. This pilot scores the
        # actual printed marking, which visibly ends in C, without changing that GT.
        marking = 'AM291C' if (sample,ref)==('S4','U31') else truth['components'].get(ref)
        if sample=='S2': marking='TC514100'
        pins = {key.split('.',1)[1]:value for key,value in truth['pins'].items()
                if key.startswith(ref+'.')}
        pins = dict(list(pins.items())[:8])
        identity = sample+'-'+ref
        with Image.open(source) as original:
            x,y = part['x']*original.width,part['y']*original.width
            dx,dy = min(750,original.width*.10),min(950,original.width*.12)
            bounds = (max(0,int(x-dx)),max(0,int(y-dy)),
                      min(original.width,int(x+dx)),min(original.height,int(y+dy)))
            original.crop(bounds).save(images/(identity+'.png'))
        case = {'id':identity,'image':'images/'+identity+'.png','target_ref':ref,
                'requested_pins':list(pins),'source_group':sample,
                'source_sha256':digest(source),'source_crop':bounds,'image_origin':'real_scan'}
        case['image_sha256']=digest(output/case['image'])
        cases.append(case)
        targets.append({'id':identity,'part_text':marking,'pin_nets':pins,
                        'annotation_source':'existing_partial_ground_truth_with_source_visual_review',
                        'review':'pending','training_allowed':False})
    native = ROOT/'training/native_candidates_20261021/fedf29b44113e135f31f'
    source = native/'image.png'
    candidate = json.loads((native/'candidate.json').read_text())
    assert digest(source)==candidate['image_sha256']
    assert digest(native/'source.kicad_sch')==candidate['source_sha256']
    assert digest(native/'netlist.xml')==candidate['native_netlist_sha256']
    for ref,bounds,marking,pins in [
        ('U1',(650,600,2050,1350),'Wio-SX1262',
         {'1':'LORA_RF_SW1','5':'LORA_RST','7':'GND','8':'+3V3','10':'GND','11':'LORA_BUSY','12':'LORA_DIO1'}),
        ('J1',(650,1500,1550,2100),'Header 1x7 2.54mm',
         {'1':'D0','2':'LORA_DIO1','3':'LORA_RST','4':'LORA_BUSY','5':'LORA_SPI_NSS','6':'LORA_RF_SW1'})]:
        identity='Seeed-Wio-'+ref
        with Image.open(source) as original:original.crop(bounds).save(images/(identity+'.png'))
        case={'id':identity,'image':'images/'+identity+'.png','target_ref':ref,
              'requested_pins':list(pins),'source_group':candidate['group'],
              'source_sha256':digest(source),'source_crop':bounds,
              'image_origin':'native_export_of_real_design','source':candidate['source'],
              'image_sha256':digest(images/(identity+'.png'))}
        # Only visibly named nets are evaluated; automatic names of resistor
        # intermediate nets and unconnected pins are not guessed from the image.
        native_pins={str(node['pin']):net['name'] for net in candidate['circuit']['nets']
                     for node in net['nodes'] if node['ref']==ref}
        # KiCad's top-level local-net path adds '/', absent from printed labels.
        assert all(native_pins[pin].removeprefix('/')==value for pin,value in pins.items())
        cases.append(case)
        targets.append({'id':identity,'part_text':marking,'pin_nets':pins,
                        'annotation_source':'native_source_netlist_and_visible_marking',
                        'review':'pending','training_allowed':False})
    shutil.copyfile(native.parent/'SOURCE-LICENSE.txt',output/'SOURCE-LICENSE.txt')
    (output/'cases.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in cases))
    # Keep answers outside the upload archive. They never enter model prompts.
    target_path=output.parent/(output.name+'-targets.json')
    target_path.write_text(json.dumps(targets,indent=2))
    archive=output.parent/(output.name+'.bin')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(output.rglob('*')):
            if path.is_file():bundle.write(path,path.relative_to(output).as_posix())
    report={'cases':len(cases),'source_groups':sorted({row['source_group'] for row in cases}),
            'archive_sha256':digest(archive),'archive_bytes':archive.stat().st_size,
            'targets':str(target_path),'answers_uploaded':False,'training':False,
            'scope':'targeted component marking and requested physical-pin net-label reading; partial ground truth',
            'review_pending':True}
    (output.parent/(output.name+'-audit.json')).write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    prepare(parser.parse_args().output)
