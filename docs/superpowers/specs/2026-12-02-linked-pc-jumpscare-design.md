# Jumpscares on a linked PC (design, 2026-12-02, approved by the owner)

## Intent

A prank. From Settings > Linked PCs, you send a picture (and optionally a short sound) to another paired
Jarvis PC in the house. It pops up there instantly, partly see-through, like a jumpscare. The sender can
choose a smaller size so it's less distracting (for example while the other person is gaming).

It builds on Jarvis Link v1 (`docs/jarvis-link-design.md`, presence + intercom).

## Owner decisions (2026-12-02)

- It's a prank: **no warning and no "accept?" box** for each scare.
- Picture is partly see-through; the sender picks the size and the see-through level.
- **Biggest size = fit to screen** (as large as fits the receiver's monitor, aspect ratio kept).
- **Pictures with their own transparency (PNG/WebP alpha) must work**: transparent areas stay
  transparent, on top of the see-through level.
- Optional sound. **The receiver sets the sound volume limit.**
- **Clicking does not remove it**: clicks pass through to whatever is underneath. **Esc closes it.**
- Send fresh each time, in small pieces over the existing link (option A below). Nothing is saved on
  the receiving PC.
- **Nothing malicious can come through** (see Safety).
- Mockup approved: `/mnt/project-files/jumpscare/mockup.png` (project files).

## Goals / non-goals / anti-goals

- Goals: instant, smooth (anti-aliased, rounded corners), partly see-through pop-up; works in borderless
  and windowed games; runs on any PC (no graphics card needed).
- Non-goals (for now): sending by voice; animated GIF/video; scare "packs" saved on the other PC.
- Anti-goals: anything a hostile or buggy peer could use to run code, crash Jarvis, fill the disk or
  memory, trap the user (can't be closed), or blast sound louder than the receiver allowed.

## Approaches considered

- **A. Send fresh each time, in pieces (chosen).** Sender shrinks and re-encodes, sends over one
  authenticated link connection as many small messages. Receiver keeps it in memory only.
- B. Scare packs sent ahead and saved on the receiver: instant, but leaves files on their PC and needs
  pack management. Rejected by the owner.
- C. Raise the 16 KB message limit: least code, but weakens the guard on every link message. Rejected.

## How it works

### Sender (your PC)

- New card **"Send a jumpscare"** on the Linked PCs page: Send to (paired PC), Picture (Choose picture…,
  thumbnail), Sound (optional, Choose sound…, Clear), Size (Small / Medium / Fit to screen), See-through
  (0–80 %, default 30 %), **Preview here**, **Send jumpscare**. Result line: "Sent to Sam's PC", or a plain
  error ("Sam's PC hasn't turned on jumpscares from this PC", "Sam's PC needs a Jarvis update for this",
  "Wait a few seconds between scares").
- Picture prep: open with Pillow (any format Pillow reads; first frame only), apply EXIF rotation,
  convert to RGBA (keeps transparency), shrink so the longest side is at most **1600 px** (LANCZOS),
  save as **PNG**. If the PNG is over **4 MB**, shrink by steps until it fits.
- Sound prep: decode with `miniaudio` (already shipped; mp3/wav/ogg/flac), mix to mono, resample to
  **24 000 Hz** (the speaker output rate), cut to **5 s**, write **16-bit PCM WAV** (≈240 KB max).
- Preview plays it on this PC through the same display code, so what you see is what they get (except
  their own size and volume limits).

### Transfer (link)

Today each link connection carries one request of one message (≤ 16 KB). Add a **bulk transfer** in
`jarvis/core/link/` that stays generic (core never knows about jumpscares):

- After auth, the client sends `bulk_begin {for_type, parts: [{name, bytes, sha256}, …]}`.
  The server looks up the handler for `for_type` and **checks permission and the handler's own
  "ready?" check (cooldown, mute, one at a time) before accepting any data**, else replies `error`.
- Then `bulk_chunk {data}` messages (base64, each message still ≤ 16 KB), then the final request
  message (`jumpscare {size, see_through}`), which the handler gets together with the assembled parts.
- Limits enforced on the server: total ≤ declared ≤ **5 MB**, per part limits (image 4 MB, sound
  400 KB), max 2 parts, part names from a fixed list per type, sha256 must match, whole transfer within
  **20 s**, one bulk transfer at a time per PC, counts as one request for the per-IP rate limit.
  Anything off → drop the whole thing, reply `error`, log type + peer only.
- New message types and the new permission `jumpscare` (**off by default**) go in `messages.py` /
  `peers.py`. An older Jarvis answers `unknown_type` → sender shows "needs a Jarvis update".

### Receiver (their PC)

- Per paired PC on the Linked PCs page: **"Jumpscares: let it pop up pictures on my screen"** (off),
  and under it **Biggest size allowed** (Small / Medium / Fit to screen, default Medium) and **Sound
  volume limit** (0–100 %, default 40 %). These are receiver settings in `peers.json` per peer, changed
  only in the settings window (never by voice, never by a peer).
- Accept rules: permission on, Jarvis mic not muted, no scare showing, at least **30 s** since the last
  one from any PC.
- Display: size = min(sender's size, receiver's cap). Small ≈ 15 % of screen height in the top-right
  corner; Medium ≈ 40 % centred; Fit to screen = largest that fits the monitor with the focused window,
  aspect kept. Drawn with Pillow (LANCZOS resize, 2× supersampled rounded-corner mask), shown with the
  existing per-pixel alpha layered window (`core/ui/layered.py`): pixel alpha = picture alpha × corner
  mask × (1 − see-through). Topmost, no focus steal, **click-through** (`WS_EX_TRANSPARENT`), not in the
  taskbar. Quick fade in (~120 ms), stays ~4 s, fades out (~400 ms).
- **Esc closes it**: a pynput key listener that only watches (never blocks the key from the game),
  active only while a scare is showing.
- Sound: WAV read with Python's `wave` module only (no codec on the receiving side), samples scaled to
  the volume limit with numpy (hard clip after scaling), played on the selected speaker through the
  existing speaker output.
- Never saved to disk, never sent to the AI, never logged beyond "jumpscare from <peer>".
- Exclusive-fullscreen games may hide it (like screenshots); borderless/windowed works. Say so in
  `MANUAL_TESTS.md` and the card's hint.

## Safety ("nothing malicious can come through")

1. Only paired PCs (pinned certificates, existing), only with the receiver's `jumpscare` switch on.
2. Permission, cooldown and size limits are checked **before** any data is accepted.
3. Hard byte limits at every level; WebSocket max message size stays 16 KB; transfer deadline 20 s.
4. **Picture**: only PNG is accepted. Check the PNG signature, open with
   `Image.open(buf, formats=["PNG"])`, check width/height ≤ 1600 **before** decoding pixels (stops
   decompression bombs), require a single frame, then decode, convert to RGBA and re-draw ourselves.
   Text chunks/metadata are ignored. Any Pillow error → dropped.
5. **Sound**: only plain PCM WAV via the `wave` module; must be mono, 16-bit, 24 000 Hz, ≤ 5 s;
   anything else → dropped (picture still shows).
6. Nothing from the transfer is written to disk, run, opened by another app, or passed to the AI;
   there's no field that can carry a URL, path or command.
7. The receiver can always: turn it off per PC, press Esc, mute Jarvis's mic to block scares.
8. Volume is capped on the receiver by its own setting, whatever the sender sends.
9. No voice tool can change these switches (`tests/test_safety.py` covers it like the other link permissions).

## Tests (CI, offline)

Bulk transfer between two in-process link objects on 127.0.0.1: success; permission off refused before
data; oversize declared / oversize actual; bad sha256; extra part; slow transfer timeout; cooldown;
muted. Image checks: non-PNG, PNG over 1600 px, animated PNG, truncated PNG, decompression-bomb PNG,
transparent PNG keeps its alpha. WAV checks: wrong rate/width/channels, too long, not WAV. Sender prep:
big JPEG shrinks to ≤ 1600 px and ≤ 4 MB, transparent PNG keeps alpha, mp3 → 5 s WAV. Size maths
(sender size vs receiver cap, fit to screen). Safety test: no voice tool touches `jumpscare` settings.

## Left to the builder

Exact class/function names, how the bulk handler is registered (`link.on_bulk(...)` or an option on
`link.on`), the Small/Medium percentages after seeing them on screen, and card layout details within
the mockup.

## Addition (2026-12-03, owner-approved mockup `saved_scares_mockup.png`)

- **Saved scares** on the sender PC: name, picture, optional sound, size, see-through, favourite star. Stored
  prepared (PNG/WAV) in `%APPDATA%/Jarvis/scares/`; still sent fresh each time. Added/edited/starred/deleted in
  Settings only, also by **dragging files** from File Explorer onto the card (`tkinterdnd2`; optional).
- **"Call it" name** per paired PC on the sender side ("Carsen"), used by voice.
- **Voice** (owner asked for it, replacing "not by voice" above): "jumpscare Carsen with Foxy", "scare Carsen
  with a random favourite", "scare Carsen", "which scares do I have?". The receiving PC's switch and limits
  still apply. No voice tool saves, deletes or changes scares, permissions or limits.
