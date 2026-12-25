import {Audio} from "@remotion/media";
import {AbsoluteFill, Sequence, staticFile, useCurrentFrame} from "remotion";
import {cut, panes, standing, type Note, type PaneName, type Scene} from "./data";
import {C, FPS, MONO, SANS, along, rise, softly} from "./look";

// The window, in pixels: a letter of 20 px is 12 wide.
const SIZE = 20;
const WIDE = 12;
const LINE = 27;
const PAD = 18;
const HEAD = 36;
const LEFT = 11;
const TOP = 58;
const GAP = 14;
const width = (name: PaneName) => panes[name].columns * WIDE + 2 * PAD;
const height = (name: PaneName) => panes[name].rows * LINE + HEAD + 20;
const PLACES: Record<PaneName, [number, number]> = {
  main: [LEFT, TOP], second: [LEFT + width("main") + GAP, TOP],
  machines: [LEFT, TOP + height("main") + GAP], asked: [LEFT + width("main") + GAP, TOP + height("main") + GAP],
};
const HEADS: Record<PaneName, string> = {
  main: "terminal", second: "second terminal", machines: "vx machine list, every second", asked: "the original HAProxy, asked from outside twice a second",
};

const Words = ({line}: {line: string}) => {
  // Verdicts have a colour here; nothing else of a terminal's text is touched.
  const parts = line.split(/(\bpassed\b|\bFAILED\b|"failed"|wget: download timed out|curl: \(28\) Operation timed out)/);
  return <>{parts.map((part, i) => <span key={i} style={i % 2 ? {color: part === "passed" ? C.good : C.bad} : undefined}>{part}</span>)}</>;
};

const Pane = ({name, at}: {name: PaneName; at: number}) => {
  const {lines, cursor} = standing(name, at);
  const [x, y] = PLACES[name];
  const typed = name === "main" || name === "second";
  return (
    <div style={{position: "absolute", left: x, top: y, width: width(name), height: height(name), background: C.pane, border: `1px solid ${C.edge}`, borderRadius: 10, boxSizing: "border-box", overflow: "hidden"}}>
      <div style={{height: HEAD, background: C.bar, color: C.dim, fontFamily: SANS, fontSize: 18, lineHeight: `${HEAD}px`, padding: `0 ${PAD}px`}}>{HEADS[name]}</div>
      <div style={{position: "absolute", left: PAD, top: HEAD + 8, fontFamily: MONO, fontSize: SIZE, lineHeight: `${LINE}px`, whiteSpace: "pre", color: C.text}}>
        {lines.map((line, i) => <div key={i} style={{height: LINE}}><Words line={line} /></div>)}
        {typed ? <div style={{position: "absolute", left: cursor[0] * WIDE, top: cursor[1] * LINE + 2, width: WIDE, height: LINE - 4, background: C.text, opacity: 0.75}} /> : null}
      </div>
    </div>
  );
};

/** Where in the window a note's words stand at this second of the take, or nowhere. */
const spot = (note: Note, at: number) => {
  const {lines} = standing(note.pane, at);
  const found = lines.flatMap((line, row) => [...line.matchAll(new RegExp(note.find, "dg"))].map((one) => ({row, from: one.indices![note.group ?? 0][0], to: one.indices![note.group ?? 0][1]})));
  const one = note.last ? found.at(-1) : found[0];
  if (!one) return null;
  const [x, y] = PLACES[note.pane];
  return {x: x + PAD + one.from * WIDE + 1, y: y + HEAD + 9 + one.row * LINE, w: (one.to - one.from) * WIDE, h: LINE};
};

const NoteOn = ({note, number, now, at}: {note: Note; number: number; now: number; at: number}) => {
  const seen = Math.min(rise(now, note.from, 0.3), 1 - rise(now, note.to - 0.25, 0.25));
  const here = seen > 0 ? spot(note, at) : null;
  if (!here) return null;
  const far = note.far ?? 34;
  const box = {x: here.x - 5, y: here.y - 1, w: here.w + 10, h: here.h + 2};
  const middle = box.x + box.w / 2 + (note.shift ?? 0);
  const label: React.CSSProperties =
    note.place === "right" ? {left: box.x + box.w + far, top: box.y + box.h / 2, transform: "translateY(-50%)"}
    : note.place === "left" ? {right: 1920 - box.x + far, top: box.y + box.h / 2, transform: "translateY(-50%)"}
    : note.place === "below" ? {left: middle, top: box.y + box.h + far, transform: "translateX(-50%)"}
    : {left: middle, bottom: 1080 - box.y + far, transform: "translateX(-50%)"};
  const line = note.place === "right" ? {left: box.x + box.w, top: box.y + box.h / 2 - 1, width: far, height: 2}
    : note.place === "left" ? {left: box.x - far, top: box.y + box.h / 2 - 1, width: far, height: 2}
    : note.place === "below" ? {left: box.x + box.w / 2 - 1, top: box.y + box.h, width: 2, height: far}
    : {left: box.x + box.w / 2 - 1, top: box.y - far, width: 2, height: far};
  return (
    <div style={{opacity: seen}}>
      <div style={{position: "absolute", left: box.x, top: box.y, width: box.w, height: box.h, border: `2px solid ${C.mark}`, borderRadius: 6, boxSizing: "border-box"}} />
      <div style={{position: "absolute", background: C.mark, ...line}} />
      <div style={{position: "absolute", ...label, display: "flex", alignItems: "center", gap: 10, background: C.mark, color: "#17130a", borderRadius: 8, padding: "6px 14px 6px 8px", fontFamily: SANS, fontWeight: 600, fontSize: 22, whiteSpace: "nowrap", boxShadow: "0 6px 24px rgba(0,0,0,.55)"}}>
        <span style={{width: 26, height: 26, borderRadius: 13, background: "#17130a", color: C.mark, display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 17}}>{number}</span>
        {note.text}
      </div>
    </div>
  );
};

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

