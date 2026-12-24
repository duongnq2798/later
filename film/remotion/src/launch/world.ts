// The one place of the launch film: a slab that stands for a machine, on open
// ground, and a sun that goes round it. A day of the machine is a day here. It
// is drawn by one shader, so that a moment of the film is always the same.

export const MOST = 32;
export const SPACE = 2.6;

export type World = {
  /** Days since the first morning. Its fraction is the hour. */
  day: number;
  /** How many days go by while one picture is taken. */
  swept: number;
  /** From 0 to 1: the light is that of a whole day, and only the shadow turns. */
  whole: number;
  /** How far that shadow has turned, in rounds, and how far in one picture. */
  hand: number;
  turned: number;
  /** By how much of a day each next slab is ahead of the one before it. */
  spread: number;
  eye: [number, number, number];
  at: [number, number, number];
  fov: number;
  count: number;
  /** How far each slab has come out of the ground, and the colour of its light. */
  up: number[];
  lamp: [number, number, number][];
  /** 1 is as the sun gives it. */
  light: number;
  /** What is written on the front of each. */
  names: string[];
};

const VERTEX = `#version 300 es
in vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }`;

const FRAGMENT = `#version 300 es
precision highp float;
out vec4 colour;
uniform vec2 size;
uniform float whole, hand, turned;
uniform float day, swept, spread, fov, light, seed;
uniform vec3 eye, aim;
uniform int count, fine;
uniform sampler2D names;
uniform float up[${MOST}];
uniform vec3 lamp[${MOST}];
const float S = ${SPACE.toFixed(2)};
const vec3 HALF = vec3(.5, .78, .15);
const float R = .035;
const float TAU = 6.2831853;

float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }

int cell(float x) { return clamp(int(floor(x / S + .5)), 0, count - 1); }

float map(vec3 p) {
  int i = cell(p.x);
  float x = p.x - float(i) * S;
  vec3 q = abs(vec3(x, p.y - HALF.y - (up[i] - 1.) * 2.0, p.z)) - HALF + R;
  float d = length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - R;
  // What stands in the next cell may be nearer than what stands in this one.
  if (count > 1) d = min(d, max(S * .5 - abs(x), 0.) + S * .5 - HALF.x);
  return d;
}

vec3 normal(vec3 p) {
  vec2 e = vec2(.0012, -.0012);
  return normalize(e.xyy * map(p + e.xyy) + e.yyx * map(p + e.yyx) + e.yxy * map(p + e.yxy) + e.xxx * map(p + e.xxx));
}

// Where a ray goes through the room that the slabs take up.
vec2 room(vec3 o, vec3 d) {
  vec3 lo = vec3(-.52, 0., -.17), hi = vec3(float(count - 1) * S + .52, 1.58, .17);
  vec3 a = (lo - o) / d, b = (hi - o) / d, n = min(a, b), f = max(a, b);
  return vec2(max(max(n.x, n.y), max(n.z, 0.)), min(f.x, min(f.y, f.z)));
}

float shade(vec3 p, vec3 d) {
  // A sun with some width: the farther from the edge, the softer.
  vec3 lo = vec3(-1.3, 0., -.95), hi = vec3(float(count - 1) * S + 1.3, 2.3, .95);
  vec3 a = (lo - p) / d, b = (hi - p) / d, n = min(a, b), f = max(a, b);
  float t = max(max(n.x, n.y), max(n.z, .02)), end = min(f.x, min(f.y, f.z)), lit = 1.;
  if (end < t) return 1.;
  for (int i = 0; i < 40; i++) {
    float h = map(p + d * t);
    lit = min(lit, .5 + .5 * h / (.045 * t));
    if (lit < 0. || t > end) break;
    t += clamp(h * .8, .025, .5);
  }
  lit = clamp(lit, 0., 1.);
  return lit * lit * (3. - 2. * lit);
}

struct Sky { vec3 to; vec3 sun; vec3 air; vec3 far; };

Sky sky(float when) {
  float a = (fract(when) - .25) * TAU, high = sin(a);
  float shines = smoothstep(.0, .22, high), moon = smoothstep(.05, .35, -high);
  float dusk = exp(-high * high * 14.);
  vec3 to = normalize(vec3(cos(a), abs(high) * .92 + .10, -.52));
  vec3 sun = mix(vec3(1., .36, .10), vec3(1., .84, .62), smoothstep(.0, .6, high)) * shines * 3.1 + vec3(.20, .30, .55) * moon * .42;
  float lit = smoothstep(-.18, .30, high);
  vec3 air = mix(vec3(.030, .040, .075), vec3(.27, .31, .40), lit) + vec3(.17, .055, .02) * dusk;
  vec3 far = mix(vec3(.012, .016, .032), vec3(.80, .66, .47), lit) + vec3(.42, .10, .0) * dusk * (.35 + .65 * lit);
  return Sky(to, sun, air, far);
}

// The sky of an hour, or where days fly by, that of all hours at once.
Sky seen(float when, float part) {
  Sky s = sky(when);
  if (whole < .001) return s;
  vec3 sun = vec3(0.), air = vec3(0.), far = vec3(0.);
  for (int i = 0; i < 8; i++) { Sky one = sky((float(i) + .5) / 8.); sun += one.sun / 8.; air += one.air / 8.; far += one.far / 8.; }
  float a = (hand - turned * part - .25) * TAU;
  s.to = normalize(mix(s.to, normalize(vec3(cos(a), .40, -sin(a))), whole));
  s.sun = mix(s.sun, sun * 1.5, whole);
  s.air = mix(s.air, air, whole);
  s.far = mix(s.far, far, whole);
  return s;
}

float worldday(float x) { return day + clamp(x / S, 0., float(count - 1)) * spread; }

vec3 lamps(vec3 p, vec3 n) {
  vec3 all = vec3(0.);
  int i = cell(p.x);
  for (int k = max(0, i - 1); k <= min(count - 1, i + 1); k++) {
    vec3 to = vec3(float(k) * S - .34, 1.36 + (up[k] - 1.) * 2.0, HALF.z + .10) - p;
    float d2 = dot(to, to);
    all += lamp[k] * max(dot(n, to) / sqrt(d2), 0.) * step(.5, up[k]) / (1. + 5. * d2);
  }
  return all;
}

vec3 look(vec3 o, vec3 d, float noise) {
  vec2 in_ = room(o, d);
  float t = in_.x, hit = -1.;
  if (in_.y > in_.x) {
    for (int i = 0; i < 90; i++) {
      float h = map(o + d * t);
      if (h < .0006 * t + .0002) { hit = t; break; }
      t += h;
      if (t > in_.y + .05) break;
    }
  }
  float ground = d.y < -.0001 ? -o.y / d.y : 1e5;
  int subs = swept > .002 || whole > .001 ? 6 : 1;
  vec3 back = vec3(0.);
  for (int k = 0; k < subs; k++) back += seen(worldday(o.x + d.x * min(ground, 30.)) - swept * (float(k) + noise) / float(subs), 0.).far;
  back /= float(subs);
  back *= 1. - .30 * smoothstep(.0, .5, d.y);
  vec3 c;
  if (hit > 0. && hit < ground) {
    vec3 p = o + d * hit, n = normal(p), base = vec3(.030, .030, .034);
    int i = cell(p.x);
    vec3 q = vec3(p.x - float(i) * S, p.y - (up[i] - 1.) * 2.0, p.z);
    float glow = 0.;
    if (n.z > .9) {
      // What is on its front: a light, and below it the slits for the air.
      float r = length(q.xy - vec2(-.34, 1.36));
      glow = smoothstep(.030, .024, r) + .22 * exp(-r * 13.);
      float slit = smoothstep(.010, .006, abs(fract(q.y * 15.) - .5) / 15.) * step(abs(q.x), .36) * step(abs(q.y - .42), .234);
      base *= 1. - .85 * slit;
      if (abs(q.x) < .44 && q.y > .72 && q.y < 1.16) {
        vec2 in3 = vec2((q.x + .44) / .88, (1.16 - q.y) / .44);
        glow += .34 * texture(names, (in3 + vec2(float(i % 4), float(i / 4))) / vec2(4., 8.)).r;
      }
      float seam = smoothstep(.0045, .002, abs(q.y - 1.20)) * step(abs(q.x), .465);
      base *= 1. - .7 * seam;
    }
    c = vec3(0.);
    for (int k = 0; k < subs; k++) {
      Sky s = seen(worldday(p.x) - swept * (float(k) + noise) / float(subs), (float(k) + noise) / float(subs));
      float in2 = max(dot(n, s.to), 0.);
      if (in2 > 0.) in2 *= shade(p + n * .004, s.to);
      in2 *= 1. - .72 * whole;
      vec3 h = normalize(s.to - d);
      float edge = pow(1. - max(dot(n, -d), 0.), 5.);
      vec3 r = reflect(d, n);
      vec3 seen = mix(s.far * .55, s.far, smoothstep(-.3, .25, r.y));
      c += base * (s.sun * in2 + s.air * (.55 + .45 * n.y)) + s.sun * in2 * pow(max(dot(n, h), 0.), 42.) * .55 + seen * (.035 + .55 * edge) + s.air * .012;
    }
    c /= float(subs);
    c += lamp[i] * glow * 2.4 + lamps(p + n * .02, n) * .05;
  } else if (ground < 400.) {
    vec3 p = o + d * ground;
    float near = clamp(map(p + vec3(0., .06, 0.)) / .34, 0., 1.);
    float ao = .42 + .58 * near;
    // The slabs have a room of their own only where they are up.
    c = vec3(0.);
    for (int k = 0; k < subs; k++) {
      Sky s = seen(worldday(p.x) - swept * (float(k) + noise) / float(subs), (float(k) + noise) / float(subs));
      vec3 base = vec3(.60, .515, .405);
      c += base * (s.sun * s.to.y * .62 * shade(p + vec3(0., .003, 0.), s.to) + s.air * ao * .85) + s.far * .07;
    }
    c /= float(subs);
    c += lamps(p, vec3(0., 1., 0.)) * .62;
    // A little of the slab is seen again in the ground.
    vec3 rd = vec3(d.x, -d.y, d.z);
    vec2 two = room(p, rd);
    if (two.y > two.x && two.x < 3.) {
      float u = two.x;
      for (int i = 0; i < 24; i++) { float h = map(p + rd * u); if (h < .004) { c *= 1. - .30 * exp(-(p.y + rd.y * u) * 2.2); int m = cell(p.x + rd.x * u); break; } u += h; if (u > two.y) break; }
    }
    c = mix(back, c, exp(-pow(max(ground - 4., 0.) * .030, 1.45)));
  } else c = back;
  return c;
}

void main() {
  vec3 f = normalize(aim - eye), r = normalize(cross(f, vec3(0., 1., 0.))), u = cross(r, f);
  vec3 c = vec3(0.);
  float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715))) + seed * .61803);
  for (int i = 0; i < fine; i++) for (int j = 0; j < fine; j++) {
    vec2 at = gl_FragCoord.xy + (vec2(float(i), float(j)) + .5) / float(fine) - .5;
    vec2 s = (at - .5 * size) / size.y * 2. * tan(fov * .5);
    c += look(eye, normalize(f + s.x * r + s.y * u), n);
  }
  c *= light / float(fine * fine);
  vec2 v = gl_FragCoord.xy / size - .5;
  c *= 1. - .55 * dot(v, v);
  c = c * (2.51 * c + .03) / (c * (2.43 * c + .59) + .14);
  c = pow(clamp(c, 0., 1.), vec3(1. / 2.2));
  c += (hash(gl_FragCoord.xy + seed * 91.7) - .5) * .022;
  colour = vec4(c, 1.);
}`;

