import {Audio} from "@remotion/media";
import {useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode} from "react";
import {AbsoluteFill, Easing, continueRender, delayRender, getInputProps, staticFile, useCurrentFrame} from "remotion";
import {data, runs, spoken} from "../data";
import {FAILS, T, alone, bright, world} from "./camera";
import {drawer, type Drawer} from "./world";
import {AMBER, BOTH, FACE, GREEN, IN, INK, MONO, PAPER, Piece, RED, Words, go, useNow} from "./words";

const run = runs.find((one) => one.command.startsWith("./later find haproxy"))!;
const Sun = ({style}: {style?: CSSProperties}) => {
  const frame = useCurrentFrame();
  const now = useNow();
  const canvas = useRef<HTMLCanvasElement>(null);
  const draw = useRef<Drawer | null>(null);
  const {fine = 2} = getInputProps() as {fine?: number};
  // What is written on the machines needs the typeface.
  const [handle] = useState(() => delayRender("the typeface"));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    document.fonts.load(`600 84px "${FACE}"`, "haproxy").then((there) => {
      if (!there.length) throw new Error("the typeface is not there");
      setReady(true);
    });
  }, []);
  useLayoutEffect(() => {
    if (!ready) return;
    draw.current ??= drawer(canvas.current!);
    draw.current(world(now), frame, fine);
    continueRender(handle);
  });
  return <canvas ref={canvas} width={1920} height={1080} style={{width: 1920, height: 1080, ...style}} />;
};

const At = ({x, y, children, center}: {x: number; y: number; children: ReactNode; center?: boolean}) => (
  <div style={{position: "absolute", left: x, top: y, translate: center ? "-50% -50%" : undefined, textAlign: center ? "center" : undefined}}>{children}</div>
);

const Small = ({children, colour = PAPER, size = 26, style}: {children: ReactNode; colour?: string; size?: number; style?: CSSProperties}) => (
  <div style={{fontFamily: MONO, fontSize: size, color: colour, whiteSpace: "nowrap", letterSpacing: "-0.01em", ...style}}>{children}</div>
);

const two = (n: number) => String(Math.floor(n)).padStart(2, "0");
const Count = ({days, colour, size}: {days: number; colour: string; size: number}) => {
  const minutes = Math.round(days * 1440);
  const parts = [[two(minutes / 1440), "d"], [two((minutes % 1440) / 60), "h"], [two(minutes % 60), "m"]];
  return (
    <div style={{fontFamily: FACE, fontWeight: 500, fontSize: size, color: colour, letterSpacing: "-0.045em", lineHeight: 0.9, whiteSpace: "nowrap", display: "flex", gap: "0.2em"}}>
      {parts.map(([n, unit]) => (
        <span key={unit} style={{display: "inline-flex", alignItems: "baseline"}}>
          {[...n].map((c, i) => <span key={i} style={{display: "inline-block", width: "0.58em", textAlign: "center"}}>{c}</span>)}
          <span style={{fontSize: "0.42em", opacity: 0.6, marginLeft: "0.08em", letterSpacing: 0}}>{unit}</span>
        </span>
      ))}
    </div>
  );
};

/** It works, and then nobody comes. */
const Before = () => {
  const now = useNow();
  const ink = `color-mix(in oklab, ${INK} ${Math.round(100 * Math.min(1, Math.max(0, (bright(now) - 0.2) / 0.2)))}%, ${PAPER})`;
  return (
    <>
      <At x={130} y={300}><Words text={"Your service\nworks today."} at={0.45} until={T.alone - 0.1} size={132} colour={INK} /></At>
      <At x={136} y={640}>
        <div style={{display: "flex", gap: 18}}>
          {[0, 1, 2].map((i) => (
            <Piece key={i} at={T.visitors + i * 0.5} until={T.alone - 0.1} blur={8}>
              <div style={{display: "flex", alignItems: "center", gap: 14, padding: "15px 26px", borderRadius: 99, background: "rgba(23,21,15,.92)"}}>
                <span style={{width: 13, height: 13, borderRadius: 9, background: GREEN, boxShadow: `0 0 16px ${GREEN}`}} />
                <Small size={29}>{`visitor ${i + 1}`}</Small>
                <Small size={29} colour={GREEN}>200</Small>
              </div>
            </Piece>
          ))}
        </div>
      </At>
      <At x={130} y={96}><Words text="Then nobody comes for a while." at={T.alone + 0.05} until={T.dead + 0.02} size={76} colour={ink} /></At>
      <At x={130} y={852}>
        <Piece at={T.alone + 0.25} until={T.dead + 0.02} up={20}>
          <Count days={alone(now)} colour={ink} size={150} />
        </Piece>
      </At>
    </>
  );
};

