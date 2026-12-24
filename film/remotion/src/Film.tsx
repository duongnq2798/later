import {Audio} from "@remotion/media";
import type {CSSProperties, ReactNode} from "react";
import {AbsoluteFill, Img, Sequence, interpolate, staticFile} from "remotion";
import {Days, Dot} from "./Days";
import {Original, Terminal, type Way} from "./Terminal";
import {data, FPS, runs, type Part} from "./data";
import {C, Come, MONO, Mono, SANS, along, rise, useSeconds} from "./look";

const [, , FIND, MENDED, UNIT, FAULTS] = runs;
const FULL = 2 ** 31;
const FAULT = 24 * 86400 + 20 * 3600 + 31 * 60 + 25.3;

export const Film = () => (
  <AbsoluteFill style={{background: C.back, color: C.text, fontFamily: SANS}}>
    <Audio src={staticFile("music.mp3")} volume={(frame) => loudness(frame / FPS)} />
    {data.parts.map((part) => {
      const Scene = SCENES[part.name];
      return (
        <Sequence key={part.name} name={part.name} from={Math.round(part.from * FPS)} durationInFrames={Math.round((part.from + part.long) * FPS) - Math.round(part.from * FPS)} premountFor={FPS}>
          <Audio src={staticFile(`voice/${part.name}.mp3`)} />
          <Fade long={part.long} first={part.name === "fail"} last={part.name === "end" || part.name === "find"}>
            <Scene {...part} />
          </Fade>
          <Captions {...part} />
        </Sequence>
      );
    })}
  </AbsoluteFill>
);

/** The music steps back while somebody speaks. */
const loudness = (now: number) => {
  const quiet = data.parts.reduce((most, {from, voice}) => Math.max(most, Math.min(rise(now, from - 0.5, 0.5), 1 - rise(now, from + voice, 0.7))), 0);
  return 0.34 - 0.21 * quiet;
};

