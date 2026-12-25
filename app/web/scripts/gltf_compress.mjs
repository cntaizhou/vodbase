import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { dedup, weld, quantize } from "@gltf-transform/functions";
import { readFile, writeFile } from "node:fs/promises";

const [, , input, output] = process.argv;
if (!input || !output) {
  console.error("用法：node scripts/gltf_compress.mjs <input.glb> <output.glb>");
  process.exit(2);
}
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const document = await io.read(input);
await document.transform(dedup(), weld(), quantize());
await io.write(output, document);
const before = (await readFile(input)).length;
const after = (await readFile(output)).length;
console.log(JSON.stringify({ ok: true, before, after, saved: before - after }));
