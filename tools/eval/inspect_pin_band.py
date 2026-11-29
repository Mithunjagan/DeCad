"""Inspect original pixels under slightly wider pin text bands; no graph changes."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'backend'))
from app import digital_vision as d

page = d.prepare(ROOT/'samples/orcad/Sample 4.jpg.jpeg')
results = []
for x, y, uy, side in [(2763,1525,1,-1),(2977,2013,-1,-1),(3024,2013,-1,1)]:
    for factor in (1.,1.08,1.15):
        ch = 31*factor
        near, far = (-1.35*ch,-.08*ch) if side<0 else (.08*ch,1.35*ch)
        x0,x1=int(x+near),int(x+far)
        out=-1 if uy>0 else 1
        y0,y1=(int(y-10*ch),y) if out<0 else (y,int(y+10*ch))
        words=d._strip_words(page.text[y0:y1,x0:x1],1,ch,reverse=out<0)
        row={'position':[x,y],'side':side,'factor':factor,'words':[[int(v) for v in word] for word in words]}
        if words:
            a,b=words[0]
            box=(x0,int(y0+a),x1,int(y0+b))
            t=d._ocr_box(page,*box,True)
            row.update(primary=[t.text,float(t.conf)] if t else None,
                       secondary=d.read_text_model(page,*box,True),
                       strip=d._read_strip(page,x,y,0,uy,ch,side))
        results.append(row)
        print(json.dumps(row),flush=True)
(ROOT/'evidence/kaggle-20261022/pin-band-retry-diagnostics.json').write_text(json.dumps(results,indent=2))