// The run of HAProxy goes on from one scene to the next: no darkness between.
const Fade = ({long, first, last, children}: {long: number; first: boolean; last: boolean; children: ReactNode}) => {
  const now = useSeconds();
  const opacity = interpolate(now, [0, 0.35, long - 0.25, long], [first ? 1 : 0, 1, 1, last ? 1 : 0], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return <AbsoluteFill style={{opacity}}>{children}</AbsoluteFill>;
};

const Captions = ({said}: Part) => {
  const now = useSeconds();
  const one = said.find(({at, to}) => at - 0.05 <= now && now < to);
  return one ? (
    <div style={{position: "absolute", left: 100, right: 100, bottom: 52, textAlign: "center", fontSize: 40, lineHeight: "52px", color: C.text}}>{one.text}</div>
  ) : null;
};

const Head = ({children, right}: {children: ReactNode; right?: ReactNode}) => (
  <div style={{position: "absolute", left: 100, right: 100, top: 58, display: "flex", alignItems: "baseline", fontSize: 44, fontWeight: 600}}>
    <span>{children}</span>
    <span style={{marginLeft: "auto", fontSize: 28, fontWeight: 400, color: C.dim}}>{right}</span>
  </div>
);
const At = ({x = 100, y, children, style}: {x?: number; y: number; children: ReactNode; style?: CSSProperties}) => (
  <div style={{position: "absolute", left: x, top: y, ...style}}>{children}</div>
);

// ---- The scenes.

const Open = ({cues}: Part) => {
  const now = useSeconds();
  // While the voice says for how long nobody comes, these days go by.
  const gone = FAULT * along(now, [[cues["leave it"], 0], [cues["and it stops"] - 0.1, 1]]) ** 1.6;
  const ill = now >= cues["and it stops"];
  const day = Math.floor(gone / 86400);
  const date = new Date(Date.UTC(2026, 11, 24, 5, 6, 38) + gone * 1000);
  const x = (seconds: number) => 60 + (seconds / (26 * 86400)) * 1600;
  // Visitors come one after the other, then none for weeks, then three more.
  const visits = [...Array.from({length: 13}, (_, i) => ({at: 0.9 + i * 0.52, ok: true})),
    ...Array.from({length: 3}, (_, i) => ({at: cues["and it stops"] + 0.1 + i * 0.55, ok: false}))];
  return (
    <>
      <Head right="the recorded run follows">HAProxy 3.5.1, Docker's official image</Head>
      <At y={150} style={{width: 1720, height: 420, display: "flex", gap: 40}}>
        <div style={{width: 700, background: C.bar, border: `2px solid ${C.edge}`, borderRadius: 16, padding: "30px 36px", fontFamily: MONO, fontSize: 27, lineHeight: "41px", whiteSpace: "pre", color: C.dim}}>
          {"defaults\n mode http\n timeout client 5s\nfrontend web\n bind :8080\n"}
          <span style={{color: C.time}}>{" rate-limit sessions 100"}</span>
          {"\n http-request return status 200"}
        </div>
        <div style={{flex: 1, borderRadius: 16, border: `3px solid ${ill ? C.bad : C.good}`, background: ill ? C.badBox : C.goodBox, padding: "34px 44px"}}>
          <div style={{fontSize: 74, fontWeight: 600, color: ill ? C.bad : C.good}}>{ill ? "answers nobody" : "answers"}</div>
          <div style={{fontFamily: MONO, fontSize: 31, color: C.text, marginTop: 16}}>
            {ill ? "$ wget -T 2 -qO- 127.0.0.1:8080\nwget: download timed out".split("\n").map((one) => <div key={one}>{one}</div>) : "$ wget -T 2 -qO- 127.0.0.1:8080\nok".split("\n").map((one) => <div key={one}>{one}</div>)}
          </div>
          <div style={{marginTop: 34, display: "flex", gap: 60, fontSize: 27, color: C.dim}}>
            <div>date inside<Mono style={{display: "block", fontSize: 42, color: C.text}}>{date.toISOString().slice(0, 16).replace("T", " ")}</Mono></div>
            <div>without a visitor for<Mono style={{display: "block", fontSize: 42, color: C.time}}>{`${day}d ${String(Math.floor((gone % 86400) / 3600)).padStart(2, "0")}h ${String(Math.floor((gone % 3600) / 60)).padStart(2, "0")}m`}</Mono></div>
          </div>
        </div>
      </At>
      <At y={610} style={{width: 1720, height: 60, display: "flex", alignItems: "center", gap: 14, fontSize: 28, color: C.dim}}>
        <span style={{width: 150}}>visitors</span>
        {visits.map(({at, ok}, i) => {
          const come = rise(now, at, 0.3);
          return (
            <div key={i} style={{width: 78, height: 44, marginLeft: i === 13 ? 40 : 0, borderRadius: 8, textAlign: "center", lineHeight: "40px", fontFamily: MONO, fontSize: 24, opacity: come,
              translate: `0 ${(1 - come) * -26}px`, border: `2px solid ${ok ? C.good : C.bad}`, background: ok ? C.goodBox : C.badBox, color: ok ? C.good : C.bad}}>{ok ? "ok" : "—"}</div>
          );
        })}
      </At>
      <At y={700}>
        <svg width={1720} height={200} style={{overflow: "visible"}}>
          <line x1={60} x2={1660} y1={70} y2={70} stroke={C.edge} strokeWidth={5} />
          <line x1={60} x2={x(gone)} y1={70} y2={70} stroke={C.time} strokeWidth={7} />
          {Array.from({length: 27}, (_, i) => <line key={i} x1={x(i * 86400)} x2={x(i * 86400)} y1={58} y2={82} stroke={C.edge} strokeWidth={3} />)}
          <Dot x={60} passed size={17} />
          <text x={60} y={130} fontSize={30} fontWeight={600} fill={C.good}>today</text>
          {ill ? <Dot x={x(FAULT)} passed={false} size={19} fresh={rise(now, cues["and it stops"])} /> : <Dot x={x(gone)} passed size={11} />}
          {gone ? null : <text x={860} y={130} fontSize={30} fill={C.dim} textAnchor="middle">the next 26 days</text>}
          <text x={860} y={134} fontSize={42} fontWeight={600} fill={C.time} textAnchor="middle" opacity={rise(now, cues["In less"])}>later got there in 3 min 41 s</text>
          {ill ? <text x={x(FAULT)} y={130} fontSize={34} fontWeight={700} fontFamily={MONO} fill={C.bad} textAnchor="middle">+24d 20h 31m</text> : null}
        </svg>
      </At>
    </>
  );
};

const Name = ({cues}: Part) => {
  const now = useSeconds();
  const looks = 24;
  const x = (day: number) => 40 + day * 62;
  const gone = along(now, [[cues["It takes"], 0], [cues["and finds"], looks]]);
  const found = rise(now, cues["and finds"] + 0.2);
  return (
    <>
      <At x={200} y={170}>
        <Come at={0.1} style={{fontFamily: MONO, fontWeight: 700, fontSize: 210, lineHeight: "220px", letterSpacing: -8}}>later</Come>
        <Come at={0.8} style={{fontSize: 60, marginTop: 14}}>See your service fail weeks from now, in minutes.</Come>
      </At>
      <At x={170} y={640}>
        <svg width={1620} height={220} style={{overflow: "visible"}}>
          <line x1={40} x2={1600} y1={90} y2={90} stroke={C.edge} strokeWidth={4} />
          {Array.from({length: looks}, (_, i) => {
            const part = Math.min(1, Math.max(0, gone - i));
            return part ? <path key={i} pathLength={1} strokeDasharray={`${part} 1`} d={`M${x(i)} 90C${x(i + 0.18)} 40 ${x(i + 0.82)} 40 ${x(i + 1)} 90`} fill="none" stroke={C.time} strokeWidth={4} /> : null;
          })}
          {found ? <path pathLength={1} strokeDasharray={`${found} 1`} d={`M${x(24)} 90C${x(24.15)} 40 ${x(24.7)} 40 ${x(24.855)} 90`} fill="none" stroke={C.bad} strokeWidth={4} /> : null}
          {Array.from({length: looks}, (_, i) => (gone >= i + 1 ? <Dot key={i} x={x(i + 1)} y={90} passed size={9} fresh={Math.min(1, gone - i - 0.99)} /> : null))}
          <Dot x={x(0)} y={90} passed size={17} />
          {found > 0.9 ? <Dot x={x(24.855)} y={90} passed={false} size={18} fresh={rise(now, cues["and finds"] + 0.6)} /> : null}
          <text x={x(0) - 17} y={156} fontSize={32} fontWeight={600} fill={C.good}>your machine, today</text>
          <text x={x(12)} y={156} fontSize={32} fill={C.time} textAnchor="middle" opacity={rise(now, cues["It takes"])}>copies of it, a day farther each time</text>
          <text x={1600} y={156} fontSize={32} fontWeight={600} fill={C.bad} textAnchor="end" opacity={found}>here it fails</text>
        </svg>
      </At>
    </>
  );
};

const Shown = ({title, children, run, way, until, every, closer, marks, bar = true, days = true}: {title: string; children?: ReactNode; run: typeof FIND; way: Way; until: number; every: number;
  closer?: boolean; marks?: {words: string; from: number}[]; bar?: boolean; days?: boolean}) => (
  <>
    <Head right={children}>{title}</Head>
    {bar ? <At y={134} style={{width: 1720}}><Original way={way} /></At> : null}
    <At y={bar ? 218 : 134} style={{width: 1720}}><Terminal run={run} way={way} height={days ? (bar ? 470 : 554) : 350} marks={marks} /></At>
    {days ? <At y={694}><Days run={run} way={way} until={until} every={every} closer={closer} /></At> : null}
  </>
);

// The recording is shown on from where the scene before has left it.
const CUT = 141;
const Find = ({cues, long}: Part) => (
  <Shown title="Take copies of it 26 days ahead" run={FIND} until={26 * 86400} every={2 * 86400}
    marks={[{words: "haproxy", from: cues["the machine"]}, {words: "--until 26d", from: cues["how far"]}, {words: '--ask "$visits"', from: cues["and a check"]}]}
    way={[[0, FIND.begins], [1.3, FIND.runs - 0.05], [cues["later forks"] - 0.3, FIND.runs], [cues["later forks"] + 2.5, 21.4], [long, CUT]]}>
    the check: three visits in a row
  </Shown>
);
const Fail = ({cues, long}: Part) => (
  <Shown title="Then go nearer to where it fails" run={FIND} until={26 * 86400} every={2 * 86400} closer
    way={[[0, CUT], [cues.fails - 0.2, 143.6], [cues["goes back"], 146], [cues["twice more"], 221.5], [cues["Three out"], 236.3], [cues["Three out"] + 0.3, FIND.ends], [long, FIND.ends + 3]]}>
    the check: three visits in a row
  </Shown>
);

const Why = ({cues}: Part) => {
  const now = useSeconds();
  const over = now >= cues.overflows;
  const count = Math.min(FULL, FULL - Math.max(0, Math.round((cues.overflows - now) * 40)));
  const bits = count.toString(2).padStart(32, "0");
  return (
    <>
      <Head right="as HAProxy reads the age of its session rate">A signed 32-bit number of milliseconds</Head>
      <At y={210} style={{width: 1720, textAlign: "center"}}>
        <div style={{display: "flex", gap: 8, justifyContent: "center"}}>
          {[...bits].map((bit, i) => (
            <div key={i} style={{width: 44, height: 70, marginLeft: i % 8 === 0 && i ? 14 : 0, lineHeight: "66px", borderRadius: 8, fontFamily: MONO, fontWeight: 600, fontSize: 40,
              border: `2px solid ${i === 0 ? (over ? C.bad : C.time) : C.edge}`, background: i === 0 && over ? C.badBox : C.bar, color: i === 0 ? (over ? C.bad : C.time) : bit === "1" ? C.text : C.dim}}>{bit}</div>
          ))}
        </div>
        <div style={{display: "flex", width: 1660, margin: "10px auto 0", fontSize: 27, color: over ? C.bad : C.time}}>the sign</div>
        <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 150, marginTop: 44, color: over ? C.bad : C.text, letterSpacing: -4}}>{(over ? count - 2 * FULL : count).toLocaleString("en-US").replace("-", "−")}</div>
        <Come at={cues["two to"]} style={{fontSize: 48, marginTop: 44}}>
          <Mono style={{color: C.time, fontWeight: 600}}>2<sup style={{fontSize: 30}}>31</sup> ms = 24 days 20 h 31 min 23.6 s</Mono>
        </Come>
        <Come at={cues.overflows + 0.5} style={{fontSize: 38, marginTop: 30, color: C.dim}}>An old count looks new again, and nobody is let in.</Come>
      </At>
    </>
  );
};

