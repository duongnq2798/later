import {C, MONO, along, useSeconds} from "./look";
import {data, type Run} from "./data";

const COLUMNS = 106;

/** Which second of the recording is shown, and how much faster than it was. */
export type Way = [number, number][];
export const useRecorded = (way: Way) => {
  const now = useSeconds();
  const at = along(now, way);
  const fast = (along(now + 0.05, way) - along(now - 0.05, way)) / 0.1;
  return {at, fast};
};

const colour = (line: string) => {
  if (/FAILED|^ {2}failed at/.test(line)) return C.bad;
  if (/passed/.test(line)) return C.good;
  if (/^The check begins|^Four faults|times as fast/.test(line)) return C.time;
  if (/^ {2}[a-zA-Z]/.test(line)) return C.text;
  return C.dim;
};

const wrap = (line: string) => {
  const out: string[] = [];
  let rest = line;
  while (rest.length > COLUMNS) {
    let cut = rest.lastIndexOf(" ", COLUMNS);
    if (cut < 40) cut = COLUMNS;
    out.push(rest.slice(0, cut));
    rest = "    " + rest.slice(cut + 1);
  }
  return [...out, rest];
};

export const Terminal = ({run, way, height, marks = [], size = 26}: {run: Run; way: Way; height: number; marks?: {words: string; from: number}[]; size?: number}) => {
  const {at, fast} = useRecorded(way);
  const now = useSeconds();
  const typed = run.typed.filter((one) => one.t <= at).at(-1)?.text ?? "";
  const line = size * 1.42;
  const rows = Math.floor((height - 86) / line);
  const command = wrap(`$ ${run.command}`);
  const shown = `$ ${typed}`.length;
  let left = shown;
  const typedRows = command.map((row, i) => {
    const plain = i ? row.slice(4) : row;
    const part = plain.slice(0, Math.max(0, left));
    left -= plain.length + 1;
    return (i ? "    " : "") + part;
  }).filter((row, i) => !i || row.trim());
  // The commands that make a machine from the points come after the verdict.
  const verdict = run.lines.findIndex((one) => /^ {2}failed at/.test(one.text));
  const printed = run.lines.slice(0, verdict < 0 ? undefined : verdict + 1).filter((one) => one.t <= at).flatMap((one) => wrap(one.text).map((text) => ({text, colour: colour(one.text)})));
  while (printed.length && !printed.at(-1)!.text.trim()) printed.pop();
  const room = rows - typedRows.length;
  const last = printed.slice(-room);
  const running = at > run.runs && at < run.ends;
  return (
    <div style={{height, background: C.bar, border: `2px solid ${C.edge}`, borderRadius: 14, overflow: "hidden", fontFamily: MONO, fontSize: size}}>
      <div style={{height: 50, display: "flex", alignItems: "center", padding: "0 24px", gap: 10, borderBottom: `2px solid ${C.edge}`, fontSize: 21, color: C.dim}}>
        {[C.bad, C.time, C.good].map((one) => <div key={one} style={{width: 13, height: 13, borderRadius: 7, background: one, opacity: 0.8}} />)}
        <span style={{marginLeft: 14}}>recorded on a GitHub runner with virtax, 24 December 2026</span>
        <span style={{marginLeft: "auto", color: running && fast > 1.3 ? C.time : C.dim}}>
          {at > run.runs ? `${took(Math.min(at, run.ends) - run.runs)} ${at < run.ends ? "so far" : "in all"}` : ""}
          {running && fast > 1.3 ? `, shown ${Math.round(fast)}× faster` : ""}
        </span>
      </div>
      <div style={{padding: "14px 24px", lineHeight: `${line}px`, whiteSpace: "pre"}}>
        {typedRows.map((row, i) => <div key={i} style={{color: C.text}}>{marked(row, marks.filter((one) => one.from <= now).map((one) => one.words))}{i === typedRows.length - 1 && at < run.runs ? <span style={{background: C.text}}> </span> : null}</div>)}
        {last.map((one, i) => <div key={printed.length - last.length + i} style={{color: one.colour}}>{one.text || " "}</div>)}
      </div>
    </div>
  );
};

const took = (seconds: number) => (seconds < 60 ? `${Math.floor(seconds)} s` : `${Math.floor(seconds / 60)} min ${Math.floor(seconds % 60)} s`);

const marked = (row: string, words: string[]) => {
  const spots = words.map((word) => [row.indexOf(word), word] as const).filter(([at]) => at >= 0).sort((a, b) => a[0] - b[0]);
  const out: React.ReactNode[] = [];
  let from = 0;
  for (const [at, word] of spots) {
    out.push(row.slice(from, at), <span key={at} style={{color: C.back, background: C.time, borderRadius: 4}}>{word}</span>);
    from = at + word.length;
  }
  return [...out, row.slice(from)];
};

/** The requests that the original got all the while, ten a second. */
export const Original = ({way}: {way: Way}) => {
  const {at} = useRecorded(way);
  const count = Math.min(data.asked, Math.floor(at / data.every) + 1);
  const bars = 44;
  return (
    <div style={{height: 64, display: "flex", alignItems: "center", gap: 26, padding: "0 26px", background: C.goodBox, border: `2px solid ${C.good}`, borderRadius: 14, fontSize: 27}}>
      <span style={{color: C.good, fontWeight: 600}}>The original HAProxy serves on</span>
      <div style={{display: "flex", gap: 5, alignItems: "center"}}>
        {Array.from({length: bars}, (_, i) => (
          <div key={i} style={{width: 5, height: 26, borderRadius: 2, background: C.good, opacity: (count + i) % 8 === 0 ? 1 : 0.35}} />
        ))}
      </div>
      <span style={{marginLeft: "auto", fontFamily: MONO, color: C.text}}>{count.toLocaleString("en-US")} of {data.asked.toLocaleString("en-US")} requests so far, all answered</span>
    </div>
  );
};