const Window = ({scene}: {scene: Scene}) => {
  const now = useCurrentFrame() / FPS;
  const at = along(now, scene.way);
  const fast = (along(now + 0.02, scene.way) - along(now - 0.02, scene.way)) / 0.04;
  const looks = scene.look ?? [[0, 1, 960, 540]];
  const near = softly(now, looks.map(([t, zoom]) => [t, zoom]));
  const x = softly(now, looks.map(([t, , to]) => [t, to]));
  const y = softly(now, looks.map(([t, , , to]) => [t, to]));
  const rushed = fast > 1.25;
  const said = scene.says.find((one) => now >= one.from && now < one.to);
  return (
    <AbsoluteFill style={{background: C.back}}>
      <AbsoluteFill style={{transform: `scale(${near}) translate(${(960 - x) * (1 - 1 / near)}px, ${(540 - y) * (1 - 1 / near)}px)`}}>
        {(["machines", "asked", "main", "second"] as const).map((name) => <Pane key={name} name={name} at={at} />)}
        {scene.notes.map((note, i) => <NoteOn key={i} note={note} number={i + 1} now={now} at={at} />)}
      </AbsoluteFill>
      <div style={{position: "absolute", left: 0, right: 0, top: 0, height: 48, background: C.back, display: "flex", alignItems: "center", padding: "0 30px", fontFamily: SANS, fontSize: 21, color: C.dim}}>
        <span style={{color: C.text, fontWeight: 600, fontFamily: MONO, marginRight: 18}}>later</span>
        recorded in one take on a GitHub runner, virtax 0.1.21
        <span style={{marginLeft: "auto", fontFamily: MONO, color: C.dim}}>{clock(at)}</span>
        <span style={{marginLeft: 18, padding: "2px 0", borderRadius: 6, fontWeight: 600, width: 150, textAlign: "center", whiteSpace: "nowrap", boxSizing: "border-box", background: rushed ? C.mark : C.bar, color: rushed ? "#17130a" : C.text}}>{rushed ? `${Math.round(fast)}× faster` : "real speed"}</span>
      </div>
      <div style={{position: "absolute", left: 0, right: 0, bottom: 0, height: 118, background: C.back, display: "flex", alignItems: "center", justifyContent: "center", padding: "0 120px", textAlign: "center", fontFamily: SANS, fontSize: 34, lineHeight: 1.25, color: C.text}}>{said?.text}</div>
    </AbsoluteFill>
  );
};

/** The music steps back while somebody speaks. */
const loudness = (now: number) => {
  const quiet = cut.scenes.reduce((most, {at, after, voice, heard}) => {
    const from = at + (after ?? 0.4);
    return heard ? Math.max(most, Math.min(rise(now, from - 0.5, 0.5), 1 - rise(now, from + voice, 0.7))) : most;
  }, 0);
  return 0.3 - 0.2 * quiet;
};

export const Demo = () => (
  <AbsoluteFill style={{background: C.back}}>
    <Audio src={staticFile("music.mp3")} volume={(frame) => loudness(frame / FPS)} />
    {cut.scenes.map((scene) => (
      <Sequence key={scene.name} name={scene.name} from={Math.round(scene.at * FPS)} durationInFrames={Math.round((scene.at + scene.long) * FPS) - Math.round(scene.at * FPS)}>
        <Window scene={scene} />
        {scene.heard ? <Sequence from={Math.round((scene.after ?? 0.4) * FPS)}><Audio src={staticFile(`voice/${scene.name}.mp3`)} /></Sequence> : null}
      </Sequence>
    ))}
  </AbsoluteFill>
);
