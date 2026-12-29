# Sound, Captions, and A/V Sync

Read this reference whenever producing a narrative, generated, web-to-video, or
social/short-form deliverable, whenever captions/subtitles are requested, or
whenever narration/voiceover drives timing.

## 1. Sound & Music (Required); Captions (Opt-In Only)

Treat **sound and music** as part of "done" for any narrative, generated,
web-to-video, or social/short-form deliverable (`local-edit` plain
trim/crop/convert with no narrative intent is exempt).

**Captions are opt-in, not a default.** Add subtitles only when the user asks or
when the delivery context explicitly requires them (for example, a sound-off
social feed where captions were requested). Adding unrequested burned-in
captions clutters the frame and risks double captions over existing on-screen
text.

Definition of done for a deliverable video:

1. **Sound** — audible audio track (`volumedetect` above silence floor). Never
   ship a silent deliverable.
2. **Music** — fitting royalty-free background-music bed mixed low (`~0.08–0.18`)
   and ducked under narration (unless explicitly waived by the user), with
   source/license recorded in package metadata.
3. **Captions (when requested)** — placed inside the platform `captionZone` and
   formatted as short sequential cues.

Auto-fill where possible; fail loudly otherwise:

- **Music**: source a royalty-free track and record provenance/license; do not
  run music-generation models inside this skill.
- **Voiceover**: use a user-supplied clip, an external TTS artifact available in
  the environment, or design around BGM + visuals when there is no speaker. Do
  not run TTS engines inside this skill.
- **Captions (when requested)**: author directly from the known script with
  `python3 {baseDir}/scripts/captions_from_script.py` (timed lines or text +
  duration -> `.srt`/`.ass`). Use external ASR only when transcribing external
  speech you did not write.
- Set `delivery.profile` (`social` / `narrative` / `raw`) in `render_manifest.json`
  and verify with `qa_video.py --profile ...`. Set `qa.expectCaptions: true` (or
  `--expect-captions`) only when captions were requested.

## 2. Caption Style (When Requested)

Make subtitles read like broadcast/social captions, never multi-line paragraphs:

- **One short phrase at a time**: 1 line on screen (2 max when unavoidable,
  never 3). Keep `captions_from_script.py`'s punctuation splitting rather than
  feeding multi-sentence blocks as one cue.
- **Bounded line width**: `--max-chars` counts CJK/full-width characters as 2
  (default `~12` CJK / `~24` Latin characters per breath; lower for narrow 9:16
  frames).
- **Speech-aligned cues**: pass `--voiceover narration.mp3` so cue windows align
  to real speech pauses via `silencedetect` instead of uniform time slicing.

## 3. Preventing Double Captions on Existing Video

Before adding or burning captions onto an existing or previously rendered video,
check both layers:

1. **Soft subtitle streams** — `probe_media.py` lists streams under `subtitles`.
   Reuse or replace an existing stream; never stack a second track.
2. **Burned-in or design captions** — pixel-baked subtitle bars or large
   explainer typography invisible to `ffprobe`. Check `render_manifest.json` /
   `storyboard.json` provenance first; if provenance is unknown, inspect sampled
   keyframes in the caption zone before burning. Ask when uncertain.

Operational rules:

- Re-caption from the **caption-free master render**, never from an
  already-burned delivery file.
- When trimming/reframing a source that already shows captions, set
  `subtitles.sourceHasCaptions: true` (or omit `subtitles` / set `burnIn: false`)
  so `render_ffmpeg.py` skips re-burning.

## 4. Audio/Video Sync

When narration exists, **voiceover duration is the timing source of truth**:

1. **Timeline follows voiceover**: probe real voiceover duration; never hand-type
   guesses or chop speech to fit picture.
   - FFmpeg: set `audio.timingDriver: "voiceover"` so `render_ffmpeg.py` extends
     visuals (last-frame hold) rather than truncating speech.
   - Remotion: derive `durationInFrames` from voiceover via
     `getAudioDurationInSeconds`.
   - Web-to-video: set capture `--duration` to voiceover length; never use
     `-shortest` to clip narration.
2. **Cue & cut alignment**: align cues/cuts via
   `captions_from_script.py --voiceover narration.mp3` or TTS segment timestamps.
3. **Verification**: run `qa_video.py --voiceover narration.mp3` (or `--manifest`);
   any truncated narration fails QA.

## 5. Scene-Level Alignment (`scene_timing.py`)

For multi-scene narrated videos, prevent scene/narration drift by binding every
scene to its narration segment from one shared timeline using
`python3 {baseDir}/scripts/scene_timing.py`:

- **Preferred**: one voiceover clip per scene — each scene's duration equals its
  clip's probed length, concatenated in order into one master voiceover.
- **Single-file fallback**: pass `--voiceover`; `scene_timing.py` partitions
  speech via `silencedetect` into contiguous per-scene windows.
- **Outputs**: `storyboard.json` (per-scene start/duration), concatenated
  voiceover, aligned captions, and `--props-out` JSON for Remotion's
  `ScenesVideo` (`<Sequence>` per scene).
- **Verify**: `python3 {baseDir}/scripts/qa_video.py renders/final.mp4 --storyboard storyboard.json --voiceover narration.mp3`
  validates total length, speech-to-scene alignment, and extracts one midpoint
  frame per scene (`verify/.../frames/scene-*.png`) for visual inspection.
