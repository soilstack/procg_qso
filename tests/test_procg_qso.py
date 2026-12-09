"""Tests that pin down the physics and reproducibility guarantees.

If a refactor breaks PARIS timing, the Farnsworth formula, SNR calibration,
or seed determinism, these fail.
"""

import random

import numpy as np
import pytest

from procg_qso.core import (MORSE, Channel, Station, add_noise, apply_qsb,
                        channel_for_difficulty, contest_qso, keying_elements,
                        ragchew_qso, synthesize_qso, wordy_ragchew)


# ------------------------------------------------------------------- timing
def test_dit_length_paris():
    st = Station(wpm=20)
    elems = list(keying_elements("E", st, random.Random(0)))
    assert len(elems) == 1
    down, dur = elems[0]
    assert down
    assert dur == pytest.approx(1.2 / 20)


def test_dah_is_three_dits():
    st = Station(wpm=25)
    elems = list(keying_elements("T", st, random.Random(0)))
    assert elems[0][1] == pytest.approx(3 * 1.2 / 25)


def test_word_space_is_seven_units():
    st = Station(wpm=20)
    elems = list(keying_elements("E E", st, random.Random(0)))
    gaps = [d for down, d in elems if not down]
    assert gaps[0] == pytest.approx(7 * 1.2 / 20)


def test_farnsworth_stretches_gaps_not_characters():
    fast = Station(wpm=25)
    farns = Station(wpm=25, farnsworth_wpm=15)
    e_fast = list(keying_elements("AB", fast, random.Random(0)))
    e_farn = list(keying_elements("AB", farns, random.Random(0)))
    # key-down element durations identical (character speed unchanged)
    assert ([d for k, d in e_fast if k]
            == pytest.approx([d for k, d in e_farn if k]))
    # inter-character gap longer under Farnsworth
    gap_fast = max(d for k, d in e_fast if not k)
    gap_farn = max(d for k, d in e_farn if not k)
    assert gap_farn > gap_fast


def test_farnsworth_noop_when_not_slower():
    a = Station(wpm=20)
    b = Station(wpm=20, farnsworth_wpm=25)
    assert (list(keying_elements("CQ", a, random.Random(0)))
            == list(keying_elements("CQ", b, random.Random(0))))


# ------------------------------------------------------------------ channel
def test_snr_calibration_within_tolerance():
    fs, f0 = 11025, 600
    t = np.arange(fs * 20) / fs
    sig = np.sin(2 * np.pi * f0 * t)
    ch = Channel(fs=fs, snr_db=10.0)
    noisy = add_noise(sig, ch, np.random.default_rng(0))
    noise = noisy - sig
    p_sig = np.mean(sig ** 2)
    p_noise_ref = np.mean(noise ** 2) * ch.ref_bw / (fs / 2.0)
    snr_est = 10 * np.log10(p_sig / p_noise_ref)
    assert snr_est == pytest.approx(10.0, abs=0.5)


def test_qsb_unit_mean_gain():
    rng_np = np.random.default_rng(1)
    sig = np.ones(11025 * 120)
    faded = apply_qsb(sig, 11025, 0.1, 1.0, rng_np)
    assert np.mean(faded) == pytest.approx(1.0, abs=0.1)
    assert np.min(faded) < 0.3          # deep fades exist
    assert np.max(faded) > 1.4


def test_qsb_disabled_passthrough():
    sig = np.ones(1000)
    out = apply_qsb(sig, 11025, 0.0, 0.6, np.random.default_rng(0))
    assert np.array_equal(sig, out)


def test_difficulty_zero_disables_impairments():
    ch = channel_for_difficulty(0)
    assert ch.qsb_bw == 0 and not ch.qrn and not ch.qrm
    assert ch.snr_db >= 25


def test_difficulty_override():
    ch = channel_for_difficulty(0, snr_db=40, qrn=True)
    assert ch.snr_db == 40 and ch.qrn


# ------------------------------------------------------------------ content
@pytest.mark.parametrize("gen", [ragchew_qso, contest_qso,
                                 lambda r: wordy_ragchew(r, 0.9)])
@pytest.mark.parametrize("seed", range(5))
def test_all_generated_chars_renderable(gen, seed):
    for _, text in gen(random.Random(seed)):
        for ch in text.upper():
            assert ch == " " or ch in MORSE, f"unrenderable char {ch!r}"


def test_transcript_deterministic_for_seed():
    a = wordy_ragchew(random.Random(123), 0.7)
    b = wordy_ragchew(random.Random(123), 0.7)
    assert a == b


