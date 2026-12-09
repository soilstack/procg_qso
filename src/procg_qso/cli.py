"""procg_qso CLI.

    procg_qso qso  --wpm 25 --farnsworth 15 --difficulty 2 --minutes 5
    procg_qso grid --wpms 13,13.5,14 --difficulties 0,2 --outdir practice/
    procg_qso pota --call W1ABC --qth MA --park US-1234 --pileup 2-4 --wpm 22
"""

import argparse
import os
import random
import sys
from dataclasses import replace

from procg_qso.core import (Channel, Station, channel_for_difficulty,
                        contest_qso, keying_elements, ragchew_qso,
                        synthesize_qso, wordy_ragchew, write_mp3, write_wav)
from procg_qso.pota import (PotaOptions, pota_activation, pota_log,
                            synthesize_pota)

STYLES = {"ragchew": ragchew_qso, "wordy": None, "contest": contest_qso}


def estimate_duration(turns, stations, turn_gap_s=(0.8, 2.0)) -> float:
    """Cheap duration estimate (no audio render) for seed searching."""
    rng = random.Random(0)
    total = 0.0
    for idx, text in turns:
        st = replace(stations[idx], jitter=0.0)
        total += sum(d for _, d in keying_elements(text, st, rng))
        total += sum(turn_gap_s) / 2.0
    return total


def make_turns(style: str, seed: int, wordiness: float, corpus_tail: int = 0):
    rng = random.Random(seed)
    if style == "wordy":
        return wordy_ragchew(rng, wordiness=wordiness, corpus_tail=corpus_tail)
    return STYLES[style](rng)


def find_seed_for_minutes(style, wordiness, stations, minutes, seed0,
                          corpus_tail=0, tries=200, tol_s=10.0):
    """Search seeds for a QSO whose estimated length is near the target."""
    target = minutes * 60.0
    best = None
    for i in range(tries):
        seed = seed0 + i
        turns = make_turns(style, seed, wordiness, corpus_tail)
        err = abs(estimate_duration(turns, stations) - target)
        if best is None or err < best[1]:
            best = (seed, err, turns)
        if err < tol_s:
            break
    return best[0], best[2], best[1]


def build_stations(args) -> list:
    fw = args.farnsworth if args.farnsworth else None
    wpm2 = args.wpm2 if args.wpm2 else args.wpm
    return [
        Station(wpm=args.wpm, farnsworth_wpm=fw, freq=args.pitch,
                jitter=args.jitter),
        Station(wpm=wpm2, farnsworth_wpm=fw, freq=args.pitch + 10,
                amplitude=0.9, jitter=args.jitter),
    ]


def emit(audio, truth, ch, path_base, fmt):
    os.makedirs(os.path.dirname(path_base) or ".", exist_ok=True)
    if fmt == "mp3":
        try:
            write_mp3(path_base + ".mp3", audio, ch.fs)
            out = path_base + ".mp3"
        except RuntimeError as e:
            print(f"({e} -- writing WAV instead)", file=sys.stderr)
            write_wav(path_base + ".wav", audio, ch.fs)
            out = path_base + ".wav"
    else:
        write_wav(path_base + ".wav", audio, ch.fs)
        out = path_base + ".wav"
    with open(path_base + ".txt", "w") as f:
        f.write(truth)
    print(f"{out}  ({audio.size / ch.fs:.1f} s)")


def cmd_qso(args):
    stations = build_stations(args)
    seed = args.seed if args.seed is not None else random.randrange(1 << 30)
    if args.minutes:
        seed, turns, err = find_seed_for_minutes(
            args.style, args.wordiness, stations, args.minutes, seed,
            args.corpus_tail)
        if err > 30:
            print(f"warning: closest fit is {err:.0f} s off target; "
                  f"adjust --wordiness or --style", file=sys.stderr)
    else:
        turns = make_turns(args.style, seed, args.wordiness, args.corpus_tail)
    ch = channel_for_difficulty(args.difficulty, fs=args.fs)
    audio, truth = synthesize_qso(turns, stations, ch, seed=seed)
    name = args.output or (f"qso_{args.style}_w{args.wpm:g}"
                           + (f"f{args.farnsworth:g}" if args.farnsworth else "")
                           + f"_d{args.difficulty:g}_s{seed}")
    emit(audio, truth, ch, name, args.format)


def cmd_grid(args):
    wpms = [float(x) for x in args.wpms.split(",")]
    diffs = [float(x) for x in args.difficulties.split(",")]
    for w in wpms:
        for d in diffs:
            sub = argparse.Namespace(**vars(args))
            sub.wpm, sub.difficulty = w, d
            sub.seed = random.randrange(1 << 30)   # fresh content per file
            sub.output = os.path.join(
                args.outdir, f"qso_w{w:g}"
                + (f"f{args.farnsworth:g}" if args.farnsworth else "")
                + f"_d{d:g}")
            cmd_qso(sub)


def _range(text: str, cast=float):
    """'3' -> (3, 3); '18-26' -> (18, 26)."""
    lo, _, hi = text.partition("-")
    return cast(lo), cast(hi or lo)


