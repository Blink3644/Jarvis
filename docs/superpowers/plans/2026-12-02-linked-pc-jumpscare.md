# Jumpscares on a linked PC: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Send a picture (+ optional short sound) from Settings > Linked PCs to a paired PC, where it pops up partly see-through, click-through, closable with Esc.

**Architecture:** A generic "bulk" transfer in `core/link` (many ≤16 KB messages on one authenticated connection, limits checked before data is accepted). Media prep/checks in `pc/jumpscare.py` (pure, testable). Display in `core/ui/scare.py` on the overlay's Tk thread using the existing layered-window code. Registry gets a `play_sound` hook like `announce`.

**Tech Stack:** Python 3.11, websockets 17, Pillow 13, miniaudio, numpy, pynput, customtkinter.

**Spec:** `docs/superpowers/specs/2026-12-02-linked-pc-jumpscare-design.md`

## Global Constraints

- Sizes: `"small" | "medium" | "fit"`. Order small < medium < fit. Receiver cap default `"medium"`, volume default `40`.
- Image on the wire: PNG only, longest side ≤ 1600 px, ≤ 4 MB (4 * 1024 * 1024 bytes). Sound: PCM WAV mono 16-bit 24 000 Hz, ≤ 5 s, ≤ 400 KB.
- Bulk: chunk data base64 ≤ 12 000 chars per message; total per transfer ≤ 5 MB; whole transfer within 20 s; part names fixed per type (`image`, `sound`).
- See-through: 0–80 (%), default 30. Cooldown 30 s between accepted scares (any PC). Show ~4 s, fade in 120 ms, fade out 400 ms.
- New permission `jumpscare`, **off by default**. Never changeable by voice or by a peer.
- Nothing received is written to disk, logged (beyond type + peer name), or sent to the AI.
- All drawing anti-aliased (Pillow LANCZOS, 2× supersampled corner mask). No graphics card needed.
- `core` never imports `pc/` or `minecraft/`.

## Review Focus

1. A peer that declares small parts then sends more bytes than declared → must be dropped mid-stream (test in Task 2).
2. A peer that stalls mid-transfer (slowloris) → connection dropped at 20 s, next scare still works (Task 2).
3. A crafted PNG whose header says 1600×1600 but zlib data inflates hugely / is truncated → refused cleanly, no crash (Task 3).
4. Fully transparent or palette PNG with tRNS → keeps transparency after RGBA conversion (Task 3).
5. Peer sends a scare while the receiver's sound limit is 0 → picture shows, no sound plays (Task 4).

---

### Task 1: Message types, permission and per-peer scare limits

**Files:**
- Modify: `jarvis/core/link/messages.py` (SCHEMAS)
- Modify: `jarvis/core/link/peers.py` (PERMISSIONS, Peer fields, PeerStore)
- Test: `tests/test_link.py`

**Interfaces:**
- Produces: message types `bulk_begin {for_type:(str,32), part:(str,16), bytes:(int, 5*1024*1024), sha256:(str,64)}`, `bulk_chunk {data:(str,12000)}`, `jumpscare {size:(str,8), see_through:(int,80)}`.
- Produces: `PERMISSIONS["jumpscare"] = "Jumpscares: let it pop up pictures on my screen"`, default False.
- Produces: `Peer.scare_max_size: str = "medium"`, `Peer.scare_volume: int = 40`; `PeerStore.set_scare_limits(device_id, max_size: str | None = None, volume: int | None = None)` (validates: size in the three names, volume clamped 0–100; saves).

- [ ] Step 1: tests `test_jumpscare_off_by_default` (new Peer: `allows("jumpscare") is False`), `test_scare_limits_round_trip` (set "fit"/75, reload store, values kept; bad size raises ValueError; volume 150 → 100), `test_bulk_messages_schema` (make/parse round trip; `bulk_chunk` data of 12 001 chars refused).
- [ ] Step 2: run `pytest tests/test_link.py -k "jumpscare or scare_limits or bulk_messages" -q` → FAIL.
- [ ] Step 3: implement. Loading an older peers.json without the new fields uses the defaults; unknown size strings on load fall back to "medium".
- [ ] Step 4: run again → PASS; run whole `tests/test_link.py` → PASS.
- [ ] Step 5: commit `Link: jumpscare message types, permission and per-PC limits`.

### Task 2: Bulk transfer in the link

**Files:**
- Modify: `jarvis/core/link/transport.py`
- Test: `tests/test_link.py`

