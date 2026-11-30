export async function readSavedRecognition(file) {
 if(file.size>25*1024*1024)throw Error('Choose a recognition JSON file smaller than 25 MB.');
 let circuit;
 try{circuit=JSON.parse((await file.text()).replace(/^\uFEFF/,''));}
 catch{throw Error('Choose a valid recognition JSON file.');}
 if(!Array.isArray(circuit?.components)||!circuit.components.length||!Array.isArray(circuit.nets)){
  throw Error('Choose a recognition JSON with components and nets, such as recognized.json.');
 }
 return circuit;
}

export function recognitionSourceName(name) {
 const extension=name.match(/\.(png|jpe?g|webp|bmp|tiff?|pdf)$/i)?.[0];
 if(!extension)throw Error('Choose the matching source as an image or PDF.');
 const stem=name.slice(0,-extension.length).replace(/[^\w -]/g,'_').slice(0,100);
 return `review-${globalThis.crypto.randomUUID()}-${stem}${extension.toLowerCase()}`;
}
