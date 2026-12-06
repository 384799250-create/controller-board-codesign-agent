async function encode(file){if(!file?.size)throw new Error('Empty export');const b64=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(file);});return {name:file.name,size:file.size,b64};}
const gerber=await encode(await eda.pcb_ManufactureData.getGerberFile('draft-geometry'));
let pdf;try{pdf=await encode(await eda.pcb_ManufactureData.getPdfFile('draft-layout'));}catch(e){pdf={error:String(e)}}
return {gerber,pdf};