def test_audio_deterministic_for_seed():
    st = [Station(wpm=25), Station(wpm=22, freq=610)]
    ch = channel_for_difficulty(3)
    turns = ragchew_qso(random.Random(5))
    a1, t1 = synthesize_qso(turns, st, ch, seed=5)
    a2, t2 = synthesize_qso(turns, st, ch, seed=5)
    assert t1 == t2
    assert np.array_equal(a1, a2)


def test_audio_normalized():
    st = [Station(wpm=30), Station(wpm=30, freq=610)]
    turns = contest_qso(random.Random(1))
    audio, _ = synthesize_qso(turns, st, channel_for_difficulty(5), seed=1)
    assert np.max(np.abs(audio)) == pytest.approx(0.9, abs=1e-6)


# --------------------------------------------------------------------- POTA
from procg_qso.pota import (PotaOptions, mishear, pota_activation, pota_log,
                            pota_transcript, synthesize_pota)

QUIET = PotaOptions(p_partial=0, p_miscopy=0, p_mycall=0, p_p2p=0, p_fill=0)


def _pota(seed, **kw):
    kw.setdefault("my_call", "W1ABC")
    kw.setdefault("n_qsos", 8)
    return pota_activation(random.Random(seed), Station(wpm=22), **kw)


@pytest.mark.parametrize("seed", range(8))
def test_pota_chars_renderable(seed):
    act = _pota(seed, my_park="US-1234", pileup=(1, 6))
    for step in act.steps:
        for tx in step.txs:
            for ch in tx.text.upper():
                assert ch == " " or ch in MORSE, f"unrenderable char {ch!r}"


@pytest.mark.parametrize("seed", range(8))
def test_pota_works_requested_number_of_distinct_hunters(seed):
    act = _pota(seed, n_qsos=9, pileup=(2, 5))
    calls = [c.call for c in act.log]
    assert len(calls) == 9
    assert len(set(calls)) == 9
    assert "W1ABC" not in calls


@pytest.mark.parametrize("seed", range(8))
def test_pota_pileup_size_within_range(seed):
    act = _pota(seed, pileup=(2, 4), opts=QUIET)
    sizes = [len(s.txs) for s in act.steps if s.txs[0].who != 0]
    assert max(sizes) <= 4
    # every round opens with between 2 and 4 stations calling at once
    assert sum(1 for n in sizes if n >= 2) == 8


@pytest.mark.parametrize("seed", range(8))
def test_pota_worked_call_is_sent_correctly_before_the_qso_ends(seed):
    """Whatever goes wrong mid-QSO, the activator ends up sending the right call."""
    act = _pota(seed, pileup=(1, 5),
                opts=PotaOptions(p_miscopy=0.6, p_partial=0.6))
    mine = " ".join(tx.text for s in act.steps for tx in s.txs if tx.who == 0)
    for contact in act.log:
        assert contact.call in mine.split()


def test_pota_variations_can_be_switched_off():
    for seed in range(8):
        text = pota_transcript(_pota(seed, pileup=(1, 5), opts=QUIET))
        assert "P2P" not in text and "SRI" not in text and "AGN" not in text
        assert not any(line.startswith("[0]") and line.endswith("?")
                       and "QRZ" not in line and "QRL" not in line
                       for line in text.splitlines())


@pytest.mark.parametrize("seed", range(8))
def test_pota_activator_calls_cq_once_and_stays_terse(seed):
    """One CQ to open, then the next pileup follows each sign-off; the
    activator sends far less than the hunters he works."""
    act = _pota(seed, my_qth="MA", pileup=(1, 3), opts=QUIET)
    assert act.steps[0].txs[0].text.startswith("CQ POTA")
    mine = [tx.text for s in act.steps for tx in s.txs if tx.who == 0]
    assert sum(t.startswith("CQ ") for t in mine) == 1
    assert not any("QRZ" in t or "QRL" in t for t in mine)
    for i, step in enumerate(act.steps[:-2]):
        tx = step.txs[0]
        if tx.who == 0 and tx.text.endswith("E E"):     # activator signed
            assert act.steps[i + 1].txs[0].who != 0     # a hunter is next
    for c in act.log:                                   # report: call RST QTH BK
        line = next(t for t in mine if t.startswith(c.call + " "))
        assert len(line.split()) <= 5


def test_pota_cq_again_is_opt_in():
    act = _pota(1, pileup=1, opts=PotaOptions(p_cq=1.0, p_qrl=1.0))
    mine = [tx.text for s in act.steps for tx in s.txs if tx.who == 0]
    assert mine[0] == "QRL?"
    assert sum(t.startswith("CQ ") for t in mine) == 8            # one per round


