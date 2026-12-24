# The film of `later`

What stands on the terminal in it is a recording ([film/record](../record) made it on a GitHub runner, with virtax). It is
played again here, faster where the film says so. The voice and the music are made by ElevenLabs, from the words in
`voice/voice.json`.

```
npm install
python prepare.py RECORDING     # after a new recording or voice: writes src/data.json and public/
npx remotion studio             # look at it
npx remotion render Film out/later.mp4
```

`cut.yml` renders it at GitHub on each push that changes something here. The fonts are IBM Plex, under the SIL Open Font
License. Remotion has a license of its own, which is free for individuals and small companies.

## The launch film

`Launch` is a second, shorter film (46 s, 60 pictures a second), in `src/launch`. A machine is a slab on open ground, and a
sun goes round it: `world.ts` draws both by one shader, `camera.ts` says what stands where at each second, and `Launch.tsx`
has the words. The terminal in it is the same recording as in `Film`, and each figure comes from it or from `results/`.
`sound.py` cuts the music (`voice/launch.mp3`, by Eleven Music) to the scenes and makes the small sounds.
`.github/workflows/launch.yml` renders it.
