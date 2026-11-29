"""Read both strip sides and both OCR engines for one real component; diagnosis only."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from app import digital_vision as dv


def main(args):
    associations=json.loads((args.baseline/args.sample/'associations.json').read_text())
    page=dv.prepare(ROOT/'samples/orcad'/f'Sample {args.sample[1:]}.jpg.jpeg')
    original=dv._ocr_box
    results=[]
    for key,wire,x,y,ux,uy,ref in associations['edge_pins']:
        number=associations['strip_reads'][str(key)][0]
        if ref!=args.ref or args.numbers and number not in args.numbers:
            continue
        if args.vertical and abs(uy)<.5:
            continue
        for side in (-1,1):
            readings=[]
            def capture(page,x0,y0,x1,y1,rotate):
                primary=original(page,x0,y0,x1,y1,rotate)
                secondary=dv.read_text_model(page,x0,y0,x1,y1,rotate)
                readings.append({'bbox':[int(v) for v in (x0,y0,x1,y1)],
                                 'primary':{'text':primary.text,'confidence':float(primary.conf)} if primary else None,
                                 'secondary':secondary})
                return primary
            dv._ocr_box=capture
            result=dv._read_strip(page,x,y,ux,uy,associations['ch'],side)
            entry={'ref':ref,'position':[int(x),int(y)],'side':side,'old_number':number,
                   'strip_result':result,'readings':readings}
            results.append(entry)
            print(json.dumps(entry),flush=True)
    dv._ocr_box=original
    args.output.write_text(json.dumps({'diagnostic_only':True,'sample':args.sample,'ref':args.ref,
                                      'protected_model_sha256':hashlib.sha256((ROOT/'checkpoints/schematic-ocr/model.onnx').read_bytes()).hexdigest(),
                                      'strips':results},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--sample',default='S4')
    parser.add_argument('--ref',required=True)
    parser.add_argument('--numbers',nargs='+')
    parser.add_argument('--vertical',action='store_true')
    parser.add_argument('--output',type=Path,required=True)
    main(parser.parse_args())
