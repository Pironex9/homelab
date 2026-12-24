# Growing-Up Videos From Immich: ffmpeg Instead of an Editor

**Date:** 2026-12-20, updated 2026-12-23 (final versions, limiter, storyboard step)
**Hostname:** docker-host (LXC 100, Immich 3.4.3), claude-mgmt (LXC 109, selection and prep), nobara (render)
**IP address:** 192.168.0.110, 192.168.0.204, 192.168.0.100

## Status: done

Two videos, one per person, each walking from the first baby photo to this year, with an age caption and two songs. Built by a script from two Immich albums, with no video editor involved. Face matching, alignment, rendering and storage all ran on the LAN. The review step did not: Claude Code looked at contact sheets and single frames, so those images went to the model's API.

| | Video A | Video B |
|---|---|---|
| Photos / clips | 129 / 2 | 114 / 1 |
| Eye-aligned closing faces | 20 | 18 |
| Time per photo | 3.0 s | 3.1 s |
| Length | 7:09 | 6:34 |
| Output | 1080p25 H.264, 266 MB | 1080p25 H.264, 224 MB |
| Loudness | -16.1 LUFS | -16.1 LUFS |
| True peak | -5.1 dBFS | -0.9 dBFS |

A full render of video B takes 280 s on nobara, so a correction costs five minutes, not an evening. That mattered: video A went through four versions and video B through six.

The render was the easy part. What needed work was the input: trashed photos in the search results, capture dates that were wrong, and a closing face that belonged to somebody else.

## The chain

1. **Immich album per person.** The album is the curation layer, not the recognised person. People can add and remove photos in the Immich UI, and the script reads the result.
2. **Manifest.** One JSON per video: every item with its file, date, age caption, focus point and length in frames. Every later correction is an edit to this file.
3. **Prep on LXC 109.** Originals downloaded, rotated per EXIF, scaled down, closing faces aligned.
4. **Render on nobara.** ffmpeg 8.1.3, `libx264`.
5. **Music, check, upload** back to Immich.

The originals are required. The previews on this instance are 1440 px, too small for a zoom at 1080p.

## Trap 1: the new search form returns the trash

`POST /api/search/metadata` has two request forms, and they disagree about trashed assets. Measured on 3.4.3, same two people, same minute:

| Request | Person A | Person B |
|---|---|---|
| Old form: top-level `personIds` + `page` (deprecated) | 479 | 243 |
| New form: `filter` + `cursor` (since 3.2.0) | **611, 132 of them trashed** | **294, 51 of them trashed** |
| New form with `trashedAt: {eq: null}` | 479 | 243 |
| `GET /api/people/{id}/statistics` | 479 | 243 |

The old form leaves the trash out unless `withDeleted` is set. The new form applies only the filters it is given. The first selection used the new form and put 15 photos into the albums that somebody had already thrown away. The request that does the right thing:

```bash
curl -s -X POST -H "x-api-key: $IMMICH_API_KEY" -H 'Content-Type: application/json' \
  -d '{"filter":{"personIds":{"any":["<PERSON_ID>"]},"trashedAt":{"eq":null}},
       "orderBy":{"field":"localDateTime","direction":"asc"},"size":1000,"withExif":true}' \
  http://192.168.0.110:2283/api/search/metadata
```

The cheap check is to compare the total with `/people/{id}/statistics`. A difference there was the only symptom, and it was first misread as face recognition still running. The old form still works, but it is marked deprecated in the 3.4.3 API spec, so the `trashedAt` filter is the better fix.

## Trap 2: dates that are not capture dates

An age caption turns a wrong date into a visible mistake. Three kinds turned up:

- **No EXIF date.** Immich falls back to the file's own timestamps, so a photo saved from a messenger gets the day it was saved. A whole batch sharing one timestamp, with no camera model in EXIF, is a file date.
- **A camera with the wrong clock.** One compact camera ran about a year early for its first few hundred files and two to three years early after that. Both offsets are estimates from what the pictures show.
- **The right date next door.** A batch of phone photos without EXIF had the same `IMG_nnnn` numbering as four MOV files that did have it. That moved the batch back by almost two years, and the age caption with it.

The rule that came out of this: **no caption is better than a wrong one.** Photos that could only be dated by guessing are grouped by event, placed where they look right, and carry no age. That is 29 photos in video A and 24 in video B. Nothing was written back to Immich.

## Rendering: clips first, then one crossfade chain

The obvious approach, one ffmpeg command with every photo as an input, does not scale. Measured on nobara (Ryzen 7 3700X, 32 GB) with synthetic 12 MP photos at 1080p:

| Method | Photos | Time | Peak RAM |
|---|---|---|---|
| One graph, every photo an input | 50 | 280 s | 6.1 GB |
| Clip per photo, 8 in parallel | 150 | 68 s | 0.9 GB |
| ... then one `xfade` chain over the clips | 150 | 79 s | 13.4 GB |
| ... or chains of 25 clips, then one over the groups | 150 | 144 s | 3.2 GB |

The grouped version is what runs. It costs about a minute more and leaves most of the RAM to the desktop.

Details that decide whether it looks right:

- **Zoom on a double-size canvas.** `zoompan` moves the crop window in whole pixels, so a slow zoom stutters. At 1x, 14 of 98 frame steps were nearly static; on a 2x canvas, none were, at no measurable cost.
- **Portrait photos get a blurred copy of themselves as background** instead of black bars, and the zoom is centred on the face box from `GET /api/faces?id=<ASSET_ID>`. Those boxes are in the coordinates of the `imageWidth` and `imageHeight` in the same response, so divide by them first.
- **Colour range.** Clips made from JPEGs come out tagged full range even with `-pix_fmt yuv420p`. Going through RGB once fixes it: `format=gbrp,scale=out_range=tv:out_color_matrix=bt709,format=yuv420p`, plus the `bt709` tags on the output.
- **Count frames, not seconds.** If item `k` has `n[k]` net frames and the next one fades in over `x[k+1]`, clip `k` is `n[k] + x[k+1]` frames long and the total is exactly `sum(n)`. The script asserts that on every clip and on the output, so the length can be set to match the music.
- **Captions are one ASS file** burned in during the last pass, in Noto Sans, which has the Hungarian ő and ű.

