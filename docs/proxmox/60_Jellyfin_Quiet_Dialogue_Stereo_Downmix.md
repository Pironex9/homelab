# Jellyfin: Quiet Dialogue and Loud Effects on a TV's Own Speakers

**Date:** 2026-12-29
**Hostname:** docker-host (LXC 100, Jellyfin 12.4.0) + bedroom Android TV
**IP address:** 192.168.0.110 (server), 192.168.0.49 (bedroom TV)

## Status: applied, speech is better, slight distortion still open

On the bedroom TV, which plays through its built-in speakers, speech in 5.1 films was quiet and effects were loud, with the Jellyfin app's night mode already on. The living-room TV, with an external 2.1 speaker, sounded better.

The fix needs one setting in each of two places:

| Where | Setting | Before | After |
|---|---|---|---|
| Server | Stereo Downmix Algorithm (`DownMixStereoAlgorithm`) | `None` | `NightmodeDialogue` |
| Server | Audio boost when downmixing (`DownMixAudioBoost`) | `2` | `1` |
| Bedroom TV, in the Jellyfin app | Audio output | Direct | **Downmix to stereo** |

Measured on two films, this puts the center channel, where the dialogue is, about 13 dB further above everything else. The session and the ffmpeg log confirm that the TV receives the new mix. By ear the result is better, with slight distortion that has not been traced yet (see below).

## Why the server settings alone do nothing

Jellyfin only applies the downmix algorithm and the boost when the output has 2 channels and the source has more (`GetAudioFilterParam` in `EncodingHelper.cs`):

```csharp
if (channels is 2 && state.AudioStream?.Channels is > 2)
```

The bedroom TV was getting 5.1 AAC (`libfdk_aac -ac 6`, see [doc 57](57_Jellyfin_Android_TV_0.20_Three_Settings.md)) and mixed it down to its two speakers by itself, so the server never touched the balance.

**Audio output > Downmix to stereo** in the app (Settings > Playback > Advanced playback preferences > Audio; HU: *Hangkimenet > Lekeverés sztereóvá*) limits the device profile to 2 channels and to AAC, MP2 and MP3. The server then has to do the downmix. The setting is per device.

## Why night mode did not help

In the 0.20.3 source (`VideoManagerHelper.kt`) night mode is an Android `DynamicsProcessing` limiter on the finished mix: 10:1 above -24 dB, 30 ms attack, 300 ms release, +3 dB output gain. Its equalizer raises the middle bands by 0.02 to 0.03 dB, which is nothing. It turns loud moments down, but it cannot tell speech from effects, so it cannot lift speech.

## Only one of the algorithms lifts dialogue

The filters are in `DownMixAlgorithmsHelper.cs`. For 5.1, with `c2` as the center channel:

| Algorithm | Center | Front left/right | Surround | LFE | Center relative to front |
|---|---|---|---|---|---|
| `None` (ffmpeg default) | 0.707 | 1 | 0.707 | dropped | -3 dB |
| `Dave750` | 0.5 | 0.707 | 0.707 | 0.5 | -3 dB |
| `Rfc7845` | 0.374 | 0.529 | 0.458 and 0.265 (crossed) | 0.374 | -3 dB |
| `Ac4` | 0.707 | 1 | 0.707 | dropped | -3 dB |
| `NightmodeDialogue` | 1 | 0.30 | 0.30 | dropped | **+10.5 dB** |

`Ac4` is not a milder version of `NightmodeDialogue`. It has the same balance as `None`, only louder on this encoder. There is no built-in setting in between.

## Measurements

25 minutes from 15:00 of two films, both AC3 5.1 at 448 kb/s, with ffmpeg's `ebur128` filter inside the Jellyfin container. The center and the remaining channels were measured separately after each filter's weights:

| Film | Center minus rest, `None` | Center minus rest, `NightmodeDialogue` |
|---|---|---|
| Drama | +2.6 dB | +15.4 dB |
| Action | +4.3 dB | +17.4 dB |

Loudness range barely moves (14.7 to 14.1 LU on the drama). The setting fixes speech against effects, not quiet lines against loud lines.

The level depends on the encoder, which is easy to get wrong. `libfdk_aac` takes 16-bit input, and ffmpeg scales its default downmix down to fit. `libmp3lame` takes float input, and there it does not:

