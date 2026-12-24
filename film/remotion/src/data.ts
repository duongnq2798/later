import raw from "./data.json";

export const FPS = 30;

export type Row = {t: number; kind: string; text?: string; say?: string; code?: number};
export type Part = {
  name: string;
  from: number;
  long: number;
  voice: number;
  said: {at: number; to: number; text: string}[];
  cues: Record<string, number>;
};
export const data = raw as unknown as {long: number; parts: Part[]; rows: Row[]; asked: number; every: number};

const DAY = 86400;

/** Seconds in +24d20h31m25.2s. */
export const span = (word: string) =>
  [...word.matchAll(/([0-9.]+)([dhms])/g)].reduce((all, [, count, unit]) => all + Number(count) * {d: DAY, h: 3600, m: 60, s: 1}[unit as "d"], 0);

export type Look = {t: number; at: number; passed: boolean};
export type Line = {t: number; text: string};
export type Run = {typed: Line[]; command: string; begins: number; runs: number; ends: number; lines: Line[]; looks: Look[]};

/** What was typed and printed from one card of the recording to the next. */
export const runs: Run[] = [];
for (const row of data.rows) {
  if (row.kind === "scene") runs.push({typed: [], command: "", begins: 0, runs: 0, ends: 0, lines: [], looks: []});
  const run = runs[runs.length - 1];
  if (row.kind === "typed") {
    if (!run.typed.length) run.begins = row.t;
    run.command += row.text;
    run.typed.push({t: row.t, text: run.command});
  }
  if (row.kind === "run") run.runs = row.t;
  if (row.kind === "ended") run.ends = row.t;
  if (row.kind === "said") {
    for (const text of (row.text ?? "").replace(/\r/g, "").replace(/\n$/, "").split("\n")) {
      run.lines.push({t: row.t, text});
      const look = text.match(/^\+(\S+)\s+[0-9]+ s\s.*(passed|FAILED)/);
      if (look) run.looks.push({t: row.t, at: span(look[1]), passed: look[2] === "passed"});
    }
  }
}

export const spoken = (seconds: number, fine = false) => {
  const d = Math.floor(seconds / DAY);
  const h = Math.floor((seconds % DAY) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return [d ? `${d}d` : "", h ? `${h}h` : "", m ? `${m}m` : "", fine && s >= 0.05 ? `${s.toFixed(1)}s` : ""].join("") || "0";
};