### Pace

The first version used 1.7 s per photo. Most slideshow guides say 3 to 6 s, and going faster than that was a guess that did not hold: the verdict was "too fast to look at". Three seconds and up also makes the video about 1.7 to 2.5 times as long, so plan for two songs.

## Trap 3: the closing face was someone else

Both videos end with a run of portraits, one second each, with the eyes at the same spot in every frame. MediaPipe's face landmarker finds the pupils, and one rotation, scale and shift moves them to fixed coordinates.

In one frame of video B the person in the centre was somebody standing beside the right one. The crop around the Immich face box also contained a second, more prominent face, and the landmarker was told to return one face, so it returned that one. The fix is to ask for several and take the one nearest to the centre of the crop, because the crop is centred on the box Immich had already matched to the person:

```python
n = min(range(len(res.face_landmarks)),
        key=lambda q: math.dist((res.face_landmarks[q][1].x, res.face_landmarks[q][1].y), (0.5, 0.5)))
```

The check had missed it as well. The whole video had been reviewed on a contact sheet of 128 small frames, where a wrong face in the right place looks fine. It was spotted by a person watching the video. Afterwards all 38 closing faces were checked one by one at a readable size, and that was the only wrong one.

## Music

The first version was silent and nobody had said so, which was reported as a fault. Say it up front.

Adding sound does not need a new render. The video stream is copied and only the audio is encoded:

1. Each song is measured with `ebur128` and moved to -16 LUFS on its own, so there is no jump between them.
2. A 2 s `acrossfade` joins them and a 4 s fade ends them with the picture.
3. A two-pass `loudnorm` (`I=-16:TP=-1.5:LRA=11`, `linear=true`) sets the final level.
4. `alimiter=limit=0.7:level=disabled` caps the peaks at -3.1 dBFS before the AAC encode.

**The limiter was added on 2026-12-23.** `TP=-1.5` did not hold on its own: video B came out at -0.1 dBFS, and a later cut of it at +2.8 dBFS, with two samples over full scale. Why `loudnorm` missed its target was not investigated. With the limiter the final video B measures -0.9 dBFS with no sample over full scale, and the loudness stays at -16.1 LUFS. The limit has to sit well below the target, because the encode after it raises the peaks again. `level=disabled` matters too: by default `alimiter` turns the result back up to full level.

**A song's length is not its audible length.** The two songs under video B add up to about 409 s, but the second one is nearly silent from about 395 s of the mix. A 408 s cut therefore ended in near silence. The video was shortened to 394 s instead. Check the end with `silencedetect` before matching the picture to the music.

## Swapping photos without a UI

"Take out the one at the pool" does not identify a photo. What worked was a numbered contact sheet: photos in the video numbered from 1, unused candidates of the same person from 201, and the reply is two lists of numbers. A JSON file maps the numbers to asset IDs. A swap edits the manifest and not the album, so from that point the manifest is the truth for that video.

What the later rounds added:

- **Show a storyboard before rendering.** The same numbered sheet, now in playing order, with the start time and the caption under each photo and the new ones in green. Two more photos were taken out because of it.
- **Keep the length, move the pace.** Extra photos do not have to make the video longer. The total number of frames stays fixed and is divided again over all photos, so three more photos took video B from 3.2 s to 3.1 s each and the music still fits.
- **Numbers are per person.** The same number means a different photo on the other person's sheet, so a reply needs the name next to the numbers. When the typed numbers and the attached screenshot disagreed, the screenshot was right.
- **Diff the manifests after every swap.** Only the requested IDs may differ, and the order of the rest must be the same. That takes a second and catches what a contact sheet does not.

## Putting it back, and replacing a version

```bash
curl -s -X POST -H "x-api-key: $IMMICH_API_KEY" \
  -H "x-immich-checksum: $(sha1sum video.mp4 | cut -d' ' -f1)" \
  -F assetData=@video.mp4 -F filename=video.mp4 \
  -F fileCreatedAt=2026-12-20T18:00:00Z -F fileModifiedAt=2026-12-20T18:00:00Z \
  http://192.168.0.110:2283/api/assets
```

- The asset's `checksum` field is the SHA-1 in base64. Compare it with `openssl dgst -sha1 -binary video.mp4 | base64` before deleting anything older.
- Old versions go to the trash, not away: `DELETE /api/assets` with `{"ids": [...], "force": false}`. They can be restored for 30 days on this instance.
- Keep the finished video out of the source album, because a new manifest is built from that album.
- Look for renamed copies. After the last swap Immich had the new video, but the copy on nobara with the nice file name was still the previous one. `sha1sum` on every copy shows which is which; the name and the length do not, since both versions are 6:34.

## Two smaller ones

- **ffmpeg eats the script.** With `ssh host 'bash -s' < script.sh`, ffmpeg reads the same stdin and swallows the remaining lines, so the script ends after the first render with no error. Give every ffmpeg call `</dev/null`.
- **`ebur128` logs every 100 ms.** The summary is the only place where the line starts with exactly four spaces and `I:`, so grep for `'^    I:'`.

## Where things are

The scripts, manifests and prepared images stay on LXC 109 and nobara. They are deliberately not in this repository: the manifests list family photos by ID and date.
