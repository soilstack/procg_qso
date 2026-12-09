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
| `scripts/pota_pileups.py` | 12 POTA activations with you as the activator: pileups of 1-2, 2-4 and 4-6 callers x conditions 1, 3, two files per combination, 10 contacts each. About 2.5 hours of audio, 70 MB. |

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

### `pota_pileups.py`

Purpose: practice running a POTA activation. You are the activator: you call
CQ POTA once, several hunters answer on top of each other, you pull one call
out, exchange reports, and the next pileup starts as soon as you sign. The
listening skill is picking a callsign out of the pileup and catching the
hunter's report and state, however he words it.

Your own sending is kept to the minimum (`K4XYZ 5NN MA BK`, `TU 73 E E`) so
that nearly all of the listening time is hunters. There are no repeated CQs,
no `QRZ?` and no station ID between contacts.

    python examples/scripts/pota_pileups.py --call W1ABC --qth MA --park US-1234

Without `--call`, `--qth` and `--park`, each file gets a random activator.

| Setting | Value |
|---|---|
| Content | `pota_activation`, 10 contacts per file |
| Your speed | 27 wpm characters, 16 wpm effective (Farnsworth) |
| Hunters' speed | each draws 22-27 wpm characters; all share 16 wpm effective |
| Pileup size | 1-2, 2-4 or 4-6 stations calling per round |
| Band conditions | `channel_for_difficulty(1)` and `(3)` |
| Files per combination | 2 (6 combinations, 12 files) |
| Pitch | your sidetone at 600 Hz; each hunter within about 170 Hz of it |
| Audio | mono, 11025 Hz, 64 kbps MP3, roughly 9-12 minutes per file |

What you hear is the activator's side: your own sending is a steady, clean
sidetone, while each hunter has his own pitch, speed, strength (spread over
14 dB), fist and independent fading. The conditions level sets the noise
against a full-strength hunter.

Variations, each with its own probability in `OPTIONS` at the top of the
script (set one to 0 to switch it off):

| Option | Default | What happens |
|---|---|---|
| `p_partial` | 0.25 per extra caller | You only catch part of a call and send `K4?`, `XYZ?` or `AGN?`; the matching station (and sometimes one that should have stood by) calls again. |
| `p_miscopy` | 0.12 | You send the hunter's call with one wrong character; he repeats his call and you resend it correctly. |
| `p_mycall` | 0.08 | The hunter has your call wrong (`W1ABD DE K4XYZ ...`) or asks for it (`CALL?`); you repeat your call. |
| `p_p2p` | 0.12 | An arriving hunter is another activator. He calls `K4XYZ P2P` or just `P2P P2P`, and gives his park in the exchange. |
| `p_fill` | 0.12, doubled for weak stations | You ask for a repeat: `QTH?`, `RST?`, `PARK?` or `AGN?`. |

Every hunter words his reply his own way. It is put together from an opener
(none, `TU`, `R R`, `BK`, `QSL`, `CFM`, `FB`, `GM`, `R GM OM`, ...), the
report (`5NN`, `5NN 5NN`, `UR 5NN`, `UR RST 5NN`), his state (`OH`, `OH OH`,
`QTH OH`; sometimes before the report) and a handoff (`BK`, `K`, `73`,
`TU 73`, `73 E E`, `72`, `TU FER POTA 73`, `TNX FER ACTIVATION 73`,
`DE K4XYZ K`, or nothing). A few send both calls first
(`W1ABC DE K4XYZ ...`) or add `OP`/`NAME`.

Your side is one habitual report per activation (`K4XYZ 5NN MA BK`,
`K4XYZ UR 5NN MA BK`, `K4XYZ GM 5NN MA BK` or `K4XYZ TU 5NN MA BK`) and one
habitual closing (`TU 73 E E`, `TU E E`, `73 E E`, `R TU E E`), with an
occasional drift. Other behaviour: hunters who are not picked keep calling in
later rounds and occasionally give up; some send their call twice; DX hunters
have no state to send; the file ends with one short QRT line.

Two more options are off by default because they only add activator sending:
`p_qrl` (open with `QRL?`) and `p_cq` (call CQ again when nobody is left
waiting, instead of fresh hunters calling straight away).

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

### POTA files

    pota_<char wpm>_<Farnsworth wpm>_p<min>-<max callers>_<conditions>_<seed>.mp3

In a POTA transcript `[0]` is you, the activator, and `[1]` is a single hunter
transmitting alone. A `[P]` line is a pileup: several stations sending at the
same time, listed in the order they start, separated by ` | `.

    [0] CQ POTA DE W1ABC K
    [P] K4XYZ | N5AB N5AB | VE3QQ | W0AVL P2P
    [0] N5?
    [1] N5AB N5AB
    [0] N5AB 5NN MA BK
    [1] R GM OM UR 55N 55N QTH TX 73
    [0] TU 73 E E
    [1] E E
    [P] VE3QQ | W0AVL P2P | K4XYZ
    [0] VE3QQ 5NN MA BK
    [1] CFM 579 ON TU FER POTA 73
    [0] TU 73 E E
    [P] W0AVL P2P | K4XYZ | AA2LT
    ...
    [0] QRT DE W1ABC 73 E E

Park references are sent without the hyphen (`US-1234` is keyed `US1234`).

Each POTA file also gets a logbook, `<same name>_log.txt`: one row per
completed contact, for checking whether you caught each call, report and
state. Keep your own log while listening, then compare.

    POTA log   W1ABC   MA   park US1234   7 contacts

     #  CALL    SENT  RCVD  QTH  P2P PARK  NOTES
     1  W4QS    5NN   44N   KY   -
     2  W0AVL   5NN   5NN   CO   -         asked for the call again; first sent as W0AVD, corrected
     3  K8GG    55N   229   OH   -         he had my call as W1ABK
     4  I7VJT   5NN   5NN   -    IT9719    asked for the call again
     5  OH5KH   5NN   5NN   DX   -         op Somchai

- `SENT` is the report you gave, `RCVD` is the report the hunter gave you,
  both exactly as keyed (`5NN` or `599`).
- `QTH` is the state or province the hunter sent; `DX` if he sent that, `-`
  if he sent none.
- `P2P PARK` is the hunter's park for park-to-park contacts.
- `NOTES` says what went wrong along the way, so you can tell a contact that
  needed a repeat from one that went straight through. The logged call is
  always the correct one.

## Adding a script

Copy an existing script, change the constants, name the default output folder
`batch_<something>` so it is gitignored, and add a row and a settings table
to this file saying what the batch is supposed to be.
