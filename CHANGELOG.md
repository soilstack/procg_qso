# Changelog

Seed reproducibility policy: identical seeds produce identical transcripts
and audio only within a minor version. Any change to content pools, clause
templates, or RNG call order is a minor-version bump.

## Unreleased
- POTA activation generator (`pota_activation`, `synthesize_pota`, CLI
  `procg_qso pota`): the listener is the activator working a pileup of
  overlapping callers. The activator sends one CQ and a minimal exchange;
  the next pileup follows each sign-off, and every hunter words his reply
  differently. Variations: partial-call queries, miscopied calls,
  hunters who have the activator's call wrong, park to park, fills.
  Each activation also writes a `_log.txt` logbook of the contacts
  (`pota_log`).
- `qsb_gain()` split out of `apply_qsb()`; existing seeds render identically.
- Sample batch scripts under `examples/scripts/`.

## 0.1.0 - 2026-06-12
- Initial release: PARIS/Farnsworth keying with per-element jitter,
  raised-cosine envelopes, Morse Runner-style channel (Rayleigh QSB,
  pre-filter QRN impulses, scheduled QRM stations), calibrated SNR
  (500 Hz reference), single difficulty knob, minimal/wordy/contest
  QSO generators, WAV/MP3 output, CLI with qso and grid commands.