| Path (drama) | Loudness | True peak |
|---|---|---|
| AAC, `None`, boost 2 | -24.3 LUFS | -0.4 dBTP |
| AAC, `NightmodeDialogue`, boost 1 | -21.3 LUFS | +0.2 dBTP |
| AAC, `NightmodeDialogue`, boost 2 | -15.4 LUFS | +1.3 dBTP |
| AAC, `Ac4`, boost 1 | -22.6 LUFS | +0.1 dBTP |
| MP3, `None`, boost 2 | -16.6 LUFS | +7.3 dBTP |
| MP3, `NightmodeDialogue`, boost 1 | -21.2 LUFS | +1.0 dBTP |

`NightmodeDialogue` with boost 2 reaches +7.1 dBTP before the 16-bit conversion, so it clips there. That is why the boost went to 1. On AAC the new setting is still 3 dB louder than the old one, on MP3 it is 4.6 dB quieter. A first round of these measurements used a float downmix without the encoder and wrongly showed the old AAC setting clipping as well.

To repeat it, pipe the real encoder into the meter:

```bash
FF=/usr/lib/jellyfin-ffmpeg/ffmpeg
$FF -loglevel error -ss 900 -t 1500 -i film.mkv -map 0:1 -vn -sn \
  -codec:a:0 libfdk_aac -ac 2 -ab 256000 \
  -af "pan=stereo|c0=c2+0.30*c0+0.30*c4|c1=c2+0.30*c1+0.30*c5" -f adts - \
  | $FF -hide_banner -nostats -i - -af ebur128=peak=true:framelog=quiet -f null -
```

## The slight distortion

The server is unlikely to be the cause. Over the whole drama (112 minutes) with the live setting, about 1,800 samples per channel hit full scale, roughly 0.04 seconds in total. That can be audible on the loudest peaks, but not as general distortion. A boost of 0.7 removes the clipping completely (-1.3 dBFS peak) and is 3 dB quieter.

Two suspects are left, neither tested yet:

- **Night mode in the app.** Its limiter starts at -24 dB, while the new mix averages about -21 LUFS, so it is probably working almost all the time. The effects are already lower in the new mix, so the first test is the same scene with night mode off.
- **The TV's speakers.** The dialogue now reaches them at full level. If the distortion only appears at high volume, this is the likely one.

## Applying it

In the web UI both server settings are on the transcoding page of the dashboard. Here they were changed with `GET` and `POST /System/Configuration/encoding`: read the whole object, change the two fields, send the whole object back. No restart was needed.

The live file is `/srv/docker-data/jellyfin/config/encoding.xml`. There is also an `encoding.xml` one directory up, last written on 2025-12-20, which Jellyfin does not use.

After the change on the TV and a restart of the film, the session showed `AudioChannels: 2`, and the ffmpeg log had the filter with the video still copied:

```
-codec:v:0 copy -codec:a:0 libfdk_aac -ab 256000 -af "pan=stereo|c0=c2+0.30*c0+0.30*c4|c1=c2+0.30*c1+0.30*c5"
```

## Side effects

- **Downmix to stereo costs DirectPlay for every file whose audio is not AAC, MP2 or MP3, even if it is already stereo.** The same AV1 + Opus 2.0 anime episode, on the same TV and app version, started with no ffmpeg job on 2026-12-28 and as a full video transcode (AV1 to `hevc_qsv`, 3x realtime) on 2026-12-30. The app's profile no longer lists Opus, so the server has to convert the audio, and its default MPEG-TS HLS output apparently cannot carry the AV1 video along. An HEVC + Opus film only had its audio converted, with the video copied. An H.264 + AAC episode still ran as DirectPlay.
- The algorithm is global. Every client that asks for stereo from a 5.1 source gets it, for example a phone. A client that receives the original track is not affected.
- The LFE channel is dropped, and music and effects are cut to 30%. That suits small TV speakers.

## Why the living-room TV stays on Direct

That TV has a 2.1 speaker with a subwoofer, plays AC3 as DirectPlay, and had stuttered in November when the server converted its audio ([doc 57](57_Jellyfin_Android_TV_0.20_Three_Settings.md)). Downmixing would bring the conversion back and take the bass and most of the effects away.

Its app settings can be read from the server without touching the TV. Two AC3 5.1 films and an AC3 stereo film ran on it on 2026-12-29 with no `TranscodeManager` line and no new `FFmpeg.*.log`. With **Downmix to stereo** on, AC3 is not in the profile at all, so the output must be on Direct and AC3 must be allowed. This cannot show whether AC3 is on Enable or on Auto, or whether night mode is on.

## Rollback

Set the server back to `None` and `2`, and **Audio output** in the TV app back to **Direct**. The two are independent: Direct alone already stops the server downmix for that TV.