def test_pota_hunters_word_their_replies_differently():
    shapes = set()
    for seed in range(6):
        act = _pota(seed, opts=QUIET)
        for i, step in enumerate(act.steps[:-1]):
            tx = step.txs[0]
            if tx.who == 0 and tx.text.endswith(" BK"):
                reply = act.steps[i + 1].txs[0]
                h = act.hunters[reply.who]
                shapes.add(" ".join(
                    "RST" if w[:1] in "12345" and len(w) == 3 else
                    "QTH" if w == h.qth else w for w in reply.text.split()))
    assert len(shapes) >= 25


def test_pota_p2p_hunters_send_a_park():
    act = _pota(3, n_qsos=12, pileup=(2, 4), opts=PotaOptions(p_p2p=1.0))
    text = pota_transcript(act)
    for contact in act.log:
        assert contact.park and contact.park in text


@pytest.mark.parametrize("seed", range(8))
def test_pota_log_matches_what_was_sent(seed):
    """Every logged call, report, state and park was really keyed by the
    station the log attributes it to."""
    act = _pota(seed, my_qth="MA", my_park="US-1234", pileup=(1, 5),
                opts=PotaOptions(p_p2p=0.3, p_miscopy=0.3, p_fill=0.3))
    by_id = {h.call: h.id for h in act.hunters.values()}
    mine = " ".join(tx.text for s in act.steps for tx in s.txs
                    if tx.who == 0).split()
    for c in act.log:
        his = " ".join(tx.text for s in act.steps for tx in s.txs
                       if tx.who == by_id[c.call]).split()
        assert c.call in mine and c.rst_sent in mine
        assert c.rst_rcvd in his
        if c.qth:
            assert c.qth in his
        if c.park:
            assert c.park in his


def test_pota_log_text_has_one_row_per_contact():
    act = _pota(2, my_qth="MA", my_park="US-1234", n_qsos=6)
    lines = pota_log(act).splitlines()
    assert lines[0].startswith("POTA log   W1ABC   MA   park US1234")
    rows = lines[3:]
    assert len(rows) == 6
    for i, (row, c) in enumerate(zip(rows, act.log), 1):
        assert row.split()[:4] == [str(i), c.call, c.rst_sent, c.rst_rcvd]


def test_pota_hunter_speeds_and_farnsworth():
    act = pota_activation(random.Random(4),
                          Station(wpm=25, farnsworth_wpm=15),
                          hunter_wpm=(18, 22), pileup=(3, 6))
    for h in act.hunters.values():
        assert 18 <= h.station.wpm <= 22
        assert h.station.farnsworth_wpm == 15       # inherits the activator's
    act = pota_activation(random.Random(4),
                          Station(wpm=25, farnsworth_wpm=15),
                          hunter_farnsworth=12)
    assert {h.station.farnsworth_wpm for h in act.hunters.values()} == {12}


def test_mishear_changes_exactly_one_suffix_character():
    rng = random.Random(0)
    for call in ("K4XYZ", "W1AW", "VE3QQ", "9V1AB", "W1ABC/P"):
        for _ in range(20):
            wrong = mishear(call, rng)
            assert len(wrong) == len(call)
            diffs = [i for i, (a, b) in enumerate(zip(call, wrong)) if a != b]
            assert len(diffs) == 1
            assert call[diffs[0]].isalpha() and wrong[diffs[0]].isalpha()


def test_pota_deterministic_for_seed():
    assert (pota_transcript(_pota(11, pileup=(1, 6)))
            == pota_transcript(_pota(11, pileup=(1, 6))))
    act = _pota(11, n_qsos=3, pileup=(2, 3))
    ch = channel_for_difficulty(3)
    a1, t1 = synthesize_pota(act, ch, seed=11)
    a2, t2 = synthesize_pota(act, ch, seed=11)
    assert t1 == t2 == pota_transcript(act)
    assert np.array_equal(a1, a2)
    assert np.max(np.abs(a1)) == pytest.approx(0.9, abs=1e-6)


def test_pota_pileup_callers_overlap_in_time():
    """A pileup of N is shorter than the same N calls sent one after another."""
    act = _pota(5, n_qsos=1, pileup=(5, 5), opts=QUIET)
    ch = channel_for_difficulty(0)
    audio, _ = synthesize_pota(act, ch, seed=5)
    one_by_one = sum(
        sum(d for _, d in keying_elements(tx.text, act.stations[tx.who],
                                          random.Random(0)))
        for step in act.steps for tx in step.txs)
    assert audio.size / ch.fs < one_by_one