**Interfaces:**
- Consumes: Task 1 types.
- Produces: `Link.on(type_, permission, fn, parts: dict[str, int] | None = None, ready=None)`. With `parts` (name → max bytes) the type is bulk-only: `fn(peer, body, blobs: dict[str, bytes])`. `ready(peer) -> str | None` returns an error code (e.g. `"busy"`, `"muted"`) to refuse before any data.
- Produces: `Link.send_bulk(device_id, t, body, parts: dict[str, bytes]) -> tuple[str, dict]` (blocking, timeout 45 s), raising `LinkError` with the plain messages used by `_request`; plus code `busy` → "{name} just had one. Wait a few seconds between scares." and `unknown_type` → "Update Jarvis on {name} to use this."

Protocol on one connection after auth: for each part, client sends `bulk_begin`, server answers `ok` or `error`; client then sends ceil(bytes/9000) `bulk_chunk`s with no answers. After the last part the client sends the final request (`t`, body); server answers with the handler's reply. On the first `bulk_begin` the server checks, in order: handler exists for `for_type` and has `parts` (else `unknown_type`), `peer.allows(perm)` (else `not_allowed`), `ready(peer)` (else its code). For every `bulk_begin`: part name in `parts`, not already received, `bytes ≤ parts[name]`, running total ≤ 5 MB (else `bad_message`). Chunks: valid base64, received total never exceeds declared bytes; on completion sha256 must match. Final message type must equal `for_type`. Whole exchange under `asyncio.timeout(20)`. One bulk transfer at a time across all peers (`busy`). A plain (non-bulk) request for a bulk-only type → `bad_message`.

- [ ] Step 1: tests using the `pcs` fixture and a fake handler registered with `parts={"image": 50_000, "sound": 10_000}`:
  - `test_bulk_success` — 30 000-byte image + 5 000-byte sound arrive byte-identical, reply `ok`.
  - `test_bulk_permission_off_refused_before_data` — permission off → LinkError "doesn't allow"; handler never called.
  - `test_bulk_ready_refusal` — ready returns "busy" → LinkError mentions "Wait".
  - `test_bulk_declared_too_big`, `test_bulk_more_bytes_than_declared` (raw client writing extra chunk), `test_bulk_bad_sha`, `test_bulk_unknown_part`, `test_bulk_duplicate_part` → handler never called, `error`.
  - `test_bulk_stalled_sender_times_out` (monkeypatch timeout to 0.5 s; raw client stops after one chunk; a following good transfer succeeds).
  - `test_bulk_type_as_plain_request_refused`.
  Raw-client tests reuse the auth steps from `_request` via a small test helper.
- [ ] Step 2: run `pytest tests/test_link.py -k bulk -q` → FAIL.
- [ ] Step 3: implement `_receive_bulk(ws, peer, first_body) -> (t, body, blobs)` and `_request_bulk(peer, t, body, parts)`; dispatch passes blobs to fn via `run_in_executor`.
- [ ] Step 4: run `-k bulk` → PASS; whole `tests/test_link.py` → PASS.
- [ ] Step 5: commit `Link: bulk transfer (pieces on one connection, limits checked first)`.

### Task 3: Media prep (sender) and checks (receiver)

**Files:**
- Create: `jarvis/pc/jumpscare.py` (media part)
- Create: `tests/test_jumpscare.py`, fixtures generated in-test with Pillow/numpy (no binary files needed); a tiny mp3 fixture `tests/fixtures/jumpscare/beep.mp3` (≤ 20 KB) for decoding.

**Interfaces:**
- Produces: `prepare_image(path) -> bytes` (PNG, RGBA kept, EXIF-rotated, first frame, ≤1600 px, ≤4 MB by shrinking 0.8× steps); `prepare_sound(path) -> bytes` (miniaudio decode → mono int16 24 000 Hz, cut to 5 s, WAV); `read_image(data: bytes) -> PIL.Image` (RGBA) and `read_sound(data: bytes) -> np.ndarray` (int16), both raising `BadMedia(ValueError)`; `SIZES = ("small", "medium", "fit")`; `effective_size(sent: str, cap: str) -> str`.
- `read_image`: must start with PNG signature; `Image.open(BytesIO(data), formats=["PNG"])`; reject w/h > 1600 or < 1 before `load()`; reject `getattr(img, "n_frames", 1) > 1`; wrap load in `warnings.catch_warnings` + catch `Image.DecompressionBombError`, `OSError`, `SyntaxError`, `ValueError` → BadMedia; return `img.convert("RGBA")`.
- `read_sound`: `wave.open`; require nchannels 1, sampwidth 2, framerate 24000, nframes ≤ 5*24000, len(data) ≤ 400 KB; any `wave.Error`/`EOFError` → BadMedia.

