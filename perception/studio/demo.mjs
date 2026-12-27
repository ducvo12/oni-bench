// Test scene only. No game data. Reuse the pilot swatches and exercise the live grid size.
import {writeFileSync} from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {encode, readImage, syntheticPair} from "../images.mjs";

const width=47, height=25, pitch=16, {snapshot,native,simplified}=syntheticPair();
const cells=[], rows=[], table=[], legend={A:"Water",B:"DirtyWater",C:"Magma",D:"Sandstone"};
for (let y=0;y<height;y++) {
  let row="";
  for (let x=0;x<width;x++) {
    const k = x+y<4 ? -1 : y>19+Math.floor(x/12) || (x>33 && y>13) ? 2 :
      (x>6 && x<17 && y>4 && y<14) || (x>24 && x<37 && y>8 && y<17) ? 1 : 0;
    if (x===23 && y===12) {
      row+="D";
      cells.push({x,y,visible:true,element:"Sandstone",phase:"solid",temperatureC:22,massKg:500});
      table.push({element:"Sandstone",phase:"solid",reading:"Sample",lux:null});
      continue;
    }
    row+=k<0?"?":"ABC"[k];
    cells.push(k<0?{x,y,visible:false}:{...snapshot.cells[k],x,y});
    table.push(k<0?null:{element:snapshot.cells[k].element,phase:"liquid",reading:"Sample",lux:null});
  }
  rows.push(row);
}
const inspection={cells:table,entities:[]};
const files={}, dir=process.argv[2];
function save(name, data) {
  const b=Buffer.isBuffer(data)?data:Buffer.from(JSON.stringify(data));
  writeFileSync(join(dir,name),b,{flag:"wx",mode:0o600});
  files[name]=createHash("sha256").update(b).digest("hex");
}
for(const [img,name,ref] of [[native,"A_Native.png","D_StructuredNative.json"],
                              [simplified,"B_Filtered.png","E_StructuredFiltered.json"]]) {
  const swatches=readImage(img), out=Buffer.alloc(width*height*pitch*pitch*3);
  const palette=Object.fromEntries(["A","B","C"].map((t,i)=>{
    const offset=(swatches.width*32+64*i+32)*3;
    return [t,swatches.rgb.subarray(offset,offset+3)];
  }));
  palette.D=[237,207,140];
  for(let y=0;y<height*pitch;y++) for(let x=0;x<width*pitch;x++){
    const token=rows[Math.floor(y/pitch)][Math.floor(x/pitch)];
    const color= token==="?"?[9,11,19]:palette[token];
    out.set(color,3*(y*width*pitch+x));
  }
  save(name,encode(out,width*pitch,height*pitch));
  save(ref,{text:"C_Structured.json",image:name});
}
save("C_Structured.json",{legend,rows,objects:[]});
save("Inspection.json",inspection);
save("GroundTruth.json",{snapshot:{...snapshot,width,height,cells},observations:inspection,private:"PRIVATE_DEMO"});
save("Performance.json",{});
save("Manifest.json",{schema:1,synthetic:true,width,height,pitch,sceneId:"0".repeat(32),sha256:{...files}});
