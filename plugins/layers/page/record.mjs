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
const CAPTION = 150;
const STEP = 0.55;
const SLOW = 1.8;
const END = 5;

const { chromium } = createRequire(import.meta.url)("playwright");

async function record(scheme) {
  const frames = mkdtempSync(join(tmpdir(), "layers-"));
  const browser = await chromium.launch();
  const tab = await browser.newPage({ viewport: { width: WIDTH + 40, height: 900 }, deviceScaleFactor: 2 });
  await tab.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
  await tab.goto(pathToFileURL(page).href);
  await tab.addStyleTag({ content: `.grid { grid-template-rows: 56px 62px repeat(4, 46px) 50px !important; } #caption { height: ${CAPTION}px; overflow: hidden; }` });
  const last = Number(await tab.getAttribute("#scrub", "max"));
  const list = [];
  for (let i = 0; i <= last; i++) {
    const slow = await tab.evaluate(n => {
      const scrub = document.getElementById("scrub");
      scrub.value = n;
      scrub.dispatchEvent(new Event("input"));
      const cap = document.getElementById("caption");
      return cap.classList.contains("bad") || cap.classList.contains("good");
    }, i);
    const box = await tab.evaluate(() => {
      const a = document.getElementById("board").getBoundingClientRect();
      const b = document.getElementById("caption").getBoundingClientRect();
      return { x: a.left - 8, y: a.top - 8, width: a.width + 16, height: b.bottom - a.top + 16 };
    });
    const name = join(frames, String(i).padStart(3, "0") + ".png");
    await tab.screenshot({ path: name, clip: box });
    list.push(`file '${name}'\nduration ${i === last ? END : (slow ? SLOW : STEP)}`);
    if (i === last) list.push(`file '${name}'`);
  }
  await browser.close();
  const concat = join(frames, "list.txt");
  writeFileSync(concat, list.join("\n") + "\n");
  const out = join(here, `layers-${scheme}.gif`);
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat, "-vf",
    "split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
    "-loop", "0", out]);
  rmSync(frames, { recursive: true });
  return out;
}

for (const scheme of ["light", "dark"]) console.log(await record(scheme));
const sha = createHash("sha256").update(readFileSync(page)).digest("hex");
writeFileSync(join(here, "animation.json"), JSON.stringify({ page: "index.html", sha256: sha }, null, 2) + "\n");
