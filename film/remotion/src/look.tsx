import {loadFont} from "@remotion/fonts";
import type {CSSProperties, ReactNode} from "react";
import {interpolate, staticFile, useCurrentFrame} from "remotion";
import {FPS} from "./data";

export const C = {
  back: "#101216", bar: "#1b1f27", edge: "#343b49", text: "#e6e6e6", dim: "#98a0ad", good: "#7fd18b", bad: "#ff8a80", time: "#ffd479",
  goodBox: "#17261b", badBox: "#2d1a1b", timeBox: "#2c2517",
};
export const MONO = "Plex Mono";
export const SANS = "Plex Sans";
for (const [family, file, weight] of [
  [MONO, "ibm-plex-mono-latin-400-normal", "400"], [MONO, "ibm-plex-mono-latin-600-normal", "600"], [MONO, "ibm-plex-mono-latin-700-normal", "700"],
  [SANS, "ibm-plex-sans-latin-400-normal", "400"], [SANS, "ibm-plex-sans-latin-600-normal", "600"],
]) {
  loadFont({family, url: staticFile(`fonts/${file}.woff2`), weight});
}

/** Seconds since the scene began. */
export const useSeconds = () => useCurrentFrame() / FPS;

/** From 0 to 1, from a second on, softly. */
export const rise = (now: number, from: number, long = 0.5) => {
  const x = interpolate(now, [from, from + long], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return 1 - (1 - x) ** 3;
};

/** In a line of points, what stands at a second. */
export const along = (now: number, points: [number, number][]) =>
  interpolate(now, points.map(([at]) => at), points.map(([, value]) => value), {extrapolateLeft: "clamp", extrapolateRight: "clamp"});

export const Come = ({at, children, style, up = 18}: {at: number; children: ReactNode; style?: CSSProperties; up?: number}) => {
  const in_ = rise(useSeconds(), at);
  return <div style={{opacity: in_, translate: `0 ${(1 - in_) * up}px`, ...style}}>{children}</div>;
};

export const Mono = ({children, style}: {children: ReactNode; style?: CSSProperties}) => (
  <span style={{fontFamily: MONO, ...style}}>{children}</span>
);