def cmd_pota(args):
    seed = args.seed if args.seed is not None else random.randrange(1 << 30)
    activator = Station(wpm=args.wpm, farnsworth_wpm=args.farnsworth or None,
                        freq=args.pitch, jitter=args.jitter)
    opts = PotaOptions(p_partial=args.p_partial, p_miscopy=args.p_miscopy,
                       p_mycall=args.p_mycall, p_p2p=args.p_p2p,
                       p_fill=args.p_fill, dx_fraction=args.dx)
    blank = lambda v: "" if v is not None and v.lower() == "none" else v
    hunter_wpm = (_range(args.hunter_wpm) if args.hunter_wpm
                  else (max(5.0, args.wpm - 3), args.wpm + 3))
    act = pota_activation(
        random.Random(seed), activator, my_call=args.call,
        my_qth=blank(args.qth), my_park=blank(args.park), n_qsos=args.qsos,
        pileup=_range(args.pileup, int), hunter_wpm=hunter_wpm,
        hunter_farnsworth=args.hunter_farnsworth, opts=opts)
    ch = channel_for_difficulty(args.difficulty, fs=args.fs,
                                rx_center=args.pitch)
    audio, truth = synthesize_pota(act, ch, seed=seed)
    name = args.output or (
        f"pota_{act.my_call.replace('/', '-')}_w{args.wpm:g}"
        + (f"f{args.farnsworth:g}" if args.farnsworth else "")
        + f"_p{args.pileup}_d{args.difficulty:g}_s{seed}")
    emit(audio, truth, ch, name, args.format)
    with open(name + "_log.txt", "w") as f:
        f.write(pota_log(act))


def main():
    p = argparse.ArgumentParser(prog="procg_qso",
                                description="Procedural CW QSO generator")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--wpm", type=float, default=20)
        sp.add_argument("--wpm2", type=float, default=0,
                        help="second station speed (default: same as --wpm)")
        sp.add_argument("--farnsworth", type=float, default=0,
                        help="effective speed; characters stay at --wpm")
        sp.add_argument("--difficulty", type=float, default=2,
                        help="band conditions 0-10 (0 = dead quiet)")
        sp.add_argument("--style", choices=list(STYLES), default="wordy")
        sp.add_argument("--wordiness", type=float, default=0.7)
        sp.add_argument("--corpus-tail", type=int, default=0,
                        help="append N plain corpus sentences after the QSO")
        sp.add_argument("--minutes", type=float, default=0,
                        help="target length; searches seeds to fit")
        sp.add_argument("--pitch", type=float, default=600)
        sp.add_argument("--jitter", type=float, default=0.02)
        sp.add_argument("--fs", type=int, default=11025)
        sp.add_argument("--format", choices=["mp3", "wav"], default="mp3")
        sp.add_argument("--seed", type=int, default=None)

    q = sub.add_parser("qso", help="generate one QSO")
    common(q)
    q.add_argument("-o", "--output", default=None,
                   help="output path base (no extension)")
    q.set_defaults(func=cmd_qso)

    g = sub.add_parser("grid", help="batch generate a speed x difficulty grid")
    common(g)
    g.add_argument("--wpms", required=True, help="e.g. 13,13.5,14")
    g.add_argument("--difficulties", default="0", help="e.g. 0,2,4")
    g.add_argument("--outdir", default="procg_qso_out")
    g.set_defaults(func=cmd_grid)

    a = sub.add_parser(
        "pota", help="generate a POTA activation with a pileup",
        description="A POTA activation heard from the activator's chair: "
                    "you call CQ, a pileup answers, you work them one by one. "
                    "Writes the audio, a .txt transcript and a _log.txt "
                    "logbook of the contacts.")
    a.add_argument("--call", default=None,
                   help="your (the activator's) callsign; default: random")
    a.add_argument("--qth", default=None,
                   help="state/province you send, e.g. MA; default: from the "
                        "call; 'none' sends RST only")
    a.add_argument("--park", default=None,
                   help="your park reference, e.g. US-1234; default: random; "
                        "'none' never mentions a park")
    a.add_argument("--qsos", type=int, default=10, help="contacts to complete")
    a.add_argument("--pileup", default="1-4",
                   help="callers per round, a number or a range like 2-5")
    a.add_argument("--wpm", type=float, default=20, help="your character speed")
    a.add_argument("--farnsworth", type=float, default=0,
                   help="your effective speed; characters stay at --wpm")
    a.add_argument("--hunter-wpm", default=None,
                   help="hunters' character speed, a number or a range like "
                        "18-26 (default: --wpm plus or minus 3)")
    a.add_argument("--hunter-farnsworth", type=float, default=None,
                   help="effective speed shared by all hunters (default: same "
                        "as --farnsworth; 0 = none)")
    a.add_argument("--difficulty", type=float, default=2,
                   help="band conditions 0-10 (0 = dead quiet)")
    a.add_argument("--p-partial", type=float, default=0.25,
                   help="chance per extra caller that you ask 'K4?' first")
    a.add_argument("--p-miscopy", type=float, default=0.12,
                   help="chance you send a hunter's call wrong and get corrected")
    a.add_argument("--p-mycall", type=float, default=0.08,
                   help="chance a hunter has your call wrong or asks for it")
    a.add_argument("--p-p2p", type=float, default=0.12,
                   help="chance an arriving hunter is park to park")
    a.add_argument("--p-fill", type=float, default=0.12,
                   help="chance you ask for a repeat (QTH? RST? AGN?)")
    a.add_argument("--dx", type=float, default=0.12,
                   help="share of hunters outside US/Canada")
    a.add_argument("--pitch", type=float, default=600)
    a.add_argument("--jitter", type=float, default=0.0,
                   help="your own timing imperfection (hunters have their own)")
    a.add_argument("--fs", type=int, default=11025)
    a.add_argument("--format", choices=["mp3", "wav"], default="mp3")
    a.add_argument("--seed", type=int, default=None)
    a.add_argument("-o", "--output", default=None,
                   help="output path base (no extension)")
    a.set_defaults(func=cmd_pota)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
