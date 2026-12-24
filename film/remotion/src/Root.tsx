import {Composition} from "remotion";
import {Film} from "./Film";
import {data, FPS} from "./data";
import {T} from "./launch/camera";
import {Launch} from "./launch/Launch";

export const Root = () => (
  <>
    <Composition id="Film" component={Film} durationInFrames={Math.round(data.long * FPS)} fps={FPS} width={1920} height={1080} />
    <Composition id="Launch" component={Launch} durationInFrames={Math.round(T.over * 60)} fps={60} width={1920} height={1080} />
  </>
);
