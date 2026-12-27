// One local subprocess. It sees a frozen copy of the inputs and never opens scene paths.
import {readFileSync} from "node:fs";
import "../../renderer/snapshot.js";
import {readImage, encode} from "../images.mjs";

function check(ok, why) {
  if (!ok) throw Error(why);
}

try {
  const {snapshot, pitch, images, synthetic} = JSON.parse(readFileSync(0, "utf8"));
  check([4, 5].includes(snapshot.version), "Expected a v4 or v5 snapshot");
  const {width, height} = snapshot;
  const {cells} = globalThis.OniSnapshot.prepare(snapshot);
  const [a,b] = images.map(image => readImage(Buffer.from(image,"base64")));
  check(a.profile.equals(b.profile), "Color metadata differs");
  check(!a.rgb.equals(b.rgb), "Identical images");
  for (const image of [a,b]) {
    check(image.width === width*pitch && image.height === height*pitch, "Wrong image dimensions");
    // The Windows demo paints a black square instead of the live opaque mask.
    for (const cell of cells) {
      if (cell.visible) continue;
      for (let y=cell.y*pitch; y<(cell.y+1)*pitch; y++) {
        let i=(y*image.width+cell.x*pitch)*3;
        for (let x=0;x<pitch;x++,i+=3) {
          const {rgb}=image;
          check((rgb[i]===9 && rgb[i+1]===11 && rgb[i+2]===19) ||
            (synthetic && !(rgb[i] || rgb[i+1] || rgb[i+2])), "Unexpected pixels in fog");
        }
      }
    }
  }
  process.stdout.write(JSON.stringify([a,b].map(img =>
    encode(img.rgb,img.width,img.height).toString("base64"))));
} catch (e) {
  console.error(e.message);
  process.exitCode=1;
}