const Dead = () => {
  const now = useNow();
  const shake = Math.exp(-(now - T.dead) * 9) * Math.sin((now - T.dead) * 90) * 14;
  return (
    <div style={{position: "absolute", inset: 0, translate: `${shake}px ${shake * 0.6}px`}}>
      <At x={1010} y={236}><Words text={"Now it answers\n*nobody."} at={T.dead + 0.03} until={T.wait} size={112} mark={RED} step={0.05} /></At>
      <At x={1016} y={530}>
        <div style={{height: 52}}><Piece at={T.dead + 0.9} until={T.wait}><Small colour={RED} size={40}>wget: download timed out</Small></Piece></div>
        <Piece at={T.dead + 0.04} until={T.wait} style={{marginTop: 44}} blur={6}><Count days={FAILS} colour={PAPER} size={104} /></Piece>
        <Piece at={T.dead + 1.25} until={T.wait} style={{marginTop: 30}}>
          <Small size={33} style={{opacity: 0.8, lineHeight: 1.5}}>without a visitor. HAProxy 3.5.1,<br />official image, rate-limit sessions</Small>
        </Piece>
      </At>
    </div>
  );
};

const Wait = () => (
  <>
    <At x={960} y={500} center><Words text={"To see that in a test,\nyou would wait *25 *days."} at={T.wait + 0.05} until={T.unless - 0.05} size={128} step={0.045} /></At>
    <At x={960} y={500} center><Words text={"Or send a copy ahead."} at={T.unless} until={T.name} size={128} step={0.13} /></At>
  </>
);

const Name = () => {
  const now = useNow();
  const x = go(now, T.name, T.name + 1.1);
  const gone = go(now, T.copies - 0.3, T.copies, 0, 1, IN);
  if (now > T.copies) return null;
  return (
    <AbsoluteFill style={{alignItems: "center", justifyContent: "center"}}>
      <div style={{fontFamily: FACE, fontWeight: 600, fontSize: 440, color: INK, letterSpacing: `${-0.055 + (1 - x) * 0.14}em`, scale: String(1.22 - 0.22 * x + gone * 0.5), opacity: 1 - gone,
        filter: `blur(${(1 - x) * 26 + gone * 30}px)`, lineHeight: 1, marginTop: -510}}>later</div>
    </AbsoluteFill>
  );
};

/** The recorded command, faster than it was. */
const from = 14.4;
const typed = 15.62;
const recorded = (now: number) => now < T.run + 1.45
  ? go(now, T.run + 0.35, T.run + 1.4, from, typed, Easing.linear)
  : go(now, T.run + 1.45, T.failed, typed, run.looks.find((one) => !one.passed)!.t + 0.01, Easing.linear);
const speed = Math.round((run.looks.find((one) => !one.passed)!.t - typed) / (T.failed - T.run - 1.45));

