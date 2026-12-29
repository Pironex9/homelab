# Jellyfin Android TV 0.20: Three Settings the Update Changed

**Date:** 2026-11-21 (bedroom AC3 case and the 0.20.1 Auto change added 2026-12-28, audio output and living-room E-AC3 on 2026-12-29)
**Hostname:** docker-host (LXC 100, Jellyfin 12.4.0) + two Android TVs
**IP address:** 192.168.0.110 (server), 192.168.0.49 (bedroom TV)

## Status: fixed

Jellyfin for Android TV 0.20.0 was released on 2026-11-10 and auto-updated on both TVs: the living-room TV on 2026-11-13, the bedroom TV between 2026-11-20 15:39 and 2026-11-21 13:21. Nothing on the server changed, but three things broke or changed on the client:

| Symptom | Cause in 0.20.0 | Setting that fixed it |
|---|---|---|
| AC3 episodes stutter on the living-room TV | AC3 dropped from the device profile when the TV reports no passthrough | Bitstream Dolby Digital audio: **Enable** |
| An anime with ASS subtitles never starts on the bedroom TV | ASS is still burned in server-side unless a new, default-off option is enabled | Direct play ASS subtitles: **on** |
| The English E-AC3 track of the same anime is silent | The TV claims E-AC3 passthrough it cannot deliver | Bitstream Dolby Digital Plus: **Disable** |
| AC3 films are silent on the bedroom TV (found 2026-12-28 on 0.20.3) | AC3 was sent to the TV unconverted, and this TV does not play it | Bitstream Dolby Digital audio: **Disable** |

All three live in **Settings > Playback > Advanced playback preferences** (Hungarian UI: Beállítások > Lejátszás > Fejlett lejátszási beállítások), inside the Jellyfin app: open it with the gear icon in the app's top bar, not from the TV's own settings. The two Dolby modes are one level deeper, under **Media codecs** (HU: Médiakodekek). The labels and defaults below were read from the v0.20.0 source, not guessed from the UI.

## Telling the two app versions apart in the server log

The server log names the client in every `SessionManager` line, and the two versions use different app names:

```
User "..." started playback of '"..."' ("Jellyfin Android TV" "0.19.10")
User "..." started playback of '"..."' ("Jellyfin for Android TV" "0.20.0")
```

That is how the bedroom TV's update window was pinned down. It also matters for the diagnosis: an HEVC episode that played fine the day before had played on 0.19.10, so it proved nothing about 0.20.0.

## 1. AC3: the boolean that became a three-way mode (living room, 2026-11-13)

0.19.10 had a boolean `pref_bitstream_ac3`, default true, which simply added AC3 to the device profile. 0.20.0 replaced it with `bitstream_ac3_mode` (Auto / Enable / Disable, default **Auto**) and did not migrate the old key. In `deviceProfile.kt`, AC3 and E-AC3 are only in the allowed audio codecs when the mode is Enable, or when it is Auto **and** Android reports passthrough for that format:

```kotlin
BitstreamAudioMode.AUTO -> isPassthroughAudioAvailable(context, format.mimeType)
BitstreamAudioMode.ENABLE -> true
BitstreamAudioMode.DISABLE -> false
```

A TV playing through its own speakers has no passthrough, so AC3 fell out of the profile. The server then remuxed every AC3 episode to HLS with the audio converted (`-codec:v:0 copy`, AC3 to `libfdk_aac`), and that is what stuttered. The files were ruled out first: the same Columbo episodes had been DirectPlay on 0.19.10, and `mpdecimate` over 120 s found no duplicated or dropped frames.

**Changed in 0.20.1:** Auto now also accepts the format when the device has a decoder for it, not only when passthrough is available. The snippet above is 0.20.0; 0.20.1 through 0.20.3 read:

```kotlin
BitstreamAudioMode.AUTO -> isPassthroughAudioAvailable(context, format.mimeType) || mediaTest.hasAudioDecoder(format.mimeType)
```

Fix: **Bitstream Dolby Digital audio** (HU: *Bitstream Dolby Digital hang*) under **Media codecs** set to **Enable**. The next episode started with no `TranscodeManager` line at all, which means DirectPlay.

## 2. ASS subtitles: ten starts, ten failures (bedroom, 2026-11-21)

The file was a BD release: HEVC Main 10 1080p at 14 Mbps, a Japanese Opus track, an English E-AC3 track, three ASS subtitle tracks and ten embedded fonts. The activity log shows ten starts in three minutes, each ending with `stopped playback ... at "0"ms` about seven seconds later.

Every start had a full video transcode, because the app does not render ASS by default and the server burns the subtitle into the picture:

```
-codec:v:0 hevc_qsv ... -filter_complex "...subtitles=f='.../3.ass':alpha=1:sub2video=1:fontsdir='...'
,hwupload=derive_device=qsv...[sub];[0:0]...scale_vaapi=format=nv12...[main];[main][sub]overlay_qsv=..."
```

HEVC 10-bit decode, libass rendering on the CPU, overlay and HEVC encode on the UHD 630 together ran at only 0.9-1.4x realtime. The server logged no warning or error, and ffmpeg was writing segments when the client sent `q`, so the exact client-side reason for giving up is not proven. It is also not needed, because 0.20.0 can avoid the transcode entirely: it added libass rendering on the device. The release post calls it experimental and off by default, and the source confirms the default:

