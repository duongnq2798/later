import {loadFont} from "@remotion/fonts";
import type {CSSProperties, ReactNode} from "react";
import {Easing, interpolate, staticFile, useCurrentFrame, useVideoConfig} from "remotion";

export const FACE = "Funnel Display";
export const MONO = "Plex Mono";
for (const [family, file, weight] of [
  [FACE, "funnel-display-latin-wght-normal", "300 800"],
  [MONO, "ibm-plex-mono-latin-400-normal", "400"], [MONO, "ibm-plex-mono-latin-600-normal", "600"],
]) loadFont({family, url: staticFile(`fonts/${file}.woff2`), weight});

export const INK = "#17150f";
export const PAPER = "#f6f1e7";
export const AMBER = "#ffb52e";
export const RED = "#ff4b38";
export const GREEN = "#8fe388";

/** Seconds since the film began. */
export const useNow = () => {
  const frame = useCurrentFrame();
  return frame / useVideoConfig().fps;
};

export const OUT = Easing.bezier(0.16, 1, 0.3, 1);
export const BOTH = Easing.bezier(0.72, 0, 0.18, 1);
export const IN = Easing.bezier(0.6, 0, 0.9, 0.3);

/** From a to b between two seconds. */
export const go = (now: number, from: number, to: number, a = 0, b = 1, easing: (x: number) => number = OUT) =>
  interpolate(now, [from, to], [a, b], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing});

/** Words that come into focus one after the other, and go as one. */
export const Words = ({text, at, until, size, colour = PAPER, step = 0.07, weight = 500, style, mark = AMBER}: {
  text: string; at: number; until: number; size: number; colour?: string; step?: number; weight?: number; style?: CSSProperties; mark?: string;
}) => {
  const now = useNow();
  if (now < at - 0.02 || now > until + 0.02) return null;
  const gone = go(now, until - 0.28, until, 0, 1, IN);
  let n = 0;
  return (
    <div style={{fontFamily: FACE, fontSize: size, fontWeight: weight, letterSpacing: "-0.035em", lineHeight: 1.04, color: colour,
      opacity: 1 - gone, filter: gone ? `blur(${gone * 18}px)` : undefined, translate: `0 ${-gone * 26}px`, scale: String(1 + (now - at) * 0.008), transformOrigin: style?.transformOrigin ?? "0 50%", ...style}}>
      {text.split("\n").map((line, l) => (
        <div key={l} style={{whiteSpace: "nowrap"}}>
          {line.split(" ").map((word, w) => {
            const from = at + n++ * step;
            const x = go(now, from, from + 0.62);
            const marked = word.startsWith("*");
            return (
              <span key={w} style={{display: "inline-block", marginRight: "0.24em", opacity: go(now, from, from + 0.3, 0, 1, Easing.linear),
                filter: x < 1 ? `blur(${(1 - x) * size * 0.16}px)` : undefined, translate: `0 ${(1 - x) * 0.42}em`, color: marked ? mark : undefined}}>
                {word.replace(/^\*/, "").replaceAll("_", "\u00a0")}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
};

/** Something that comes and goes with the same movement as the words. */
export const Piece = ({at, until, children, style, up = 30, blur = 14}: {at: number; until: number; children: ReactNode; style?: CSSProperties; up?: number; blur?: number}) => {
  const now = useNow();
  if (now < at - 0.02 || now > until + 0.02) return null;
  const x = go(now, at, at + 0.6);
  const gone = go(now, until - 0.28, until, 0, 1, IN);
  const soft = (1 - x) * blur + gone * blur;
  return <div style={{opacity: go(now, at, at + 0.3, 0, 1, Easing.linear) * (1 - gone), filter: soft > 0.05 ? `blur(${soft}px)` : undefined, translate: `0 ${(1 - x) * up - gone * up * 0.7}px`, ...style}}>{children}</div>;
};
