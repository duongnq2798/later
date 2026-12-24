// Draws single pictures of the film: node stills.mjs OUT SECOND...
// BROWSER names a headless Chromium that is there already.
import {bundle} from "@remotion/bundler";
import {openBrowser, renderStill, selectComposition} from "@remotion/renderer";

const [out, ...seconds] = process.argv.slice(2);
const serveUrl = await bundle({entryPoint: new URL("src/index.ts", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1")});
console.log("bundled");
const puppeteerInstance = await openBrowser("chrome", {browserExecutable: process.env.BROWSER ?? null});
const composition = await selectComposition({serveUrl, id: "Film", puppeteerInstance});
for (const one of seconds) {
  await renderStill({serveUrl, composition, puppeteerInstance, frame: Math.round(one * composition.fps), output: `${out}/f-${String(one).padStart(5, "0")}.png`, scale: 0.5});
  console.log(one);
}
await puppeteerInstance.close({silent: true});
