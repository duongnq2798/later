import {C, MONO, along, rise, useSeconds} from "./look";
import {span, spoken, type Look, type Run} from "./data";
import {useRecorded, type Way} from "./Terminal";

const DAY = 86400;
const WIDE = 1720;
const LEFT = 30;

/** The days that lie ahead, and in which of them a copy has been asked. With
 * closer it goes nearer to where the check begins to fail, look after look. */
export const Days = ({run, way, until, closer = false, every}: {run: Run; way: Way; until: number; closer?: boolean; every: number}) => {
  const {at} = useRecorded(way);
  const now = useSeconds();
  // What is known after each look: where it passed last, and failed first.
  const views: {t: number; from: number; to: number}[] = [{t: -1, from: 0, to: until}];
  let good = 0;
  let ill = Infinity;
  for (const look of run.looks) {
    if (look.passed) good = Math.max(good, look.at < ill ? look.at : good);
    else ill = Math.min(ill, look.at);
    if (closer && ill < Infinity) {
      const wide = Math.max(ill - good, 4);
      views.push({t: look.t, from: Math.max(0, good - wide * 0.35), to: ill + wide * 0.35});
    }
  }
  // In the end the two times that the verdict names stand here, and no others.
  const said = closer ? run.lines.map((one) => one.text.match(/^The check begins to fail between \+(\S+) and \+([^\s,]+)/)).find(Boolean) : null;
  const ends: Look[] = said ? [{t: run.ends, at: span(said[1]), passed: true}, {t: run.ends, at: span(said[2]), passed: false}] : [];
  if (said) views.push({t: run.ends, from: ends[0].at - 2, to: ends[1].at + 2});
  const sure = said && at >= run.ends;
  // The recording goes faster than the film: how long half a second is in it.
  const speed = Math.max(1, (along(now + 0.05, way) - along(now - 0.05, way)) / 0.1);
  const n = views.findLastIndex((one) => one.t <= at);
  const before = views[Math.max(0, n - 1)];
  const view = views[Math.max(0, n)];
  const part = n > 0 ? Math.min(1, (at - view.t) / (0.45 * speed)) : 1;
  const soft = 1 - (1 - part) ** 3;
  const mix = (a: number, b: number) => a + (b - a) * soft;
  const from = mix(before.from, view.from);
  const to = mix(before.to, view.to);
  const x = (when: number) => LEFT + ((when - from) / (to - from)) * (WIDE - 2 * LEFT);
  const seen = sure ? ends : run.looks.filter((one) => one.t <= at);
  const near = sure ? ends : [seen.filter((one) => one.passed).sort((a, b) => b.at - a.at).find((one) => one.at < Math.min(...seen.filter((two) => !two.passed).map((two) => two.at), Infinity)),
    seen.filter((one) => !one.passed).sort((a, b) => a.at - b.at)[0]];
  const far = to - from > 3 * DAY;
  const step = [1, 2, 5, 10, 60, 300, 900, 3600, 6 * 3600, DAY, every, 5 * DAY].find((one) => (to - from) / one < (to - from < 60 ? 5 : 9)) ?? 5 * DAY;
  const ticks = [];
  for (let one = Math.ceil(from / step) * step; one <= to; one += step) ticks.push(one);
  return (
    <svg width={WIDE} height={190} style={{overflow: "visible", fontFamily: MONO}}>
      <line x1={0} x2={WIDE} y1={70} y2={70} stroke={C.edge} strokeWidth={4} />
      {ticks.map((one) => (
        <g key={one}>
          <line x1={x(one)} x2={x(one)} y1={60} y2={80} stroke={C.edge} strokeWidth={3} />
          <text x={x(one)} opacity={from && (x(one) < 110 || x(one) > WIDE - 110) ? 0 : 1} y={174} fontSize={22} fill={C.dim} textAnchor="middle">{one ? `+${spoken(one, step < 60)}` : "now"}</text>
        </g>
      ))}
      {near[0] && near[1] ? <rect x={x(near[0].at)} y={58} width={Math.max(0, x(near[1].at) - x(near[0].at))} height={24} fill={C.time} opacity={0.35} /> : null}
      {seen.map((one, i) => {
        const where = x(one.at);
        if (where < -20 || where > WIDE + 20) return null;
        return <Dot key={i} x={where} passed={one.passed} fresh={Math.min(1, (at - one.t) / (0.3 * speed))} />;
      })}
      {near.map((one, i) => one && x(one.at) > -20 && x(one.at) < WIDE + 20 ? (
        <text key={i} x={Math.min(WIDE - 10, Math.max(10, x(one.at)))} y={124} fontSize={28} fontWeight={600} fill={one.passed ? C.good : C.bad}
          textAnchor={near[1] ? (i ? (x(one.at) > WIDE - 260 ? "end" : "start") : "end") : x(one.at) < 160 ? "start" : "middle"}>
          {`+${spoken(one.at, !far)} ${one.passed ? "passed" : "FAILED"}`}
        </text>
      ) : null)}
      {n < 0 ? rise(now, 0) : null}
    </svg>
  );
};

export const Dot = ({x, y = 70, passed, fresh = 1, size = 13}: {x: number; y?: number; passed: boolean; fresh?: number; size?: number}) => {
  const r = size * (0.4 + 0.6 * fresh) * (passed ? 1 : 1.35);
  return (
    <g>
      <circle cx={x} cy={y} r={r + 14 * (1 - fresh)} fill={passed ? C.good : C.bad} opacity={0.35 * (1 - fresh)} />
      <circle cx={x} cy={y} r={r} fill={passed ? C.good : C.bad} stroke={C.back} strokeWidth={4} />
      {passed ? null : <path d={`M${x - 5} ${y - 5}L${x + 5} ${y + 5}M${x + 5} ${y - 5}L${x - 5} ${y + 5}`} stroke={C.back} strokeWidth={3.5} strokeLinecap="round" />}
    </g>
  );
};
export type {Look};