export type Drawer = (world: World, frame: number, fine: number) => void;

export const drawer = (canvas: HTMLCanvasElement): Drawer => {
  const gl = canvas.getContext("webgl2", {preserveDrawingBuffer: true, antialias: false, alpha: false});
  if (!gl) throw new Error("this browser has no WebGL 2");
  const program = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
    const shader = gl.createShader(kind)!;
    gl.shaderSource(shader, text);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) ?? "shader");
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program) ?? "link");
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(gl.getAttribLocation(program, "p"), 2, gl.FLOAT, false, 0, 0);
  const at = (name: string) => gl.getUniformLocation(program, name);
  const pixel = new Uint8Array(4);
  const paper = document.createElement("canvas");
  [paper.width, paper.height] = [4 * 512, 8 * 256];
  const pen = paper.getContext("2d")!;
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  let written = "";
  const write = (names: string[]) => {
    if (written === names.join()) return;
    written = names.join();
    pen.fillStyle = "#000";
    pen.fillRect(0, 0, paper.width, paper.height);
    pen.fillStyle = "#fff";
    pen.textBaseline = "alphabetic";
    names.forEach((name, i) => {
      pen.font = `600 ${name.length > 4 ? 84 : 190}px "Funnel Display"`;
      pen.fillText(name, (i % 4) * 512 + 26, Math.floor(i / 4) * 256 + 200);
    });
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, paper);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  };
  return (world, frame, fine) => {
    write(world.names);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(at("size"), canvas.width, canvas.height);
    for (const name of ["day", "swept", "whole", "hand", "turned", "spread", "fov", "light"] as const) gl.uniform1f(at(name), world[name]);
    gl.uniform1f(at("seed"), frame % 64);
    gl.uniform3f(at("eye"), ...world.eye);
    gl.uniform3f(at("aim"), ...world.at);
    gl.uniform1i(at("count"), world.count);
    gl.uniform1i(at("fine"), fine);
    gl.uniform1fv(at("up"), Float32Array.from({length: MOST}, (_, i) => world.up[i] ?? 0));
    gl.uniform3fv(at("lamp"), Float32Array.from({length: MOST * 3}, (_, i) => world.lamp[Math.floor(i / 3)]?.[i % 3] ?? 0));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    // It waits here until the picture is there, and not only asked for.
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
  };
};