const WORK = [[0, 66], [420, 44], [760, 70], [1190, 50], [1560, 60]];
const How = ({cues}: Part) => {
  const now = useSeconds();
  const held = rise(now, cues.holds - 0.1);
  const moved = rise(now, cues["moves every"], 1.6);
  const go = rise(now, cues["lets go"], 0.5);
  // All waits close, one behind the other, while the clocks are moved.
  const gap = (i: number) => 1 - rise(now, cues["moves every"] + i * 0.28, 0.9) * 0.93;
  let at = 40;
  const blocks = WORK.map(([from, wide], i) => {
    const x = at;
    const wait = i < WORK.length - 1 ? WORK[i + 1][0] - from - wide : 0;
    at += wide + wait * gap(i);
    return {x, wide, wait: wait * gap(i), whole: wait};
  });
  const steps = [
    {name: "Hold", text: "the processor, 0.07 ms (median)", from: cues.holds - 0.1, on: held},
    {name: "Move", text: "TSC, timers and KVM's clock", from: cues["moves every"], on: moved},
    {name: "Let go", text: "the timer is due: the guest wakes", from: cues["lets go"], on: go},
  ];
  return (
    <>
      <Head right="patched virtax-vmm">The same work, without the waiting</Head>
      <At y={170}>
        <svg width={1720} height={230} style={{overflow: "visible"}}>
          <text x={40} y={30} fontSize={30} fill={C.dim}>an idle machine</text>
          <line x1={0} x2={1720} y1={120} y2={120} stroke={C.edge} strokeWidth={4} />
          {blocks.map(({x, wide, wait, whole}, i) => (
            <g key={i}>
              {whole ? <rect x={x + wide + 6} y={98} width={Math.max(0, wait - 12)} height={44} rx={6} fill={C.time} opacity={0.24 + 0.3 * rise(now, cues["An idle"])} /> : null}
              {whole && wait > 150 ? <text x={x + wide + wait / 2} y={129} fontSize={27} fill={C.time} textAnchor="middle" opacity={rise(now, cues["An idle"]) * gap(i)}>waits</text> : null}
              <rect x={x} y={76} width={wide} height={88} rx={8} fill={C.good} />
              <text x={x + wide / 2} y={204} fontSize={25} fill={C.dim} textAnchor="middle" fontFamily={MONO} opacity={1 - moved * 0.99}>timer</text>
            </g>
          ))}
          <rect x={at + 24} y={96} width={430} height={48} fill={C.back} opacity={rise(now, cues["moves every"] + 2)} />
          <text x={at + 40} y={132} fontSize={36} fontWeight={600} fill={C.good} opacity={rise(now, cues["moves every"] + 2)}>a day in 2 to 5 seconds</text>
          <text x={at + 40} y={204} fontSize={27} fill={C.dim} opacity={rise(now, cues["moves every"] + 2.4)}>in steps of 400 s, timers on the way late; the last two hours go from timer to timer</text>
        </svg>
      </At>
      <At y={450} style={{width: 1720, display: "flex", gap: 36}}>
        {steps.map(({name, text, on}, i) => (
          <div key={name} style={{flex: 1, height: 170, borderRadius: 16, padding: "26px 34px", border: `3px solid ${on ? C.time : C.edge}`, background: on ? C.timeBox : C.bar, opacity: 0.35 + 0.65 * on}}>
            <div style={{fontSize: 50, fontWeight: 600, color: on ? C.time : C.dim}}>{i + 1}  {name}</div>
            <div style={{fontSize: 32, marginTop: 12, color: C.text}}>{text}</div>
          </div>
        ))}
      </At>
      <At y={700} style={{width: 1720, display: "flex", gap: 36, justifyContent: "center"}}>
        {[["KVM", "K V M"], ["guest kernel", "the guest"], ["your service", "the service"]].map(([word, cue]) => (
          <Come key={word} at={cues[cue]} style={{border: `2px solid ${C.good}`, background: C.goodBox, borderRadius: 14, padding: "18px 40px", fontSize: 38}}>
            <span style={{color: C.good, fontWeight: 600}}>{word}</span> unchanged
          </Come>
        ))}
      </At>
    </>
  );
};

