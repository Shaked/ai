import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const page = join(here, "index.html");
const WIDTH = 920;
const SCENES = [
  { key: "", name: "layers", caption: 190 },
  { key: "2", name: "layers-changes", caption: 190 }
];
const STEP = 0.55;
const SLOW = 1.8;
const END = 5;

const { chromium } = createRequire(import.meta.url)("playwright");

async function record(scene, scheme) {
  const frames = mkdtempSync(join(tmpdir(), "layers-"));
  const browser = await chromium.launch();
  const tab = await browser.newPage({ viewport: { width: WIDTH + 40, height: 900 }, deviceScaleFactor: 2 });
  await tab.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
  await tab.goto(pathToFileURL(page).href);
  await tab.addStyleTag({ content: `.grid { --head: 56px; } #grid2 { min-height: 422px; } #caption${scene.key} { height: ${scene.caption}px; overflow: hidden; }` });
  const last = Number(await tab.getAttribute("#scrub" + scene.key, "max"));
  const list = [];
  for (let i = 0; i <= last; i++) {
    const slow = await tab.evaluate(([n, key]) => {
      const scrub = document.getElementById("scrub" + key);
      scrub.value = n;
      scrub.dispatchEvent(new Event("input"));
      const cap = document.getElementById("caption" + key);
      return cap.classList.contains("bad") || cap.classList.contains("good");
    }, [i, scene.key]);
    const box = await tab.evaluate(key => {
      const a = document.getElementById("board" + key).getBoundingClientRect();
      const b = document.getElementById("caption" + key).getBoundingClientRect();
      return { x: a.left - 8, y: a.top + scrollY - 8, width: a.width + 16, height: b.bottom - a.top + 16 };
    }, scene.key);
    const name = join(frames, String(i).padStart(3, "0") + ".png");
    await tab.screenshot({ path: name, clip: box, fullPage: true });
    list.push(`file '${name}'\nduration ${i === last ? END : (slow ? SLOW : STEP)}`);
    if (i === last) list.push(`file '${name}'`);
  }
  await browser.close();
  const concat = join(frames, "list.txt");
  writeFileSync(concat, list.join("\n") + "\n");
  const out = join(here, `${scene.name}-${scheme}.gif`);
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat, "-vf",
    "split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
    "-loop", "0", out]);
  rmSync(frames, { recursive: true });
  return out;
}

for (const scene of SCENES) for (const scheme of ["light", "dark"]) console.log(await record(scene, scheme));
const sha = createHash("sha256").update(readFileSync(page)).digest("hex");
writeFileSync(join(here, "animation.json"), JSON.stringify({ page: "index.html", sha256: sha }, null, 2) + "\n");
