# Examples

This folder holds two things:

- **Sample output** (`*.mp3` + `*.txt` in this folder): 18 committed QSOs so you
  can hear what the generator produces without installing anything. They are
  wordy ragchews at 25 wpm character speed, Farnsworth 12-17 wpm, band
  conditions 2-7.
- **Sample scripts** (`scripts/`): runnable recipes that generate a fresh
  practice batch on your own machine. Their output is *not* committed.

## Running a script

Install the package and an MP3 encoder once, from the repo root:

    pip install -e .
    pip install lameenc

Then run any script with no arguments:

    python examples/scripts/farnsworth_grid_27wpm.py

Each script writes to a `batch_*/` folder in the current directory (override
with `--outdir`). `batch_*/` is in `.gitignore`, so generated batches stay
local. Without `lameenc` (or `lame`/`ffmpeg` on PATH) the scripts write WAV
instead of MP3.

Every run draws new random seeds, so every run is a new batch with new
callsigns, names, QTHs and conversation.

## Scripts

| Script | What it generates |
|---|---|
| `scripts/farnsworth_grid_27wpm.py` | 75 wordy ragchews: 27 wpm characters x Farnsworth 14, 15, 16, 17, 18 wpm x conditions 1, 2, 3, five files per combination. About 13 hours of audio, 360 MB. |

### `farnsworth_grid_27wpm.py`

Purpose: head-copy practice at a fixed 27 wpm character speed while stepping
the effective speed up from 14 to 18 wpm, under easy band conditions.

| Setting | Value |
|---|---|
| Content | `wordy_ragchew`, `wordiness=0.9`, `corpus_tail=2` |
| Character speed | 27 wpm, both stations |
| Farnsworth (effective) speed | 14, 15, 16, 17, 18 wpm, both stations |
| Band conditions | `channel_for_difficulty(1)`, `(2)`, `(3)` |
| Files per combination | 5 (15 combinations, 75 files) |
| Sidetone | each station drawn independently from 500-650 Hz |
| Keying | machine-perfect (`jitter=0`) |
| Audio | mono, 11025 Hz, 64 kbps MP3, roughly 8-12 minutes per file |

What the three condition levels mean here:

| Level | SNR (500 Hz ref) | Fading (QSB) | QRN / QRM |
|---|---|---|---|
| 1 | 27 dB | none | none |
| 2 | 24 dB | slow, shallow (depth 0.18) | none |
| 3 | 21 dB | slow, shallow (depth 0.27) | none |

To change the grid, edit the constants at the top of the script.

## What a generated file contains

### File names

    <char wpm>_<Farnsworth wpm>_<conditions>_<seed>.mp3
    <char wpm>_<Farnsworth wpm>_<conditions>_<seed>.txt

For example `27_18_2_908692.mp3` is 27 wpm characters, 18 wpm effective,
conditions 2, seed 908692. The `.txt` with the same name is the ground-truth
transcript of exactly what is sent in the audio.

The seed drives the sidetones, the conversation and the channel noise, so the
same script settings plus the same seed reproduce the same file, within a
minor version of the package (see `CHANGELOG.md`).

### Transcript format

One line per over, prefixed with the sending station: `[0]` is the station
that called CQ, `[1]` is the station that answered.

    [0] CQ CQ CQ DE OH3DH OH3DH OH3DH K
    [1] OH3DH DE W1UKG W1UKG K
    [0] W1UKG DE OH3DH = GD ES MANY TKS FER CALL = UR RST 569 569 = NAME Bogdan Bogdan = QTH Wroclaw, Poland Wroclaw, Poland = HW CPY? = W1UKG DE OH3DH K
    ...
    [0] W1UKG DE OH3DH = TU VY MUCH FER FB QSO Nikola = 73 ES GL = CU AGN = W1UKG DE OH3DH *
    [1] OH3DH DE W1UKG = R 73 Bogdan ES TNX QSO = BCNU = OH3DH DE W1UKG *
    [0] E E
    [1] E E
    [0] IN THE COUNTRY YOU CAN STRETCH YOUR WIRES BETWEEN THE HOUSE AND BARN OR THE WINDMILL.

- `=` is the BT break prosign (`-...-`) and `*` is SK, end of contact
  (`...-.-`). `K`, `KN` and `BK` are the usual turn handoffs.
- A wordy ragchew runs in this order: CQ and answer; RST, name and QTH each
  way (sometimes weather); rig, antenna and power each way (sometimes age,
  years licensed, occupation); optional small talk; an optional `BTW`/`OM`/`SAY`
  over quoting a fragment of the bundled 1922 radio text; 73 and sign-off;
  usually a final `E E` dit-dit from each side.
- When the report sent to the CQ station is weak, a repair exchange appears
  (`SRI OM QSB QSB = PSE RPT NAME`) and the name is repeated.
- With `corpus_tail=N`, the last N lines are full plain-English sentences sent
  by station 0 after the QSO ends, for straight text copy.
- Full callsigns are sent only on the opening exchange and the sign-off.

## Adding a script

Copy an existing script, change the constants, name the default output folder
`batch_<something>` so it is gitignored, and add a row and a settings table
to this file saying what the batch is supposed to be.
