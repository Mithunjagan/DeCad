"""Make judge-input copies under evidence/. The source samples are read-only."""
import hashlib
import json
from pathlib import Path

import cv2
import fitz
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).with_name('variants')


def phone(image,target):
    aspect=image.height/image.width
    width=1800;height=round(width*aspect)
    page=np.asarray(image.resize((width,height)))
    source=np.float32([(0,0),(width-1,0),(width-1,height-1),(0,height-1)])
    corners=np.float32([(189,90),(2050,184),(1970,1430),(90,1328)])
    canvas=cv2.warpPerspective(page,cv2.getPerspectiveTransform(source,corners),(2160,1540),borderValue=(99,94,90))
    lighting=np.linspace(0.68,1.02,canvas.shape[1],dtype=np.float32)
    canvas=np.clip(canvas*lighting[None,:,None],0,255).astype(np.uint8)
    exif=Image.Exif();exif[271]='Rehearsal';exif[272]='Synthetic phone-style copy'
    Image.fromarray(canvas).save(target,quality=78,exif=exif)


def main():
    rows=[]
    for sample in (1,4):
        source=ROOT/'samples/orcad'/f'Sample {sample}.jpg.jpeg'
        folder=OUT/f'S{sample}';folder.mkdir(parents=True,exist_ok=True)
        with Image.open(source) as image:
            width,height=image.size
            image.transpose(Image.Transpose.ROTATE_90).save(folder/'rotate-90.jpg',quality=95)
            image.rotate(2,Image.Resampling.BICUBIC,expand=True,fillcolor='white').save(folder/'skew-2.jpg',quality=95)
            image.crop((0,0,width//2,height)).save(folder/'half-left.jpg',quality=95)
            image.save(folder/'jpeg-q40.jpg',quality=40)
            phone(image,folder/'phone-style.jpg')
        with fitz.open() as doc:
            page=doc.new_page(width=width*72/300,height=height*72/300)
            page.insert_image(page.rect,filename=source)
            doc.save(folder/'image-300dpi.pdf')
        for path in sorted(folder.iterdir()):
            rows.append({'sample':f'S{sample}','file':path.relative_to(OUT.parent).as_posix(),
                         'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    OUT.with_name('variants.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
