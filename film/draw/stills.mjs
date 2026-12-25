// Draws single pictures of the film: node stills.mjs OUT SECOND...
// FILM names the composition, and BROWSER names a headless Chromium that is there already.
import {bundle} from "@remotion/bundler";
import {openBrowser, renderStill, selectComposition} from "@remotion/renderer";

const [out, ...seconds] = process.argv.slice(2);
const serveUrl = await bundle({entryPoint: new URL("src/index.ts", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1"), enableCaching: false});
console.log("bundled");
const puppeteerInstance = await openBrowser("chrome", {browserExecutable: process.env.BROWSER ?? null, chromiumOptions: {gl: process.env.GL ?? null}});
const composition = await selectComposition({serveUrl, id: process.env.FILM ?? "Film", puppeteerInstance});
for (const one of seconds) {
  await renderStill({serveUrl, composition, puppeteerInstance, frame: Math.round(one * composition.fps), output: `${out}/f-${String(one).padStart(5, "0")}.png`, scale: 0.5, chromiumOptions: {gl: process.env.GL ?? null}});
  console.log(one);
}
await puppeteerInstance.close({silent: true});
