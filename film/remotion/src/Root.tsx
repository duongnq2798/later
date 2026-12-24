import {Composition} from "remotion";
import {Film} from "./Film";
import {data, FPS} from "./data";

export const Root = () => (
  <Composition id="Film" component={Film} durationInFrames={Math.round(data.long * FPS)} fps={FPS} width={1920} height={1080} />
);