const Mend = ({cues, long}: Part) => {
  const now = useSeconds();
  const there = rise(now, cues.still + 0.35);
  const x = 1560;
  return (
    <>
      <Shown title="Would the proposed change help?" run={MENDED} until={26 * 86400} every={2 * 86400} bar={false} days={false}
        way={[[0, MENDED.begins], [1.2, MENDED.runs], [cues.still + 0.3, MENDED.ends - 0.02], [cues.still + 0.35, MENDED.ends], [long, MENDED.ends + 3]]}>
        a change from HAProxy's mailing list, December 2026
      </Shown>
      <At y={540}>
        <svg width={1720} height={320} style={{overflow: "visible"}}>
          {([["HAProxy 3.5.1", 70, false, 1], ["with the change", 210, true, there]] as const).map(([name, y, passed, come]) => (
            <g key={name}>
              <text x={0} y={y + 11} fontSize={34} fontWeight={600} fill={C.text}>{name}</text>
              <line x1={320} x2={1620} y1={y} y2={y} stroke={C.edge} strokeWidth={4} />
              <line x1={320} x2={320 + (x - 320) * (passed ? Math.min(1, Math.max(0, (now - 1.2) / (cues.still - 0.9))) : 1)} y1={y} y2={y} stroke={C.time} strokeWidth={6} />
              <Dot x={320} y={y} passed size={13} />
              <g opacity={come}>
                <Dot x={x} y={y} passed={passed} size={17} fresh={come} />
                <text x={x} y={y + 58} fontSize={32} fontWeight={600} fontFamily={MONO} fill={passed ? C.good : C.bad} textAnchor="middle">{passed ? "+25d passed" : "+25d FAILED"}</text>
              </g>
            </g>
          ))}
          <text x={320} y={128} fontSize={26} fill={C.dim} textAnchor="middle">now</text>
        </svg>
      </At>
    </>
  );
};

