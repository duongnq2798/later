import rawTake from "./take.json";
import rawCut from "./cut.json";

export type PaneName = "main" | "second" | "machines" | "asked";
type Shot = [number, number[], [number, number]];
type Pane = {columns: number; rows: number; shots: Shot[]};
const take = rawTake as unknown as {lines: string[]; panes: Record<PaneName, Pane>};
export const panes = take.panes;

/** One note that points at words: `find` is looked for in the pane's lines as they stand. */
export type Note = {from: number; to: number; pane: PaneName; find: string; text: string; place: "right" | "below" | "above" | "left"; last?: boolean; group?: number; far?: number; shift?: number};
export type Scene = {
  name: string; at: number; long: number; voice: number; heard: boolean; after?: number;
  says: {text: string; from: number; to: number}[];
  /** Seconds of the scene, and the seconds of the take that are shown then. */
  way: [number, number][];
  notes: Note[];
  /** From a second on, how near and at which spot of the window. */
  look?: [number, number, number, number][];
};
export const cut = rawCut as unknown as {long: number; scenes: Scene[]};

/** What stood in a pane at a second of the take. */
export const standing = (name: PaneName, at: number) => {
  const {shots} = panes[name];
  let low = 0;
  let high = shots.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (shots[middle][0] <= at) low = middle;
    else high = middle - 1;
  }
  const [t, lines, cursor] = shots[low];
  return t <= at ? {lines: lines.map((one) => take.lines[one]), cursor} : {lines: [], cursor: [0, 0] as [number, number]};
};
