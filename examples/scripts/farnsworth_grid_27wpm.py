"""Farnsworth practice grid: wordy ragchews at 27 wpm character speed.

Renders EXAMPLES files for every combination of Farnsworth effective speed
(14-18 wpm) and band conditions (difficulty 1-3): 5 x 3 x 5 = 75 QSOs, about
13 hours of audio and 360 MB of MP3. See examples/README.md for what the
output files contain and how they are named.

    python examples/scripts/farnsworth_grid_27wpm.py
    python examples/scripts/farnsworth_grid_27wpm.py --outdir D:/cw/batch_today

Every run draws new random seeds, so every run is a fresh batch. The seed is
the last field of each file name; to change the grid, edit the constants below.
"""

import argparse
import os
import random
import secrets
from multiprocessing import Pool

from procg_qso import (Station, channel_for_difficulty, synthesize_qso,
                       wordy_ragchew, write_mp3, write_wav)

CHAR_WPM = 27                   # character speed
FW_WPMS = range(14, 19)         # Farnsworth effective speeds: 14..18
DIFFICULTIES = range(1, 4)      # band conditions: 1..3
EXAMPLES = 5                    # files per (Farnsworth, difficulty) cell
WORDINESS = 0.9                 # chatty: most optional overs and clauses
CORPUS_TAIL = 2                 # plain-English sentences after the sign-off
SIDETONE_HZ = (500, 650)        # each station's pitch is drawn from this range

DEFAULT_OUTDIR = "batch_27wpm_fw14-18_d1-3"   # batch_*/ is gitignored


def render(job):
    """Render one QSO to <outdir>/<wpm>_<fw>_<difficulty>_<seed>.mp3 + .txt."""
    outdir, fw, difficulty, seed = job
    rng = random.Random(seed)   # one seed drives sidetones, content and channel
    stations = [
        Station(wpm=CHAR_WPM, farnsworth_wpm=fw, freq=rng.randint(*SIDETONE_HZ)),
        Station(wpm=CHAR_WPM, farnsworth_wpm=fw, freq=rng.randint(*SIDETONE_HZ)),
    ]
    turns = wordy_ragchew(rng, wordiness=WORDINESS, corpus_tail=CORPUS_TAIL)
    ch = channel_for_difficulty(difficulty)
    audio, truth = synthesize_qso(turns, stations, ch, seed=seed)

    stem = os.path.join(outdir, f"{CHAR_WPM}_{fw}_{difficulty}_{seed}")
    try:
        write_mp3(stem + ".mp3", audio, ch.fs)
    except RuntimeError:        # no MP3 encoder available: fall back to WAV
        write_wav(stem + ".wav", audio, ch.fs)
    with open(stem + ".txt", "w", encoding="utf-8") as f:
        f.write(truth)
    return os.path.basename(stem), audio.size / ch.fs


def build_jobs(outdir):
    seeds = set()
    jobs = []
    for fw in FW_WPMS:
        for difficulty in DIFFICULTIES:
            for _ in range(EXAMPLES):
                seed = secrets.randbelow(1_000_000) + 1
                while seed in seeds:            # keep file names unique
                    seed = secrets.randbelow(1_000_000) + 1
                seeds.add(seed)
                jobs.append((outdir, fw, difficulty, seed))
    return jobs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--outdir", default=DEFAULT_OUTDIR,
                    help=f"output directory (default: {DEFAULT_OUTDIR})")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1),
                    help="parallel worker processes")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    jobs = build_jobs(args.outdir)
    print(f"{len(jobs)} files -> {args.outdir}", flush=True)
    total_s = 0.0
    with Pool(args.jobs) as pool:
        for name, secs in pool.imap_unordered(render, jobs):
            total_s += secs
            print(f"{name}  ({secs:.0f} s)", flush=True)
    print(f"done: {len(jobs)} files, {total_s / 3600:.1f} h of audio")


if __name__ == "__main__":
    main()