```kotlin
var assDirectPlay = booleanPreference("libass_enabled", false)
var pgsDirectPlay = booleanPreference("pgs_enabled", true)
```

Fix: **Direct play ASS subtitles** (HU: *Közvetlen ASS felirat lejátszás*), a checkbox in the **Subtitles** section of the advanced playback screen. The next start was `PlayMethod: DirectPlay`, no new ffmpeg log was written, and the subtitles were rendered by the TV.

## 3. E-AC3: Auto believed the TV, and the TV was wrong

With video now playing directly, the English track (E-AC3 2.0) was silent while the Japanese Opus track played. The Dolby Digital Plus mode was on its default, Auto. The server never converted the audio on any English start. The session stayed DirectPlay with `AudioStreamIndex: 2`, which means the profile included E-AC3. Under Auto that only happens if `isPassthroughAudioAvailable` returned true, so the bedroom TV's Android `AudioCapabilities` reported E-AC3 passthrough that its speaker output does not actually deliver.

There is a second trap in the same path. `PlaybackController.switchAudioStream` switches tracks inside ExoPlayer when the stream is not being transcoded:

```java
if (!isTranscoding() && mVideoManager.setExoPlayerTrack(index, MediaStreamType.AUDIO, ...)) {
```

So a mid-playback switch to an unsupported track never reaches the server. Choosing the track on the episode page **before** pressing play is what makes the server decide.

Fix: **Bitstream Dolby Digital Plus** (HU: *Bitfolyam Dolby Digital Plus*) set to **Disable**, and the English track chosen before starting. The server then started a remux, not a transcode:

```
FFmpeg.DirectStream-2026-11-21_13-43-41_...log
-map 0:0 -map 0:2 -codec:v:0 copy -codec:a:0 libfdk_aac -ac 2 -ab 224000
frame=16107 fps=1464 ... speed=59.2x
```

Video untouched, audio converted to stereo AAC at 59x realtime, no measurable server load.

## 4. AC3 on the bedroom TV: it looked like a user account problem (2026-12-28)

The report was that one Jellyfin account had sound on the bedroom TV and another had none in any film. Playback permissions were identical on both accounts. The difference was what each had played:

| Account | Played that evening | Audio | Sound |
|---|---|---|---|
| A | three films | AC3 5.1 | none |
| B | one anime episode | Opus 2.0 | yes |

The AC3 films ran as DirectPlay, so the TV received the AC3 track unconverted. The bedroom TV had been set to Enable in November, and Enable puts AC3 in the profile without checking whether the device can play it. Why this TV stays silent on AC3 is not proven; it is the same symptom as the E-AC3 case above.

Fix: **Bitstream Dolby Digital audio** set to **Disable** on the bedroom TV. The next start had sound, and the session showed the audio being converted while the video was copied:

```
TranscodeReasons: AudioCodecNotSupported
-map 0:0 -map 0:1 -codec:v:0 copy -codec:a:0 libfdk_aac -ac 6 -ab 448000
```

These modes are stored per device, not per Jellyfin account (`UserPreferences` uses the app's default `SharedPreferences`), so one change covers everyone who uses that TV.

## What each TV is set to now

| Setting | Bedroom TV | Living-room TV |
|---|---|---|
| Bitstream Dolby Digital audio | Disable (was Enable until 2026-12-28) | Enable |
| Bitstream Dolby Digital Plus | Disable | Auto (untouched) |
| Audio output | Downmix to stereo (since 2026-12-29, see [doc 60](60_Jellyfin_Quiet_Dialogue_Stereo_Downmix.md)) | Direct |
| Direct play ASS subtitles | on | off (untouched) |
| Direct play PGS subtitles | on (default) | on (default) |

The living-room DD+ setting was deliberately left on Auto. Disable would force every E-AC3 track through the same HLS remux that stuttered there in November, and no E-AC3 playback on that TV has failed yet. On 2026-12-27 a film with an E-AC3 5.1 track ran there as DirectPlay (app 0.20.2), so the profile includes E-AC3. The server cannot tell whether the TV actually played the sound, but nobody reported silence. If it is ever silent there, it needs Disable too.

## Checking a "won't play" or "stutters" report next time

1. Find the client version in the `SessionManager` lines of `/srv/docker-data/jellyfin/log/log_YYYYMMDD.log`. Logs only go back about three days, but `GET /System/ActivityLog/Entries` goes further.
2. Look for the newest `FFmpeg.*.log`. `Transcode` with a `subtitles=` filter means a burned-in subtitle. `DirectStream` with `-codec:v:0 copy` means only the audio or the container was converted. No new file at all means DirectPlay.
3. `GET /Sessions` shows `PlayMethod`, `AudioStreamIndex` and `SubtitleStreamIndex` of a running playback. That is the quickest way to see which track the client actually selected.
4. If one account has sound and another does not on the same TV, compare the audio codecs they played before looking at the accounts.
5. Before re-encoding a file (see [doc 34](34_Transcode_Free_Re-encode_AV1_to_H264.md)), check whether a client setting already covers the format. Two of the three problems here would otherwise have led to a re-encode.
