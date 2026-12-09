"""procg_qso.pota — a POTA activation with a pileup, heard from the activator's chair.

The activator (station 0, "me") calls CQ POTA, several hunters answer at once,
the activator works one of them, and the cycle repeats. Unlike the two-station
QSO generators, transmissions here can overlap, so this module has its own
script type (``PotaActivation``) and renderer (``synthesize_pota``).

    act = pota_activation(random.Random(7), my_call="W1ABC", my_qth="MA",
                          my_park="US-1234", n_qsos=10, pileup=(2, 4))
    audio, transcript = synthesize_pota(act, channel_for_difficulty(3), seed=7)
"""

import random
import re
from dataclasses import dataclass, field

import numpy as np

from . import pools
from .core import (MORSE, Channel, Station, add_qrm, add_qrn, qsb_gain,
                   render_station, rx_filter)

# ------------------------------------------------------------- who is calling
US_PREFIXES = (['W', 'K', 'N'] * 5
               + ['KA', 'KB', 'KD', 'KE', 'WA', 'WB', 'AA', 'AB', 'AC'])
CA_PREFIXES = ['VE', 'VE', 'VA']
# DX prefix -> POTA park-reference prefix
DX_PARK_PREFIX = {
    'JA': 'JP', 'JE': 'JP', 'JH': 'JP', 'DL': 'DE', 'G': 'GB', 'M': 'GB',
    'F': 'FR', 'EA': 'ES', 'I': 'IT', 'VK': 'AU', 'ZL': 'NZ', 'PY': 'BR',
    'OH': 'FI', 'SM': 'SE', 'OK': 'CZ', 'SP': 'PL', '9V': 'SG',
}
DX_PREFIXES = sorted(DX_PARK_PREFIX)

US_STATES_BY_AREA = {
    '0': ['CO', 'IA', 'KS', 'MN', 'MO', 'NE', 'ND', 'SD'],
    '1': ['CT', 'MA', 'ME', 'NH', 'RI', 'VT'],
    '2': ['NJ', 'NY'],
    '3': ['DE', 'MD', 'PA'],
    '4': ['AL', 'FL', 'GA', 'KY', 'NC', 'SC', 'TN', 'VA'],
    '5': ['AR', 'LA', 'MS', 'NM', 'OK', 'TX'],
    '6': ['CA'],
    '7': ['AZ', 'ID', 'MT', 'NV', 'OR', 'UT', 'WA', 'WY'],
    '8': ['MI', 'OH', 'WV'],
    '9': ['IL', 'IN', 'WI'],
}
CA_PROVINCE_BY_AREA = {'1': 'NS', '2': 'QC', '3': 'ON', '4': 'MB', '5': 'SK',
                       '6': 'AB', '7': 'BC', '9': 'NB'}

NAMES = pools.load("names")

_CALL_RE = re.compile(r'^(\d?[A-Z]+)(\d)([A-Z]+)$')


def _split_call(call: str):
    """('K', '4', 'XYZ') for K4XYZ. Portable suffixes (W1ABC/P) are ignored."""
    base = max(call.upper().split('/'), key=len)
    m = _CALL_RE.match(base)
    return m.groups() if m else (base, '', '')


def _region(prefix: str) -> str:
    if prefix[:1] in ('W', 'K', 'N') or (len(prefix) == 2 and prefix[0] == 'A'
                                         and prefix[1] <= 'L'):
        return 'US'
    if prefix[:2] in ('VE', 'VA', 'VY', 'VO'):
        return 'CA'
    return 'DX'


def _park_prefix(prefix: str):
    region = _region(prefix)
    if region != 'DX':
        return region
    return DX_PARK_PREFIX.get(prefix)


def _default_qth(call: str, rng: random.Random) -> str:
    """State/province a call would plausibly send; '' for DX."""
    prefix, digit, _ = _split_call(call)
    region = _region(prefix)
    if region == 'US':
        return rng.choice(US_STATES_BY_AREA.get(digit, ['TX']))
    if region == 'CA':
        return CA_PROVINCE_BY_AREA.get(digit, 'ON')
    return ''


def _random_park(prefix: str, rng: random.Random) -> str:
    pp = _park_prefix(prefix)
    return f"{pp}{rng.randint(1, 9999):04d}" if pp else ''


