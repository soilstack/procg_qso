# POTA variations not built yet

Candidates for `procg_qso.pota`, recorded 2026-12-09. Each would be one more
probability in `PotaOptions`, defaulting low, so existing behaviour stays the
same when it is 0. What is already built is listed in `examples/README.md`.

| Idea | What you would hear | Notes for building it |
|---|---|---|
| Tail-enders | A station drops his call in just as the previous contact finishes, before or on top of your `TU 73 E E`. | Needs a transmission that overlaps the activator's closing. `Step` already allows overlap; the tail-ender then gets priority in the next round. |
| Calling out of turn | Someone transmits over the hunter you are working, so part of his exchange is covered. | Overlap a waiting hunter's call onto the worked hunter's reply; raises the chance of a fill request. |
| Dupes | A station you already worked calls again; you answer `QSO B4` or just work him again. | Keep worked hunters eligible to return with a small probability. |
| Speed matching / QRS | A slow hunter, or one who sends `QRS`, and you slow down for that one contact. | Per-contact override of the activator `Station`; a `QRS` or `PSE QRS` reply from the hunter triggers a repeat at lower speed. |
| Two-fers | You, or a park-to-park hunter, are in two parks at once and send both references. | `my_park` becomes a list; P2P hunters send `2FER` and two references. |
| Ragchewers | A hunter adds name, rig, weather or a comment while the pileup waits. | Reuse the persona pools from `core.py`; the pileup gets restless (more out-of-turn calls). |
| Giving up on a station | A hunter fades out mid-exchange; after a retry or two you send `NIL` or `SRI` and move on. | The contact is not logged; the hunter may come back later. |
| Sending errors | The eight-dit error signal followed by a resend, from you or a hunter. | Needs an error prosign in `MORSE` (for example `EEEEEEEE` as text) and a resend of the last word. |
| A hunter's view | The same activation heard from a hunter's side: the activator fades too, and only some of the other hunters are audible. | A `perspective` argument on `synthesize_pota`: fade station 0, drop or attenuate hunters at random. |
