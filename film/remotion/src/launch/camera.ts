import {SPACE, type World} from "./world";
import {BOTH, IN, go} from "./words";

/** When what begins, in seconds: on the beats of the music. */
export const T = {
  visitors: 1.5, alone: 4.4, dead: 8.5, wait: 12.5, unless: 14.55, name: 16.5, copies: 18.5, run: 20.5, failed: 26.5,
  closer: 27.5, serves: 31.5, found: 34.5, same: 38.5, end: 42.5, over: 46.5,
};
/** 24 days, 20 hours and 31 minutes, on which HAProxy stops. */
export const FAILS = 24 + 20 / 24 + 31 / 1440;
export const COPIES = 26;

type Place = {eye: [number, number, number]; at: [number, number, number]; fov: number};
const mix = (a: Place, b: Place, x: number): Place => ({
  eye: a.eye.map((one, i) => one + (b.eye[i] - one) * x) as Place["eye"],
  at: a.at.map((one, i) => one + (b.at[i] - one) * x) as Place["at"],
  fov: a.fov + (b.fov - a.fov) * x,
});
const rad = (degrees: number) => (degrees * Math.PI) / 180;
const place = (eye: Place["eye"], at: Place["at"], fov: number): Place => ({eye, at, fov: rad(fov)});

const OK: [number, number, number] = [0.45, 1, 0.38];
const BAD: [number, number, number] = [1, 0.13, 0.06];
const OURS: [number, number, number] = [1, 0.62, 0.1];
const times = (one: [number, number, number], by: number) => one.map((x) => x * by) as [number, number, number];

/** The days that have gone by while nobody came. */
export const alone = (now: number) => FAILS * go(now, T.alone, T.dead, 0, 1, (x) => x ** 2.6);

/** How bright the picture is behind the words while nobody comes, from 0 to 1. */
export const bright = (now: number) => {
  const {day, swept, whole} = world(now);
  if (whole > 0.6) return 1;
  const hours = Array.from({length: 12}, (_, i) => Math.sin((day - (swept * i) / 12 - 0.25) * 2 * Math.PI));
  return hours.reduce((all, high) => all + Math.min(1, Math.max(0, (high + 0.1) / 0.3)), 0) / 12;
};

/** How many days go by in a second, and what part of them is one light. */
const pace = (now: number) => Math.max(0, (alone(now + 0.02) - alone(now - 0.02)) / 0.04);
const oneLight = (now: number) => go(pace(now), 0.25, 1, 0, 1, (x) => x * x * (3 - 2 * x));
/** The shadow goes with the hour, but for its haste: two and a half rounds a second can be
 * followed, and fifteen cannot. */
const START = 0.34;
const rounds = (now: number) => Math.min(pace(now), 1.4 + Math.max(0, now - 5.4) * 0.45);
const hands = (() => {
  const all = [START];
  for (let i = 0; i < (T.dead - T.alone) * 240; i++) all.push(all[i] + rounds(T.alone + i / 240) / 240);
  return all;
})();
const hand = (now: number) => hands[Math.min(hands.length - 1, Math.max(0, Math.round((now - T.alone) * 240)))];