const Terminal = () => {
  const now = useNow();
  if (now < T.run - 0.1 || now > T.closer + 0.3) return null;
  const t = recorded(now);
  const shown = run.typed.filter((one) => one.t <= t).at(-1)?.text ?? "";
  const lines = run.lines.filter((one) => one.t <= t && one.text)
    // The columns stand wide apart for longer words than there are here.
    .map((one) => ({...one, text: one.text.replace(/^(\+\S+|) {14}/, "$1")}));
  const come = go(now, T.run - 0.1, T.run + 0.9);
  const typing = go(now, T.run + 0.3, T.run + 1.6, 0, 1, BOTH);
  const last = go(now, T.failed, T.failed + 0.5, 0, 1, OUTER);
  const gone = go(now, T.closer - 0.12, T.closer + 0.25, 0, 1, IN);
  const HIGH = 56;
  const ROOM = 11;
  const over = Math.max(0, lines.length - ROOM);
  const newest = lines.at(-1);
  // The recording stands still from the failure on, and the film does not.
  const since = (then: number) => (t - then) / speed + Math.max(0, now - T.failed);
  const slide = newest && over ? 1 - Math.min(1, since(newest.t) / 0.12) : 0;
  return (
    <AbsoluteFill style={{perspective: 2200, opacity: Math.min(1, come * 1.6) * (1 - gone), filter: `blur(${(1 - come) * 24 + gone * 26}px)`}}>
      <div style={{position: "absolute", left: 190, top: 120, width: 1540, height: 830, borderRadius: 26, overflow: "hidden", background: "linear-gradient(160deg, rgba(26,24,20,.94), rgba(13,12,11,.97))",
        border: "1.5px solid rgba(255,240,210,.17)", boxShadow: "0 80px 160px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,255,255,.12)", transformOrigin: `${22 + 28 * typing}% ${20 + 35 * typing}%`,
        transform: `translateY(${(1 - come) * 260}px) rotateX(${(1 - come) * 26 + 7 - 7 * typing}deg) rotateY(${-13 + 13 * typing}deg) scale(${1.42 - 0.42 * typing + last * 0.11 + 0.05 * go(now, T.run + 1.5, T.failed, 0, 1, Easing.linear)})`}}>
        <div style={{height: 62, display: "flex", alignItems: "center", padding: "0 30px", gap: 12, borderBottom: "1px solid rgba(255,240,210,.1)"}}>
          {[0, 1, 2].map((i) => <span key={i} style={{width: 14, height: 14, borderRadius: 9, background: "rgba(255,240,210,.2)"}} />)}
          <Small size={27} style={{marginLeft: "auto", color: AMBER, opacity: go(now, T.run + 1.5, T.run + 1.9)}}>{`a real recording, ${speed}× faster`}</Small>
        </div>
        <div style={{padding: "26px 38px", fontFamily: MONO, fontSize: 34, color: PAPER, whiteSpace: "pre"}}>
          <div style={{lineHeight: "46px", marginBottom: 18}}>
            <span style={{color: AMBER}}>$ </span>{shown}<span style={{display: "inline-block", width: 17, height: 34, background: AMBER, verticalAlign: "-6px", marginLeft: 3, opacity: t < typed || Math.floor(now * 3) % 2 ? 1 : 0}} />
          </div>
          <div style={{height: HIGH * ROOM, overflow: "hidden", margin: "0 -38px", padding: "0 38px"}}>
            <div style={{translate: `0 ${(slide - (over ? 1 : 0)) * HIGH}px`}}>
              {lines.slice(-ROOM - (over ? 1 : 0)).map((one) => {
                const bad = one.text.includes("FAILED");
                const good = / passed$/.test(one.text);
                const cut = bad ? one.text.indexOf("FAILED") : good ? one.text.lastIndexOf("passed") : one.text.length;
                const fresh = go(since(one.t), 0, 0.35, 1, 0);
                return (
                  <div key={one.t + one.text} style={{maskImage: one.text.length > 73 ? "linear-gradient(90deg, #000 84%, transparent 97%)" : undefined, lineHeight: `${HIGH}px`, height: HIGH, margin: "0 -38px", padding: "0 38px", background: bad ? `rgba(255,75,56,${0.2 + 0.3 * fresh})` : good ? `rgba(143,227,136,${0.14 * fresh})` : undefined}}>
                    <span style={{opacity: bad || good ? 1 : 0.6}}>{one.text.slice(0, cut)}</span><span style={{color: bad ? RED : GREEN, fontWeight: 600}}>{one.text.slice(cut)}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
const OUTER = Easing.bezier(0.2, 0.9, 0.25, 1);

/** Half, and half of that. */
const steps = (() => {
  let good = 24 * 86400;
  let ill = 25 * 86400;
  const all = [{good, ill}];
  for (const one of run.looks) {
    if (one.at <= 24 * 86400 || one.at >= 25 * 86400) continue;
    if (one.passed ? one.at > good : one.at < ill) {
      if (one.passed) good = one.at; else ill = one.at;
      all.push({good, ill});
    }
  }
  return all;
})();
const verdict = run.lines.map((one) => one.text.match(/^The check begins to fail between (\+\S+) and (\+[^\s,]+), in (\d of \d) tries/)).find(Boolean)!;
const width = (seconds: number) => seconds >= 3600 ? [(seconds / 3600).toFixed(seconds < 36000 && seconds % 3600 ? 1 : 0), "hours"] : seconds >= 100 ? [String(Math.round(seconds / 60)), "minutes"] : [seconds < 10 ? seconds.toFixed(1) : String(Math.round(seconds)), "seconds"];

const Closer = () => {
  const now = useNow();
  if (now < T.closer - 0.05 || now > T.serves) return null;
  // In the end the two seconds that the verdict names, and no others.
  const all = [...steps.filter((one) => one.ill - one.good > 3.2)];
  // Each half comes sooner than the one before; sound.py has the same times.
  const long = all.map((_, i) => 0.2 - (0.13 * i) / (all.length - 1));
  const total = long.reduce((a, b) => a + b, 0);
  let left = Math.max(0, now - T.closer - 0.25);
  let n = 0;
  while (n < all.length && left >= long[n]) left -= long[n++];
  const done = n >= all.length;
  const part = done ? 1 : left / long[n];
  const size = done ? 2.8 : all[n].ill - all[n].good;
  const [figure, unit] = width(size);
  const half = 620;
  const before = !done && n ? all[n - 1] : null;
  const right = before && all[n].good === before.good;
  const move = go(part, 0, 0.7);
  const from = 960 - half + (before && !right ? half * (1 - move) : 0);
  const till = 960 + half - (before && right ? half * (1 - move) : 0);
  const gone = go(now, T.serves - 0.25, T.serves, 0, 1, IN);
  const come = go(now, T.closer, T.closer + 0.6);
  return (
    <AbsoluteFill style={{opacity: 1 - gone, filter: gone ? `blur(${gone * 20}px)` : undefined}}>
      <At x={960} y={196} center><Words text={"It goes back, and halves the day."} at={T.closer + 0.05} until={T.serves} size={70} /></At>
      <At x={960} y={470} center>
        <div style={{fontFamily: FACE, fontWeight: 500, fontSize: 330, letterSpacing: "-0.05em", color: done ? AMBER : PAPER, lineHeight: 0.95, opacity: come, scale: String(done ? go(now, T.closer + 0.25 + total, T.closer + 0.8 + total, 1.14, 1) : 1 + 0.03 * (1 - part)), whiteSpace: "nowrap", display: "flex", alignItems: "baseline", gap: "0.14em"}}>
          {figure}<span style={{fontSize: "0.34em", letterSpacing: "-0.03em", opacity: 0.85}}>{unit}</span>
        </div>
      </At>
      <svg width={1920} height={1080} style={{position: "absolute", opacity: come}}>
        <line x1={0} x2={1920} y1={738} y2={738} stroke={PAPER} strokeOpacity={0.25} strokeWidth={3} />
        {[0, 1].map((side) => {
          // The new bound comes from the middle, where the copy was asked.
          const edge = side ? 960 + half : 960 - half;
          const off = before ? (right ? (side ? -half * (1 - move) : 0) : (side ? 0 : half * (1 - move))) : 0;
          const x = edge + off;
          const bad = side === 1;
          return (
            <g key={side}>
              <rect x={side ? x : 0} y={722} width={side ? Math.max(0, 1920 - x) : Math.max(0, x)} height={32} fill={bad ? RED : GREEN} opacity={0.2} />
              <line x1={x} x2={x} y1={690} y2={786} stroke={bad ? RED : GREEN} strokeWidth={5} />
              <circle cx={x} cy={738} r={17} fill={bad ? RED : GREEN} />
            </g>
          );
        })}
        <rect x={from + 17} width={Math.max(0, till - from - 34)} y={734} height={8} fill={AMBER} opacity={0.95} />
      </svg>
      <At x={340} y={830} center><Small colour={GREEN} size={35} style={{opacity: go(now, T.closer + 0.2, T.closer + 0.5)}}>{`${done ? verdict[1] : `+${spoken(all[n].good, all[n].ill - all[n].good < 600)}`}`}<br />passed</Small></At>
      <At x={1580} y={830} center><Small colour={RED} size={35} style={{opacity: go(now, T.closer + 0.2, T.closer + 0.5)}}>{`${done ? verdict[2] : `+${spoken(all[n].ill, all[n].ill - all[n].good < 600)}`}`}<br />FAILED</Small></At>
      <At x={960} y={948} center><Piece at={T.closer + 0.3 + total} until={T.serves}><Small size={42} colour={AMBER}>{`${verdict[3]} tries, in under four minutes`}</Small></Piece></At>
    </AbsoluteFill>
  );
};

const Serves = () => {
  const now = useNow();
  const n = Math.round(go(now, T.serves + 0.1, T.serves + 1.7, 0, data.asked));
  return (
    <>
      <At x={1010} y={236}><Words text={"The original\nnever stopped."} at={T.serves + 0.03} until={T.found} size={122} colour={INK} /></At>
      <At x={1014} y={560}>
        <Piece at={T.serves + 0.35} until={T.found}>
          <div style={{fontFamily: FACE, fontSize: 158, fontWeight: 500, letterSpacing: "-0.045em", color: INK, lineHeight: 1, fontVariantNumeric: "tabular-nums"}}>{n.toLocaleString("en")}</div>
          <Small colour={INK} size={37} style={{marginTop: 14, lineHeight: 1.5}}>requests during the recording,<br />every one answered</Small>
        </Piece>
      </At>
    </>
  );
};

const FOUND = [
  ["FreeUnit 1.37.3", "42.7", "stops answering for seven days, with no\nspare process and idle_timeout of a week", RED],
  ["Vault 2.2", "32", "ends a login 32 days after it was made,\nas its manual says", AMBER],
] as const;
const Found = () => {
  const each = (T.same - T.found) / FOUND.length;
  return (
    <>
      {FOUND.map(([name, day, what, colour], i) => {
        const at = T.found + i * each;
        return (
          <div key={name}>
            <At x={130} y={250}><Words text={name} at={at + 0.02} until={at + each} size={84} step={0.05} /></At>
            <At x={124} y={360}>
              <Piece at={at + 0.08} until={at + each} up={60}>
                <div style={{fontFamily: FACE, fontWeight: 500, letterSpacing: "-0.055em", fontSize: 300, lineHeight: 0.98, color: colour, whiteSpace: "nowrap"}}><span style={{fontSize: "0.4em", letterSpacing: "-0.03em"}}>day </span>{day}</div>
              </Piece>
            </At>
            <At x={136} y={700}><Piece at={at + 0.1} until={at + each}><Small size={38} style={{whiteSpace: "pre", lineHeight: 1.42}}>{what}</Small></Piece></At>
          </div>
        );
      })}
    </>
  );
};

const Same = () => (
  <>
    {["Same image.", "Same kernel.", "Same KVM."].map((text, i) => (
      <At key={text} x={130} y={250 + i * 140}><Words text={text} at={T.same + 0.03 + i * 0.5} until={T.end} size={124} colour={INK} /></At>
    ))}
    <At x={136} y={760}><Words text={"Only the waiting is gone."} at={T.same + 1.4} until={T.end} size={66} colour={INK} /></At>
    <At x={138} y={862}><Piece at={T.same + 1.6} until={T.end}><Small colour={INK} size={38}>changed: one program of virtax on the host, virtax-vmm</Small></Piece></At>
  </>
);

const End = () => {
  const now = useNow();
  if (now < T.end) return null;
  const x = go(now, T.end, T.end + 1.2);
  const gone = go(now, T.over - 0.8, T.over - 0.1, 0, 1, Easing.linear);
  return (
    <AbsoluteFill style={{alignItems: "center", opacity: 1 - gone}}>
      <div style={{marginTop: 150, fontFamily: FACE, fontWeight: 600, fontSize: 290, color: PAPER, letterSpacing: `${-0.055 + (1 - x) * 0.1}em`, lineHeight: 1, filter: `blur(${(1 - x) * 24}px)`, opacity: Math.min(1, x * 1.6)}}>later</div>
      <Words text="See your service fail weeks from now, in minutes." at={T.end + 0.45} until={T.over + 1} size={58} step={0.05} style={{marginTop: 26}} />
      <Piece at={T.end + 1.15} until={T.over + 1} style={{position: "absolute", bottom: 82}}>
        <Small size={42}>github.com/duongnq2798/later</Small>
      </Piece>
    </AbsoluteFill>
  );
};

/** A little noise over what is blurred and dark, which would show steps without it. */
let noise = "";
const grain = () => {
  if (noise) return noise;
  const sheet = document.createElement("canvas");
  sheet.width = sheet.height = 256;
  const pen = sheet.getContext("2d")!;
  const all = pen.createImageData(256, 256);
  let x = 24;
  for (let i = 0; i < all.data.length; i += 4) {
    x = (Math.imul(x, 1103515245) + 12345) >>> 0;
    const white = x / 4294967296;
    all.data.fill(white > 0.5 ? 255 : 0, i, i + 3);
    all.data[i + 3] = Math.round(Math.abs(white - 0.5) * (white > 0.5 ? 12 : 30));
  }
  pen.putImageData(all, 0, 0);
  return (noise = `url(${sheet.toDataURL()})`);
};

export const Launch = () => {
  const now = useNow();
  // Behind the terminal and the figures the world is out of focus.
  const back = now >= T.wait && now < T.name ? go(now, T.wait, T.wait + 0.6, 0, 0.9) : now < T.run ? 0 : now < T.serves ? go(now, T.run - 0.1, T.run + 0.8) : 0;
  const dim = back * (0.42 + 0.22 * go(now, T.closer, T.closer + 0.5));
  // What stands on the picture needs some shade on the side where it stands.
  const side = now >= T.found && now < T.same ? 0.45 : 0;
  return (
    <AbsoluteFill style={{background: "#000"}}>
      <AbsoluteFill style={{filter: back ? `blur(${back * 13}px)` : undefined, scale: String(1 + back * 0.04)}}><Sun /></AbsoluteFill>
      {dim ? <AbsoluteFill style={{background: `rgba(8,7,6,${dim})`}} /> : null}
      {dim ? <AbsoluteFill style={{backgroundImage: grain(), backgroundPosition: `${(now * 60 * 97) % 256}px ${(now * 60 * 57) % 256}px`}} /> : null}
      {side ? <AbsoluteFill style={{background: `linear-gradient(90deg, rgba(8,6,10,${side}), rgba(8,6,10,0) 62%)`}} /> : null}
      {now < T.dead + 0.6 ? <Before /> : null}
      {now >= T.dead && now < T.wait ? <Dead /> : null}
      {now >= T.wait && now < T.name ? <Wait /> : null}
      {now >= T.name && now < T.copies ? <Name /> : null}
      <At x={960} y={236} center><Words text={"Copies of your running machine,\neach a day further."} at={T.copies + 0.02} until={T.run + 0.05} size={104} colour={INK} step={0.05} /></At>
      <Terminal />
      <Closer />
      {now >= T.serves && now < T.found ? <Serves /> : null}
      {now >= T.found && now < T.same ? <Found /> : null}
      {now >= T.same && now < T.end ? <Same /> : null}
      <End />
      <Audio src={staticFile("launch/sound.mp3")} />
    </AbsoluteFill>
  );
};