def random_hunter_call(rng: random.Random, dx_fraction: float = 0.12) -> str:
    """A hunter callsign: mostly US, some Canada, ``dx_fraction`` DX."""
    r = rng.random()
    if r < dx_fraction:
        prefix = rng.choice(DX_PREFIXES)
    elif r < dx_fraction + 0.08:
        prefix = rng.choice(CA_PREFIXES)
    else:
        prefix = rng.choice(US_PREFIXES)
    k = rng.choice([1, 2, 2, 3, 3, 3])
    if k == 1 and len(prefix) == 1:                 # 1x1 calls are special-event
        k = 2
    if k == 3 and prefix[0] == 'A':                 # US A-calls are 2x1 or 2x2
        k = 2
    suffix = ''.join(rng.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ', k=k))
    return f"{prefix}{rng.randint(0, 9)}{suffix}"


# ------------------------------------------------------------------ miscopies
def _one_edit(a: str, b: str) -> bool:
    """True if Morse codes a and b differ by one element (flip, add or drop)."""
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if abs(len(a) - len(b)) != 1:
        return False
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def _confusables():
    table = {}
    for group in ('ABCDEFGHIJKLMNOPQRSTUVWXYZ', '0123456789'):
        for c in group:
            table[c] = sorted(d for d in group
                              if d != c and _one_edit(MORSE[c], MORSE[d]))
    return table


CONFUSABLE = _confusables()     # e.g. 'S' -> ['E', 'H', 'I', 'R', 'U', ...]


def mishear(call: str, rng: random.Random) -> str:
    """Return ``call`` with one suffix character swapped for a Morse sound-alike
    (S/H, B/D, U/V ...), the way a call gets miscopied on the air."""
    call = call.upper()
    base = max(call.split('/'), key=len)
    offset = call.index(base)
    digits = [i for i, c in enumerate(base) if c.isdigit()]
    first = digits[-1] + 1 if digits else 0
    spots = [offset + i for i in range(first, len(base))
             if CONFUSABLE.get(base[i])]
    if not spots:
        spots = [i for i, c in enumerate(call) if CONFUSABLE.get(c)]
    if not spots:
        return call
    i = rng.choice(spots)
    return call[:i] + rng.choice(CONFUSABLE[call[i]]) + call[i + 1:]


# ---------------------------------------------------------------- script types
@dataclass
class PotaOptions:
    """How often each variation happens. Set any of these to 0 to turn it off."""
    p_partial: float = 0.25       # per extra caller: activator asks "K4?" first
    p_miscopy: float = 0.12       # activator sends the hunter's call wrong
    p_mycall: float = 0.08        # hunter has the activator's call wrong / asks
    p_p2p: float = 0.12           # an arriving hunter is park to park
    p_fill: float = 0.12          # activator asks for a repeat (QTH? RST? AGN?)
    p_dit_dit: float = 0.4        # hunter answers the final E E
    p_calls_twice: float = 0.3    # hunter sends his call twice in the pileup
    p_give_up: float = 0.08       # per round: an unworked hunter leaves
    p_lid: float = 0.12           # a non-matching station answers a partial
    p_qrl: float = 0.5            # activation opens with QRL?
    p_unanswered_cq: float = 0.3  # a CQ gets no reply and is repeated
    dx_fraction: float = 0.12     # share of hunters outside US/Canada


@dataclass
class Hunter:
    id: int                       # 1-based; station 0 is the activator
    call: str
    qth: str                      # state/province, '' for DX
    station: Station
    park: str = ''                # set for park-to-park hunters
    twice: bool = False           # sends call twice in the pileup
    cut: bool = True              # sends 5NN rather than 599


@dataclass
class Tx:
    who: int                      # 0 = activator, else Hunter.id
    text: str
    delay: float = 0.0            # seconds after the step starts


@dataclass
class Step:
    """One or more transmissions that start together. More than one = pileup."""
    txs: list


@dataclass
class Contact:
    """One logged contact, as it went out on the air."""
    call: str
    rst_sent: str                 # the activator's report to the hunter
    rst_rcvd: str                 # the hunter's report to the activator
    qth: str                      # state/province the hunter sent, or 'DX', or ''
    park: str = ''                # the hunter's park, for park to park
    notes: list = field(default_factory=list)


@dataclass
class PotaActivation:
    my_call: str
    my_qth: str
    my_park: str
    steps: list = field(default_factory=list)
    stations: dict = field(default_factory=dict)   # who -> Station
    hunters: dict = field(default_factory=dict)    # id -> Hunter
    log: list = field(default_factory=list)        # Contact per QSO, in order


def _join(*parts) -> str:
    return ' '.join(p for p in parts if p)


def _clean(text: str) -> str:
    """Upper-case and drop characters Morse can't send (US-1234 -> US1234)."""
    return ''.join(c for c in text.upper() if c in MORSE)


# ------------------------------------------------------------------ generator
def pota_activation(rng: random.Random, activator: Station | None = None,
                    my_call: str | None = None, my_qth: str | None = None,
                    my_park: str | None = None, n_qsos: int = 10,
                    pileup=(1, 4), hunter_wpm=(18.0, 28.0),
                    hunter_farnsworth: float | None = None,
                    opts: PotaOptions | None = None) -> PotaActivation:
    """Script one POTA activation.

    activator          the activator's voice (speed, Farnsworth, sidetone pitch)
    my_call            activator callsign; None = random US/Canadian call
    my_qth             state/province sent in the exchange; None = derive from
                       the call, '' = send RST only
    my_park            park reference (hyphen is dropped on air); None = random,
                       '' = never mention a park
    n_qsos             contacts to complete
    pileup             callers per round: an int or a (min, max) range
    hunter_wpm         (min, max) character speed; each hunter draws his own
    hunter_farnsworth  effective speed shared by all hunters; None = same as
                       the activator's, 0 = no Farnsworth spacing
    opts               PotaOptions: probabilities of each variation
    """
    opts = opts or PotaOptions()
    me_st = activator or Station(wpm=20.0, freq=600.0)
    lo, hi = (pileup, pileup) if isinstance(pileup, (int, float)) else pileup
    lo = max(1, int(lo))
    hi = max(lo, int(hi))
    if hunter_farnsworth is None:
        hunter_farnsworth = me_st.farnsworth_wpm
    hunter_fw = hunter_farnsworth or None

    my = _clean(my_call) if my_call else random_hunter_call(rng, 0.0)
    my_prefix = _split_call(my)[0]
    qth = _default_qth(my, rng) if my_qth is None else _clean(my_qth)
    park = _random_park(my_prefix, rng) if my_park is None else _clean(my_park)

    act = PotaActivation(my_call=my, my_qth=qth, my_park=park)
    act.stations[0] = me_st
    steps = act.steps

    greet = rng.choice(['GM', 'GA', 'GE'])         # one time of day per activation
    my_cut = rng.random() < 0.8                    # activator sends 5NN, not 599
    honest_rst = rng.random() < 0.6                # else everyone gets 5NN
    report_style = rng.randrange(4)
    close_style = rng.randrange(5)

    def me(text):
        steps.append(Step([Tx(0, text)]))

    def him(h, text):
        steps.append(Step([Tx(h.id, text, rng.uniform(0.0, 0.4))]))

    def cq():
        me(rng.choice([f"CQ POTA DE {my} {my} K",
                       f"CQ CQ POTA DE {my} {my} K",
                       f"CQ POTA CQ POTA DE {my} K",
                       f"CQ POTA DE {my} K"]))

    def new_hunter() -> Hunter:
        taken = {my} | {h.call for h in act.hunters.values()}
        call = random_hunter_call(rng, opts.dx_fraction)
        while call in taken:
            call = random_hunter_call(rng, opts.dx_fraction)
        prefix = _split_call(call)[0]
        h_park = _random_park(prefix, rng) if rng.random() < opts.p_p2p else ''
        offset = max(-170.0, min(170.0, rng.gauss(0.0, 60.0)))
        st = Station(wpm=float(round(rng.uniform(*hunter_wpm))),
                     farnsworth_wpm=hunter_fw,
                     freq=me_st.freq + offset,
                     amplitude=10 ** (rng.uniform(-14.0, 0.0) / 20.0),
                     rise_ms=rng.uniform(3.0, 6.0),
                     jitter=rng.uniform(0.0, 0.05))
        h = Hunter(id=len(act.hunters) + 1, call=call,
                   qth=_default_qth(call, rng), station=st, park=h_park,
                   twice=rng.random() < opts.p_calls_twice,
                   cut=rng.random() < 0.7)
        act.hunters[h.id] = h
        act.stations[h.id] = st
        return h

    def call_text(h: Hunter, announce_p2p=True) -> str:
        if h.park and announce_p2p:
            return rng.choice([f"{h.call} P2P", f"{h.call} P2P",
                               "P2P P2P", f"P2P {h.call}"])
        return f"{h.call} {h.call}" if h.twice else h.call

    def pileup_step(callers, texts):
        txs = [Tx(h.id, texts[h.id], rng.uniform(0.05, 0.9)) for h in callers]
        steps.append(Step(sorted(txs, key=lambda t: t.delay)))

    def rst_for(h: Hunter) -> str:
        """The activator's report to a hunter, loosely tracking signal level."""
        if not honest_rst:
            rst = rng.choice(['599'] * 5 + ['559'])
        else:
            s = 9 + 20.0 * np.log10(h.station.amplitude) / 4.0 + rng.gauss(0, 0.6)
            s = int(max(2, min(9, round(s))))
            rst = f"{5 if s >= 5 else 4 if s >= 3 else 3}{s}9"
        return rst.replace('9', 'N') if my_cut else rst

    def rst_from(h: Hunter) -> str:
        rst = rng.choice(['599'] * 4 + ['579', '559', '559', '549', '449',
                                        '339', '229'])
        return rst.replace('9', 'N') if h.cut else rst

    def report(call, rst):
        style = report_style if rng.random() < 0.8 else rng.randrange(4)
        return [
            _join(call, greet, "UR", rst, rst, qth, "BK"),
            _join(call, "TU UR", rst, qth, "BK"),
            _join(call, rst, rst, qth, "BK"),
            _join(call, greet, "TU FER CALL UR", rst, rst, qth, qth, "BK"),
        ][style]

    def reply_body(h: Hunter, rst) -> str:
        """The hunter's exchange, without the trailing BK."""
        loc = h.qth or rng.choice(['', '', 'DX'])
        heard['qth'] = loc or heard.get('qth', '')
        loc2 = _join(loc, loc)
        body = rng.choice([
            _join("BK TU UR", rst, rst, loc2),
            _join("R R", greet, "UR", rst, loc),
            _join(greet, "TU UR", rst, loc2),
            _join("TU", rst, rst, loc),
            _join("BK QSL UR", rst, loc),
        ])
        if rng.random() < 0.08:
            name = rng.choice(NAMES)
            heard['op'] = name
            body = _join(body, "OP", name)
        if h.park:
            body = _join(body, rng.choice([f"P2P {h.park} {h.park}",
                                           f"MY PARK {h.park} {h.park}",
                                           f"{h.park} {h.park}"]))
        return body

    def close(h: Hunter, short=False, last=False):
        if h.park:
            options = ["BK TU FER P2P 73 E E", "TU P2P 73 E E"]
            if park:
                options.append(f"R R TU P2P = MY PARK {park} {park} = 73 E E")
            text = rng.choice(options)
        elif short:
            text = rng.choice(["TU 73 E E", "R R 73 E E"])
        else:
            style = close_style if rng.random() < 0.75 else rng.randrange(5)
            if last and style in (2, 4):            # no QRZ? right before QRT
                style = 0
            text = ["BK TU 73 E E",
                    _join("TU", h.qth, "73 E E"),
                    f"TU 73 DE {my} QRZ?",
                    "TU E E",
                    f"BK TU 73 DE {my} POTA"][style]
        me(text)
        if text.endswith("E E") and rng.random() < opts.p_dit_dit:
            him(h, rng.choice(["E E", "E E", "73 E E", "TU E E"]))

    # ---- opening
    if rng.random() < opts.p_qrl:
        me("QRL?")
    cq()
    if rng.random() < opts.p_unanswered_cq:
        cq()

    waiting = []                                    # hunters still trying
    heard = {}                                      # what the hunter sent, per QSO
    for q in range(n_qsos):
        waiting = [h for h in waiting if rng.random() >= opts.p_give_up]
        nobody_left = not waiting
        target_n = rng.randint(lo, hi)
        while len(waiting) < target_n:
            waiting.append(new_hunter())
        if q and nobody_left:                       # frequency went quiet
            cq()
            if rng.random() < opts.p_unanswered_cq:
                cq()

        # ---- the pileup
        callers = list(waiting)
        texts = {h.id: call_text(h) for h in callers}
        pileup_step(callers, texts)
        weights = [h.station.amplitude ** 2 * (3.0 if h.park else 1.0)
                   for h in callers]
        target = rng.choices(callers, weights=weights)[0]
        call = target.call
        prefix, digit, suffix = _split_call(call)

        # ---- the activator sorts out who he heard
        n = len(callers)
        heard.clear()
        notes = []
        if call not in texts[target.id]:            # he only sent "P2P P2P"
            me(rng.choice(["P2P?", "P2P K", "P2P GA"]))
            him(target, f"{call} {call}")
        elif n >= 2 and rng.random() < 1.0 - (1.0 - opts.p_partial) ** (n - 1):
            kind = rng.choice(['prefix', 'suffix', 'suffix', 'anyone'])
            if kind == 'suffix' and len(suffix) < 2:
                kind = 'prefix'
            notes.append("asked for the call again")
            if kind == 'prefix':
                me(f"{prefix}{digit}?")
                match = lambda h: h.call.startswith(prefix + digit)
            elif kind == 'suffix':
                me(f"{suffix}?")
                match = lambda h: h.call.endswith(suffix)
            else:
                me(rng.choice(["?", "AGN?", "AGN"]))
                match = lambda h: True
            again = [h for h in callers
                     if h is target or match(h) or rng.random() < opts.p_lid]
            pileup_step(again, {h.id: (f"{call} {call}" if h is target
                                       else call_text(h, announce_p2p=False))
                                for h in again})

        # ---- report out, with an occasional miscopied call
        rst_out = rst_for(target)
        sent = mishear(call, rng) if rng.random() < opts.p_miscopy else call
        me(report(sent, rst_out))
        if sent != call:
            notes.append(f"first sent as {sent}, corrected")
            him(target, rng.choice([f"{call} {call}", f"DE {call} {call}",
                                    f"{call} {call} BK"]))
            me(rng.choice([_join(call, "SRI UR", rst_out, rst_out, qth, "BK"),
                           _join("R R", call, greet, "UR", rst_out, qth, "BK"),
                           _join(call, "QSL UR", rst_out, qth, "BK")]))

        # ---- the hunter's exchange
        rst_in = rst_from(target)
        roll = rng.random()
        confusion = None
        if not target.park and roll < opts.p_mycall:
            confusion = 'wrong' if roll < opts.p_mycall / 2 else 'ask'

        if confusion == 'wrong':                    # hunter has my call wrong
            wrong = mishear(my, rng)
            heard['qth'] = target.qth
            notes.append(f"he had my call as {wrong}")
            him(target, _join(wrong, "DE", call, "TU UR", rst_in, rst_in,
                              target.qth, "BK"))
            me(rng.choice([f"R R TU = MY CALL {my} {my} BK",
                           f"TU = DE {my} {my} BK",
                           f"R R = CALL IS {my} {my} BK"]))
            him(target, rng.choice([f"R R {my} SRI TU 73 E E",
                                    f"QSL {my} TU 73",
                                    f"R {my} {my} TU 73 E E"]))
            close(target, short=True, last=q == n_qsos - 1)
        elif confusion == 'ask':                    # hunter asks for my call
            notes.append("he asked for my call")
            him(target, _join(reply_body(target, rst_in),
                              rng.choice(["= UR CALL? BK", "= CALL? BK",
                                          "= PSE UR CALL AGN BK"])))
            me(rng.choice([f"DE {my} {my} BK", f"{my} {my} BK",
                           f"R R DE {my} {my} K"]))
            him(target, rng.choice(["R R TU 73 E E", f"QSL {my} TU 73",
                                    "R TU 73"]))
            close(target, short=True, last=q == n_qsos - 1)
        else:
            him(target, _join(reply_body(target, rst_in), "BK"))
            weak = target.station.amplitude < 0.4
            if rng.random() < opts.p_fill * (2.0 if weak else 1.0):
                kinds = ['rst', 'agn']
                if target.qth:
                    kinds.append('qth')
                if target.park:
                    kinds += ['park', 'park']
                kind = rng.choice(kinds)
                notes.append({'qth': "asked QTH again", 'rst': "asked RST again",
                              'park': "asked park again",
                              'agn': "asked for a full repeat"}[kind])
                if kind == 'qth':
                    me(rng.choice(["QTH?", "UR QTH?", "QTH AGN?"]))
                    him(target, rng.choice([f"{target.qth} {target.qth} BK",
                                            f"QTH {target.qth} {target.qth} BK"]))
                elif kind == 'rst':
                    me(rng.choice(["RST?", "UR RST?", "RST AGN?"]))
                    him(target, rng.choice([f"{rst_in} {rst_in} BK",
                                            f"UR {rst_in} {rst_in} BK"]))
                elif kind == 'park':
                    me(rng.choice(["PARK?", "PARK NR?", "UR PARK AGN?"]))
                    him(target, f"{target.park} {target.park} BK")
                else:
                    me(rng.choice(["AGN?", "PSE AGN", "SRI QSB AGN?"]))
                    him(target, _join(reply_body(target, rst_in), "BK"))
            close(target, last=q == n_qsos - 1)

        waiting.remove(target)
        if heard.get('op'):
            notes.append(f"op {heard['op']}")
        act.log.append(Contact(call=call, rst_sent=rst_out, rst_rcvd=rst_in,
                               qth=heard.get('qth', ''), park=target.park,
                               notes=notes))

    me(rng.choice([f"TU ALL = QRT QRT DE {my} 73 E E",
                   f"QRT QRT DE {my} TU 73 E E",
                   f"TNX ALL 73 DE {my} QRT E E"]))
    return act


def pota_transcript(act: PotaActivation) -> str:
    """Ground truth, one line per step: [0] activator, [1] a single hunter,
    [P] several stations at once, separated by ' | ' in the order they start."""
    lines = []
    for step in act.steps:
        if len(step.txs) > 1:
            lines.append("[P] " + " | ".join(tx.text for tx in step.txs))
        else:
            tx = step.txs[0]
            lines.append(f"[{0 if tx.who == 0 else 1}] {tx.text}")
    return "\n".join(lines)


def pota_log(act: PotaActivation) -> str:
    """The activator's logbook for one activation: a fixed-width table with one
    row per contact, to check your copy against. RSTs are as sent on the air
    (5NN or 599); QTH is the state/province the hunter sent, 'DX' if he sent
    that, '-' if he sent none."""
    head = f"POTA log   {act.my_call}"
    if act.my_qth:
        head += f"   {act.my_qth}"
    if act.my_park:
        head += f"   park {act.my_park}"
    head += f"   {len(act.log)} contacts"
    w = max([6] + [len(c.call) for c in act.log])
    rows = [head, "",
            f"{'#':>2}  {'CALL':<{w}}  SENT  RCVD  QTH  {'P2P PARK':<8}  NOTES"]
    for i, c in enumerate(act.log, 1):
        rows.append(f"{i:>2}  {c.call:<{w}}  {c.rst_sent:<4}  {c.rst_rcvd:<4}  "
                    f"{c.qth or '-':<3}  {c.park or '-':<8}  "
                    f"{'; '.join(c.notes)}".rstrip())
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------- renderer
def synthesize_pota(act: PotaActivation, ch: Channel, seed: int | None = None,
                    turn_gap_s=(0.4, 1.1)):
    """Render an activation to (audio, transcript).

    Heard from the activator's position: station 0 is a steady sidetone, while
    every hunter has his own pitch, strength and independent QSB. ``ch.snr_db``
    is the SNR of a full-strength (amplitude 1.0) hunter.
    """
    rng = random.Random(seed)
    rng_np = np.random.default_rng(seed)
    fs = ch.fs

    placed = []                                     # (start sample, who, track)
    cursor = int(0.5 * fs)
    for step in act.steps:
        end = cursor
        for tx in step.txs:
            track = render_station(tx.text, act.stations[tx.who], fs, rng)
            start = cursor + int(tx.delay * fs)
            placed.append((start, tx.who, track))
            end = max(end, start + track.size)
        cursor = end + int(rng.uniform(*turn_gap_s) * fs)
    total = cursor + int(0.5 * fs)

    sig = np.zeros(total)
    fading = {}                                     # hunter id -> (block, gain)
    for start, who, track in placed:
        if who != 0 and ch.qsb_bw > 0 and ch.qsb_depth > 0:
            if who not in fading:
                fading[who] = qsb_gain(total, fs, ch.qsb_bw, ch.qsb_depth, rng_np)
            block, gain = fading[who]
            track = track * np.interp(np.arange(start, start + track.size),
                                      np.arange(gain.size) * block, gain)
        sig[start:start + track.size] += track

    if ch.qrm:
        sig = add_qrm(sig, ch, rng, rng_np)
    if ch.qrn:
        sig = add_qrn(sig, ch, rng, rng_np)         # pre-filter, on purpose
    # noise floor referenced to a full-strength hunter, not to the mix
    p_noise_ref = 0.5 / (10 ** (ch.snr_db / 10.0))
    sigma = np.sqrt(p_noise_ref * (fs / 2.0) / ch.ref_bw)
    sig = sig + rng_np.normal(0.0, sigma, sig.size)
    sig = rx_filter(sig, ch)
    sig = 0.9 * sig / np.max(np.abs(sig))
    return sig, pota_transcript(act)