- [ ] Step 1: tests: `test_prepare_big_jpeg_shrinks` (4000×3000 → longest 1600, PNG signature), `test_prepare_keeps_transparency` (RGBA PNG with alpha 0 corner → still 0 after prepare + read_image), `test_palette_png_with_trns_keeps_alpha`, `test_prepare_noise_image_under_4mb` (1600×1600 random noise ends ≤ 4 MB), `test_read_image_refuses` parametrized over: JPEG bytes, PNG 1601×10, animated PNG (2 frames), truncated PNG (first 200 bytes), PNG with header 1600×1600 but IDAT replaced by a 50 MB-inflating zlib stream (refused or decoded without exceeding 1600×1600 — never a crash), random bytes; `test_prepare_sound_mp3_cut_to_5s` (repeat the beep beyond 5 s → nframes == 120000 max, rate 24000); `test_read_sound_refuses` over stereo, 8-bit, 44100 Hz, 6 s, not-WAV; `test_effective_size` table (fit/medium → medium, small/fit → small, fit/fit → fit).
- [ ] Step 2: run `pytest tests/test_jumpscare.py -q` → FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: → PASS.
- [ ] Step 5: commit `Jumpscare: picture and sound prep and safety checks`.

### Task 4: Receive handler, sending, and wiring

**Files:**
- Modify: `jarvis/pc/jumpscare.py` (handler + send + register)
- Modify: `jarvis/core/registry.py` (add `self.play_sound: Callable[[np.ndarray], None]` default no-op logger, next to `announce`)
- Modify: `jarvis/__main__.py` `wire_front_end` (`ui_event "jumpscare"` → `ui.jumpscare(**data)`; `registry.play_sound = va.speaker.play_now` when va)
- Modify: where `link_tools.register` is called (same place) to also call `jumpscare.register(registry, cfg)`
- Test: `tests/test_jumpscare.py`

**Interfaces:**
- Consumes: Task 2 `link.on(..., parts=, ready=)`, `link.send_bulk`; Task 3 functions.
- Produces: `make_handler(registry, clock=time.monotonic) -> (ready, handle)`; `send_jumpscare(device_id, image_path, sound_path: str | None, size: str, see_through: int) -> str` (plain result line for the settings card, never raises); `register(registry, cfg)` registers `link.on("jumpscare", "jumpscare", handle, parts={"image": 4 MB, "sound": 400 KB}, ready=ready)`. No voice tool.
- `ready`: `"muted"` if `registry.is_muted()`, `"busy"` if < 30 s since last accepted scare. `handle`: read_image (BadMedia → `error bad_message`), read_sound if present (BadMedia → picture only), size = effective_size(body size if valid else "medium", peer.scare_max_size), see_through clamped 0–80; scale sound by `peer.scare_volume/100` (int32 math, clip to int16; skip when 0); call `registry.ui_event("jumpscare", {"image": img, "size": size, "see_through": st})` and `registry.play_sound(pcm)`; stamp cooldown; log only `"jumpscare from %s"`.

- [ ] Step 1: tests (pcs fixture, fake registry capturing ui_event/play_sound): `test_scare_end_to_end` (transparent PNG + WAV arrive; ui_event got RGBA image with alpha preserved, size capped to receiver "medium" when sender asked "fit"); `test_scare_volume_limit` (peer volume 50 → max abs sample halved ±1; volume 0 → play_sound not called); `test_scare_cooldown` (second within 30 s → send_jumpscare returns text containing "Wait"; with fake clock +31 s → ok); `test_scare_muted_refused`; `test_scare_off_by_default` (no permission change → "doesn't allow"); `test_bad_sound_still_shows_picture`; `test_send_jumpscare_unreadable_file` (returns plain "couldn't open that picture" text). Safety: add to `tests/test_safety.py` that no registered tool name or description mentions "jumpscare"/"scare" settings (no voice tool exists).
- [ ] Step 2: run → FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run `pytest tests/test_jumpscare.py tests/test_safety.py tests/test_link.py -q` → PASS.
- [ ] Step 5: commit `Jumpscare: receive, send and wiring`.

### Task 5: The pop-up window

