"""POTA activator practice: work a pileup, at three pileup sizes.

You are the activator. Each file is one activation: you call CQ POTA once,
several hunters answer at once, you work one with a minimal exchange, and the
next pileup starts as soon as you sign, for N_QSOS contacts. Renders EXAMPLES files for every combination of pileup size
(1-2, 2-4, 4-6 callers) and band conditions (1, 3): 3 x 2 x 2 = 12 files.
See examples/README.md for what the files contain and how to read them.

    python examples/scripts/pota_pileups.py --call W1ABC --qth MA --park US-1234
    python examples/scripts/pota_pileups.py            # random call, QTH and park

Every run draws new random seeds, so every run is a fresh batch. To change
the grid or how often each variation happens, edit the constants below.
"""

import argparse
import os
import random
import secrets
from multiprocessing import Pool

from procg_qso import (PotaOptions, Station, channel_for_difficulty,
                       pota_activation, pota_log, synthesize_pota, write_mp3,
                       write_wav)

CHAR_WPM = 27                           # your character speed
FARNSWORTH = 16                         # your effective speed
HUNTER_WPM = (22, 27)                   # each hunter draws a speed in this range
HUNTER_FARNSWORTH = 16                  # effective speed shared by all hunters
PILEUPS = [(1, 2), (2, 4), (4, 6)]      # callers per round (min, max)
DIFFICULTIES = [1, 3]                   # band conditions
EXAMPLES = 2                            # files per (pileup, difficulty) cell
N_QSOS = 10                             # contacts per activation
PITCH_HZ = 600                          # your sidetone; hunters land near it
OPTIONS = PotaOptions(                  # chance of each variation
    p_partial=0.25,                     # per extra caller: you ask "K4?" first
    p_miscopy=0.12,                     # you send a call wrong, hunter corrects
    p_mycall=0.08,                      # hunter has your call wrong or asks
    p_p2p=0.12,                         # an arriving hunter is park to park
    p_fill=0.12,                        # you ask for a repeat (QTH? RST? AGN?)
)

DEFAULT_OUTDIR = "batch_pota_pileups"   # batch_*/ is gitignored


def render(job):
    """Render one activation to <outdir>/pota_<wpm>_<fw>_p<lo>-<hi>_<d>_<seed>."""
    outdir, call, qth, park, pileup, difficulty, seed = job
    me = Station(wpm=CHAR_WPM, farnsworth_wpm=FARNSWORTH, freq=PITCH_HZ)
    act = pota_activation(random.Random(seed), me, my_call=call, my_qth=qth,
                          my_park=park, n_qsos=N_QSOS, pileup=pileup,
                          hunter_wpm=HUNTER_WPM,
                          hunter_farnsworth=HUNTER_FARNSWORTH, opts=OPTIONS)
    ch = channel_for_difficulty(difficulty, rx_center=PITCH_HZ)
    audio, truth = synthesize_pota(act, ch, seed=seed)

    stem = os.path.join(outdir, f"pota_{CHAR_WPM}_{FARNSWORTH}_p{pileup[0]}-"
                                f"{pileup[1]}_{difficulty}_{seed}")
    try:
        write_mp3(stem + ".mp3", audio, ch.fs)
    except RuntimeError:        # no MP3 encoder available: fall back to WAV
        write_wav(stem + ".wav", audio, ch.fs)
    with open(stem + ".txt", "w", encoding="utf-8") as f:
        f.write(truth)
    with open(stem + "_log.txt", "w", encoding="utf-8") as f:
        f.write(pota_log(act))      # the contacts, to check your copy against
    return os.path.basename(stem), audio.size / ch.fs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--call", default=None,
                    help="your callsign (default: a random one per file)")
    ap.add_argument("--qth", default=None,
                    help="state/province you send, e.g. MA (default: from call)")
    ap.add_argument("--park", default=None,
                    help="your park, e.g. US-1234 (default: random per file)")
    ap.add_argument("--outdir", default=DEFAULT_OUTDIR,
                    help=f"output directory (default: {DEFAULT_OUTDIR})")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1),
                    help="parallel worker processes")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    seeds = random.Random(secrets.randbits(64)).sample(range(1, 1_000_001),
                                                       len(PILEUPS)
                                                       * len(DIFFICULTIES)
                                                       * EXAMPLES)
    jobs = [(args.outdir, args.call, args.qth, args.park, pileup, difficulty,
             seeds.pop())
            for pileup in PILEUPS for difficulty in DIFFICULTIES
            for _ in range(EXAMPLES)]
    print(f"{len(jobs)} files -> {args.outdir}", flush=True)
    total_s = 0.0
    with Pool(args.jobs) as pool:
        for name, secs in pool.imap_unordered(render, jobs):
            total_s += secs
            print(f"{name}  ({secs:.0f} s)", flush=True)
    print(f"done: {len(jobs)} files, {total_s / 60:.0f} min of audio")


if __name__ == "__main__":
    main()