/** A page as a browser showed it, moved up slowly. */
const Page = ({file, address, left, from, to, long, scale = 1, wide = 1640, height = 780}: {file: string; address: string; left: number; from: number; to: number; long: number; scale?: number; wide?: number; height?: number}) => {
  const now = useSeconds();
  return (
    <div style={{width: wide, height, borderRadius: 14, overflow: "hidden", border: `2px solid ${C.edge}`, background: C.bar}}>
      <div style={{height: 54, display: "flex", alignItems: "center", gap: 10, padding: "0 22px", fontSize: 23, color: C.dim, fontFamily: MONO}}>
        {[C.bad, C.time, C.good].map((one) => <div key={one} style={{width: 13, height: 13, borderRadius: 7, background: one, opacity: 0.8}} />)}
        <span style={{marginLeft: 20, background: C.back, borderRadius: 8, padding: "5px 20px", flex: 1}}>{address}</span>
      </div>
      <div style={{height: height - 54, overflow: "hidden"}}>
        <Img src={staticFile(`pages/${file}.png`)} style={{width: 2160 * scale, maxWidth: "none", translate: `${-left * scale}px ${-scale * along(now, [[0, from], [0.8, from], [long, to]])}px`}} />
      </div>
    </div>
  );
};

const Unit = ({cues, long}: Part) => {
  const now = useSeconds();
  const turn = cues["We found"] - 0.25;
  return now < turn ? (
    <Shown bar={false} title="FreeUnit 1.37.3: spare 0, idle_timeout of a week" run={UNIT} until={45 * 86400} every={5 * 86400} closer
      way={[[0, UNIT.begins], [1.4, UNIT.runs], [cues["it stops"] - 0.4, 386.6], [turn - 1.8, 483.2], [turn - 1.7, UNIT.ends], [long, UNIT.ends + 3]]}>
      the check: three requests in a row
    </Shown>
  ) : (
    <Sequence from={Math.round(turn * FPS)} layout="none">
      <Come at={0} style={{position: "absolute", left: 140, top: 90}}>
        <Page file="issue" address="github.com/freeunitorg/freeunit/issues/1220" left={90} from={235} to={560} long={long - turn} height={800} scale={1.08} />
      </Come>
    </Sequence>
  );
};

