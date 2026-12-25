import {loadFont} from "@remotion/fonts";
import {Easing, interpolate, staticFile} from "remotion";

export const FPS = 30;
export const C = {
  back: "#0d0f13", pane: "#15181f", bar: "#1d212a", edge: "#343b49", text: "#e6e6e6", dim: "#98a0ad", good: "#7fd18b", bad: "#ff8a80", mark: "#ffd479",
};
export const MONO = "Plex Mono";
export const SANS = "Plex Sans";
for (const [family, file, weight] of [
  [MONO, "ibm-plex-mono-latin-400-normal", "400"], [MONO, "ibm-plex-mono-latin-600-normal", "600"],
  [SANS, "ibm-plex-sans-latin-400-normal", "400"], [SANS, "ibm-plex-sans-latin-600-normal", "600"],
]) {
  loadFont({family, url: staticFile(`fonts/${file}.woff2`), weight});
}

/** From 0 to 1, from a second on, softly. */
export const rise = (now: number, from: number, long = 0.4) => {
  const x = interpolate(now, [from, from + long], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return x * x * (3 - 2 * x);
};

/** In a line of points, what stands at a second. */
export const along = (now: number, points: [number, number][]) =>
  interpolate(now, points.map(([at]) => at), points.map(([, value]) => value), {extrapolateLeft: "clamp", extrapolateRight: "clamp"});

/** The same, but softly from each point to the next. */
export const softly = (now: number, points: [number, number][]) =>
  interpolate(now, points.map(([at]) => at), points.map(([, value]) => value), {easing: Easing.inOut(Easing.cubic), extrapolateLeft: "clamp", extrapolateRight: "clamp"});
