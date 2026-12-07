# Astral Age Sprint: One Minute of Star Magic

[![Astral Age Sprint](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/ajidayubi/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/ajidayubi/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A 60-second vertical pilot for an 80s New Age space-magic fantasy series,
made entirely by code: every pixel painted procedurally, every sound
synthesised. A hooded traveller crosses a chrome causeway under a ringed
planet, wakes a sleeping sigil portal, falls through a tunnel of stars, and
lands on a new world under twin moons — the same figure in the first shot
and the last, so she is remembered.

## Files

- `video.mp4` — the pilot: 60 s, 1080x1920, H.264 + AAC.
- `keyframes.jpg` — the sheet of 8 stills the judge sees, made from
  `video.mp4` with exactly the commands in the competition rules.
- `generate_video.py` — the program that made the video: paints the eight
  shots with numpy + PIL, synthesises the pad/bell score with numpy,
  assembles with ffmpeg (slow zooms + dissolves). Run it with
  `python3 generate_video.py`.
- `main.py` — the make.fun entrypoint (standard library only): copies
  `keyframes.jpg` to `/output/entry.png` and prints that path.

Everything is original: original character, visuals and audio — no real
people, no borrowed clips, art, music, logos or characters.

Entry for the make.fun bounty:
https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c