**Files:**
- Create: `jarvis/core/ui/scare.py`
- Modify: `jarvis/core/ui/overlay.py` (add `def jumpscare(self, image, size, see_through)` that `call`s scare display on the Tk thread), `jarvis/core/ui/app.py` FrontEnd (`def jumpscare(self, image, size, see_through)` → overlay)
- Test: `tests/test_ui_scare.py`

**Interfaces:**
- Produces: pure `scare_rect(img_w, img_h, screen: tuple[int,int,int,int], size) -> tuple[int,int,int,int]` (x, y, w, h; aspect kept; small = height ≤ 15 % of screen height, top-right with 24 px margin; medium = fits in 40 % of screen width and height, centred; fit = fits the whole screen minus 24 px margins, centred; never upscales more than 2×); `render(img, w, h, see_through) -> Image` (RGBA; LANCZOS resize; corner radius = 4 % of min(w,h), mask drawn at 2× then LANCZOS down; alpha = img alpha × mask × (100 − see_through)/100); `class ScareWindow(root)` with `show(img, size, see_through)` and `close()`.
- Window: Toplevel, overrideredirect, topmost, toolwindow (no taskbar), no focus, layered + click-through (reuse `overlay._clickthrough`), on the monitor with the foreground window (use the same monitor helper the overlay uses for `_desktop`). Fade via `layered.update(hwnd, frame, alpha)` steps every 30 ms. A new scare replaces the current one. Esc: `pynput.keyboard.Listener` started on show, stopped on close (watch only, `suppress=False`), its callback calls `root.after(0, close)`. Non-Windows: log and do nothing.

- [ ] Step 1: tests: `test_scare_rect_sizes` (1920×1080 screen, 1600×900 image: small h ≤ 162 and x+w == 1920−24; medium w ≤ 768 and h ≤ 432 centred; fit w == 1872); `test_scare_rect_tiny_image_not_upscaled_over_2x`; `test_render_keeps_transparent_pixels` (alpha-0 pixel stays 0); `test_render_see_through` (opaque centre pixel alpha ≈ 255×0.7 for 30); `test_render_corners_soft` (corner pixel alpha 0, a pixel on the curve between 1 and 254: anti-aliased).
- [ ] Step 2: run `pytest tests/test_ui_scare.py -q` → FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: → PASS.
- [ ] Step 5: commit `Jumpscare: smooth see-through pop-up, Esc closes`.

### Task 6: Settings cards on the Linked PCs page

**Files:**
- Modify: `jarvis/core/ui/linked_pcs_page.py`
- Test: `tests/test_link.py::test_linked_page_builds_with_fake_widgets` (extend)

**Interfaces:**
- Consumes: `jumpscare.send_jumpscare`, `PeerStore.set_scare_limits`, `ScareWindow`/`FrontEnd.jumpscare` for Preview — the page must not import `pc/` directly: `pc/jumpscare.register` sets `link.scare_sender = send_jumpscare` and the page calls `getattr(link, "scare_sender", None)` (card hidden when None).
- "Send a jumpscare" card as in the mockup: Send to (paired PCs menu), Choose picture… (filedialog, image types) with a smoothed thumbnail, Choose sound… / Clear (audio types), Size segmented (Small / Medium / Fit to screen), See-through slider 0–80, Preview here, Send jumpscare (runs in a thread, result via `_later` → `_say`). Hint: "Only works if the other PC turned on Jumpscares for this PC. Exclusive-fullscreen games can hide it; borderless works. No graphics card needed."
- Per peer under the jumpscare switch (shown when on): "Biggest size allowed" segmented, "Sound volume limit" slider 0–100 → `set_scare_limits`.

- [ ] Step 1: extend the fake-widget test: card builds; `_set_scare_limits("d1", "fit", 80)` stored; `_send_scare()` with no picture says "Choose a picture first".
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: run `pytest tests/test_link.py -q` → PASS.
- [ ] Step 5: screenshot the page in both themes off-screen if the existing screenshot helper allows (as earlier menu work did) and check edges zoomed in.
- [ ] Step 6: commit `Jumpscare: settings cards`.

### Task 7: Docs and manual tests

**Files:** `MANUAL_TESTS.md` (new numbered test with `Added: 2026-12-02`: two PCs, turn on the switch, send big/small/transparent PNG with a sound, check fade, Esc, clicks pass through in a borderless game, volume limit, cooldown message, switch off refuses), `NOTES.md` (Link section: bulk transfer + jumpscare), `README.md` (one line under Linked PCs).

- [ ] Step 1: write them. Step 2: run the full suite `pytest -q` once → PASS. Step 3: commit `Jumpscare: docs and manual test`.