const Proof = ({cues, long}: Part) => {
  const now = useSeconds();
  const count = cues["In the"] - 0.3;
  const pages = cues["The rounds are"] - 0.25;
  if (now < count) {
    return (
      <>
        <Head right="four faults planted in the skipping itself">Break it, and see whether the checks notice</Head>
        <At y={160} style={{width: 1720}}>
          <Terminal run={FAULTS} height={640} way={[[0, FAULTS.runs], [0.4, 511.3], [0.9, 516.1], [1.5, 531.4], [count, FAULTS.ends]]} />
        </At>
      </>
    );
  }
  if (now < pages) {
    const all = Math.round(605 * rise(now, cues["six hundred"] - 0.6, 1.5));
    const noticed = Math.round(605 * rise(now, cues["And each"], 1.4));
    return (
      <>
        <Head right="29 kinds, in the 260 rounds judged by today's limits">Planted, and noticed</Head>
        <At y={190} style={{width: 1720, display: "flex", justifyContent: "center", gap: 110, fontFamily: MONO, fontWeight: 700}}>
          {([[all, "faults planted", C.bad], [noticed, "noticed", C.good]] as const).map(([value, word, colour]) => (
            <div key={word} style={{textAlign: "center", width: 620, opacity: word === "noticed" ? rise(now, cues["And each"] - 0.1, 0.3) : 1}}>
              <div style={{fontSize: 260, lineHeight: "270px", letterSpacing: -10, color: colour}}>{value}</div>
              <div style={{fontFamily: SANS, fontWeight: 400, fontSize: 46, color: C.text}}>{word}</div>
            </div>
          ))}
        </At>
        <At y={842} style={{width: 1720, textAlign: "center", fontSize: 28, color: C.dim}}>
          151 earlier rounds are set aside, as the limits have changed since. results/README.md says which failed, and why.
        </At>
        <At y={590} style={{width: 1720}}>
          <div style={{display: "flex", flexWrap: "wrap", gap: 5, width: 1655, margin: "0 auto"}}>
            {Array.from({length: 605}, (_, i) => (
              <div key={i} style={{width: 14.8, height: 26, borderRadius: 4, background: i < noticed ? C.good : i < all ? C.bad : C.bar}} />
            ))}
          </div>
        </At>
      </>
    );
  }
  return (
    <Sequence from={Math.round(pages * FPS)} layout="none">
      <Come at={0} style={{position: "absolute", left: 100, top: 80}}>
        <Page file="results" address="github.com/duongnq2798/later/blob/main/results/README.md" left={510} from={290} to={620} long={3} />
      </Come>
      <Come at={1.9} up={60} style={{position: "absolute", left: 180, top: 130}}>
        <Page file="failed" address="github.com/duongnq2798/later/blob/main/results/README.md" left={530} from={300} to={330} long={long - pages} height={740} />
      </Come>
    </Sequence>
  );
};