export const world = (now: number): World => {
  let whole = 0;
  let where = place([0, 1, 6], [0, 0.8, 0], 30);
  let day = 0.33;
  let swept = 0;
  let spread = 0;
  let count = 1;
  let up = [1];
  let lamp = [OK];
  let light = 1;
  let names = ["haproxy"];
  if (now < T.dead) {
    const slow = go(now, 0, T.alone + 0.8, 0, 1, (x) => x);
    const near = mix(place([-0.9, 0.62, 4.3], [-1.02, 0.86, 0], 34), place([-0.25, 0.72, 4.7], [-1.0, 0.88, 0], 34), slow);
    const far = place([1.5, 3.4, 8.2], [0, 0.62, 0.35], 32);
    where = mix(near, far, go(now, T.alone - 0.4, T.dead + 0.9, 0, 1, (x) => x * x * (3 - 2 * x)));
    // The hour is a quarter past eight in the morning.
    day = START + go(now, 0, T.alone, -0.035, 0, (x) => x) + alone(now);
    // Days that go by faster than one a second are not shown one by one:
    // that would flash. The light stays as it is then, and the shadow turns.
    whole = oneLight(now);
    swept = (pace(now) / 60) * (1 - whole);
    if (swept < 0.0021) swept = 0;
    light = go(now, 0, 0.9, 0, 1) * go(now, T.dead - 0.9, T.dead, 1, 0.8);
    const visits = [0, 1, 2].map((i) => Math.max(0, 1 - Math.abs(now - (T.visitors + 0.12 + i * 0.5)) * 5));
    lamp = [times(OK, 0.75 + 1.4 * Math.max(...visits))];
  } else if (now < T.wait) {
    const x = go(now, T.dead, T.wait + 0.3, 0, 1, (y) => 1 - (1 - y) ** 2.2);
    where = mix(place([0.72, 1.32, 2.5], [0.74, 1.12, 0], 34), place([1.25, 1.02, 4.5], [0.97, 0.90, 0], 34), x);
    day = 0.09;
    lamp = [times(BAD, 1.5 + 2.6 * Math.exp(-(now - T.dead) * 2.2) + 0.25 * Math.sin((now - T.dead) * 6))];
    light = 0.9 + 1.2 * Math.exp(-(now - T.dead) * 7);
  } else if (now < T.name) {
    where = mix(place([1.25, 1.02, 4.5], [0.97, 0.90, 0], 34), place([0.62, 1.1, 6.0], [0, 0.95, 0], 34), go(now, T.wait, T.name, 0, 1, (x) => x));
    day = 0.09;
    lamp = [times(BAD, 1.4)];
    light = go(now, T.wait, T.wait + 0.8, 0.9, 0.42) * go(now, T.name - 0.5, T.name, 1, 0, IN);
  } else if (now < T.serves) {
    count = COPIES;
    spread = 0.036;
    day = 0.285 + (now - T.name) * 0.006;
    up = Array.from({length: COPIES}, (_, i) => (i ? go(now, T.name + 0.02 + i * 0.075, T.name + 0.75 + i * 0.075) : 1));
    const ran = go(now, T.run + 1.55, T.failed, 0, 25, (x) => x);
    lamp = Array.from({length: COPIES}, (_, i) => (i === 0 ? OK : i > 24 && now > T.failed ? times(BAD, 2) : i <= ran ? times(OK, 0.9) : times(OURS, 0.9)));
    const start = place([-3.4, 1.15, 5.8], [2.6, 1.85, 0], 34);
    const high = place([-4.6, 3.3, 9.2], [15.5, 1.75, -1.2], 34);
    where = mix(start, high, go(now, T.name, T.copies + 0.9, 0, 1, (x) => 1 - (1 - x) ** 2.6));
    where = mix(where, place([24, 3.0, 9.6], [44, 0.6, -1], 34), go(now, T.copies + 0.6, T.failed + 1, 0, 1, (x) => x * x * (3 - 2 * x)));
    light = go(now, T.name, T.name + 0.5, 2.1, 1);
    names = up.map((_, i) => (i ? `+${i}d` : "haproxy"));
    if (now > T.closer) where = mix(where, place([SPACE * 25 + 0.2, 1.3, 5], [SPACE * 25, 1.1, 0], 34), go(now, T.closer, T.closer + 2, 0, 1, BOTH));
  } else if (now < T.found) {
    const x = go(now, T.serves, T.found, 0, 1, (y) => y);
    where = mix(place([1.3, 0.62, 4.0], [1.05, 0.86, 0], 34), place([0.55, 0.74, 4.5], [1.0, 0.88, 0], 34), x);
    day = 0.40 + x * 0.03;
    light = go(now, T.serves, T.serves + 0.35, 1.7, 1);
    lamp = [times(OK, 1.1 + 0.7 * Math.max(0, Math.cos((now - T.serves) * Math.PI * 4)) ** 6)];
  } else if (now < T.same) {
    count = 2;
    const each = (T.same - T.found) / 2;
    const n = Math.min(1, Math.floor((now - T.found) / each));
    const part = (now - T.found) / each - n;
    day = 0.752;
    spread = 0.004;
    names = ["freeunit", "vault"];
    // The one before goes down with its lamp on, before the camera leaves it.
    up = [n ? 0 : 1 - go(part, 0.85, 1, 0, 1, IN), n ? go(part, 0.02, 0.4) : 0];
    lamp = [BAD, OURS].map((one, i) => times(one as [number, number, number], i === n ? 1.9 : 0));
    const to = (i: number) => place([i * SPACE - 0.95 + 0.0, 0.7, 4.5], [i * SPACE - 1.15, 0.9, 0], 34);
    const near = (one: Place, x: number): Place => ({...one, eye: [one.eye[0] + x * 0.10, one.eye[1], one.eye[2] - x * 0.12]});
    where = to(n);
    if (n) where = mix(near(to(0), 1), to(1), go(part, 0, 0.36, 0, 1, BOTH));
    where = near(where, part);
  } else if (now < T.end) {
    const x = go(now, T.same, T.end, 0, 1, (y) => y);
    where = mix(place([-1.75, 7.2, 1.5], [-1.75, 0, 0.35], 34), place([-1.45, 5.9, 3.6], [-1.5, 0.2, 0.3], 34), x);
    // From the morning to the evening of one day, as on a sundial.
    day = 0.285 + 0.43 * x;
    light = go(now, T.same, T.same + 0.3, 1.5, 1);
    lamp = [times(OK, 1.2)];
  } else {
    const x = go(now, T.end, T.over, 0, 1, (y) => 1 - (1 - y) ** 2);
    where = mix(place([-0.6, 0.85, 8.6], [0, 1.75, 0], 34), place([0.1, 0.95, 9.6], [0, 1.88, 0], 34), x);
    day = 0.222 + 0.018 * x;
    lamp = [times(OK, 1)];
    light = go(now, T.over - 0.9, T.over - 0.1, 1, 0, (y) => y);
  }
  return {day, swept, whole, hand: hand(now), turned: rounds(now) / 75, spread, eye: where.eye, at: where.at, fov: where.fov, count, up, lamp, light, names};
};
