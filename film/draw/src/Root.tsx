import {Composition} from "remotion";
import {Demo} from "./Demo";
import {cut} from "./data";
import {FPS} from "./look";

export const Root = () => <Composition id="Demo" component={Demo} width={1920} height={1080} fps={FPS} durationInFrames={Math.ceil(cut.long * FPS)} />;