const End = ({cues}: Part) => {
  const now = useSeconds();
  const lift = rise(now, cues["later. See"] - 0.5, 0.6);
  return (
    <>
      <At x={200} y={260 - 180 * lift} style={{width: 1520}}>
        <div style={{background: C.bar, border: `2px solid ${C.edge}`, borderRadius: 16, padding: "28px 42px", fontFamily: MONO, fontSize: 36, lineHeight: "56px", whiteSpace: "pre"}}>
          <div><span style={{color: C.dim}}>$ </span>git clone https://github.com/duongnq2798/later && cd later</div>
          <div><span style={{color: C.dim}}>$ </span><span style={{color: C.time, fontWeight: 600}}>./try</span><span style={{color: C.dim, fontSize: 29}}>            # a test server with virtax</span></div>
          <div><span style={{color: C.dim}}>$ </span><span style={{color: C.time, fontWeight: 600}}>./try --install</span><span style={{color: C.dim, fontSize: 29}}>  # or an empty Ubuntu 26.04: a minute more</span></div>
          <Come at={cues["It takes"]} up={0} style={{fontSize: 27, lineHeight: "42px", marginTop: 16, color: C.dim, whiteSpace: "normal"}}>
            It looks weeks ahead with an old Node.js, whose timers are known to stop:
            <br /><span style={{color: C.bad}}>Node 10.8.0 is well an hour ahead, and not 24d21h12m ahead: its timer stopped after 2147483 s, which is 2^31 ms. That is a real fault of this version.</span>
            <br /><span style={{color: C.good}}>Node 10.9.0, where it was mended, is well at both.</span>
          </Come>
        </div>
      </At>
      <At x={200} y={576} style={{width: 1520, display: "flex", alignItems: "center", gap: 70}}>
        <Come at={cues["later. See"] - 0.1} style={{fontFamily: MONO, fontWeight: 700, fontSize: 180, lineHeight: "200px", letterSpacing: -7}}>later</Come>
        <Come at={cues.See} style={{fontSize: 56, lineHeight: "72px"}}>See next month's<br />failure today.</Come>
      </At>
      <At x={200} y={820} style={{width: 1520, fontSize: 32, color: C.dim}}>
        <Come at={cues.See + 0.8}>github.com/duongnq2798/later<br />Made for the virtax holiday hackathon. virtax is boxd's.</Come>
      </At>
    </>
  );
};

const SCENES: Record<string, (part: Part) => ReactNode> = {open: Open, name: Name, find: Find, fail: Fail, why: Why, how: How, mend: Mend, unit: Unit, proof: Proof, end: End};
