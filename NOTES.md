# Jarvis — current state

**Stage A1 confirmed by user (2026-11-17). Stage A2 confirmed by user (2026-11-17, via VB-Cable mic; occasional slowness = main model stalls). Stage A3 confirmed by user (2026-11-17). Stage A4 confirmed by user (2026-11-17); custom wake-word training built 2026-11-17, waiting for the user's test. Stage A5 (Calendar + ClickUp) built 2026-11-17, waiting for the user's test (A5_CHECKLIST.md). Stage A8 (Gemini Live, experimental, off by default) built 2026-11-17, waiting for the user's test. Stage A6 (setup.bat, run.bat, make_zip.bat, README) built 2026-11-18; clean install tested (238 pass in fresh copy); pushed to https://github.com/Blink3644/Jarvis (public, `origin`, branch main) 2026-11-18. A7 (in-app updater) confirmed by user 2026-11-18 (real release). "Clip that" (real OBS) and Groq provider confirmed by user 2026-11-18.**

- Run: `console_test.bat` (or `.venv\Scripts\python -m jarvis`; `--text` = typing only). Tests: `.venv\Scripts\python -m pytest -q` (421 tests).
- CI: `.github/workflows/tests.yml` runs pytest on windows-latest (Python 3.12) for every PR and push to main. First run 2026-12-01: 418 pass, 3 skipped (listen loopback: runner has no audio output device; 2 settings-window tests: Tk sometimes fails to read init.tcl on the runner, "No error", the other Tk tests in the same run pass).
- SDK `google-genai` 3.4.0. Models (checked 2026-11-17): main `gemini-3.8-flash`, backup `gemini-3.5-flash-lite`.
  `gemini-2.5-*` deprecated from 2026-12-01. Daily quota reset = midnight Pacific. `daily_limits`: main 20/day confirmed from a real 429 (quotaValue 20, 2026-11-17); lite 1000 still a guess.
- A1 verified live: bad key message, key redacted in log, tool call, 503 -> backup model.

## Handover (2026-11-18)
- Code is on GitHub: https://github.com/Blink3644/Jarvis (`origin`, main tracks origin/main). Push after each commit.
- `dist\Jarvis-0.1.0.zip` built; the user publishes Release `v0.1.0` with it attached (README bottom). Check the
  repo's Releases page shows it before starting A7.
- Waiting for the user's tests: A5 checklist, A8 Live mode, wake-word mishearing fix, custom wake word (don't ask).
- A7 updater: `jarvis/core/updater.py` checks Blink3644/Jarvis releases (once a day at startup + About tab button), verifies, then runs the installed `update.ps1 -Auto` (rollback if the new version exits within 20 s). Uses GitHub's source zip if no zip is attached. Refuses releases whose files' __version__ != tag. Dev copies (.git) can't self-update. Stopgap built 2026-11-18: update.bat/update.ps1 in the zip (manual unzip + double-click, tested on a fake install). v0.1.1 = AQ. Gemini key fix + update.bat.
- Weekly usage cap 92%.
- Polish pass (branch `polish-settings-messages`, 2026-11-18): settings wording (Remove / Move up / Move down /
  "Run without asking" / provider "Understands:" / Minecraft "not built yet"); limit and server errors are
  provider-neutral when non-Gemini providers are set up ("All my AI providers are out of requests..."); the
  system prompt now asks for answer-first replies, spoken-style numbers, no URLs read aloud and short action
  confirmations (`jarvis/core/personality.py`). New `spotify_volume` tool (Spotify Web API `/me/player/volume`,
  Premium): "music/Spotify volume" goes to it, PC volume tools say so; topic `music_volume`. Still to polish: README/first run. Done 2026-12-01: tray "Move on-screen panel"; removed the unused overlay `split_summary`/`show_full` (long replies use `spoken_sentence_limit` in assistant.py) and the stray `spoken_sentence_limit_placeholder` config key.
- Faster first reply (branch `faster-first-reply`, 2026-11-22): the slow first reply in the 2026-11-17 log was mostly `spotify_play` waiting up to 15 s for a closed Spotify to appear. Now it opens Spotify at the start (says "Opening Spotify, one moment." via `registry.announce`), searches while it starts and polls every 0.5 s. `registry.warm_ups` run once in background threads at startup (Gemini client, Spotify token). Every tool call logs `tool <name> took N.Ns` for future slowness checks. NOT verified on a real PC.
- Spotify 403s (2026-11-22, on main): `forbidden_message` in `jarvis/pc/spotify.py` reads Spotify's error body and says "needs Premium" (reason PREMIUM_REQUIRED) or "isn't on the Jarvis Spotify app's user list" (Development Mode allowlist, max 5, developer dashboard > User Management); unknown 403s name both. Logs the reason. A friend with Premium was told "needs Premium" because they weren't on the list.

## Hardware notes in Settings (2026-12-01) — `HARDWARE_NOTES` / `HARDWARE_SUMMARY` in `jarvis/core/ui/settings_window.py`
- Owner's rule: any option that needs specific hardware (AMD/NVIDIA/any graphics card) says so next to the setting. A new option that needs hardware adds a key to `HARDWARE_NOTES` and calls `self._hw(page, key)` under it; add a row to `HARDWARE_SUMMARY` (About page) too.
- Audit result: options that want a graphics card: "Use graphics card for speech" (DirectML: any DirectX 12 card, AMD/Intel/NVIDIA, ~2 GB VRAM, no CUDA), the Ollama (local) provider and the "Local backup brain" (6 GB+ VRAM; CPU fallback, slow). "Write out speech on this PC" uses the card only if GPU speech is on. OBS clips use the GPU encoder if OBS is set to it. Everything else (faster-whisper on CPU int8, openWakeWord ONNX on CPU, overlay, screenshots, PC-audio loopback, cloud AI and Live mode) runs on any PC, and the notes say so.
- The lines are grey and searchable ("graphics", "GPU", "DirectX" find them). The Jamaican voice option carries its own note in that feature's branch.

## Look of the menus (2026-12-01) — `jarvis/core/ui/style.py`
- One palette for every customtkinter window: `style.apply_theme(ctk)` (called in `SettingsWindow.__init__`) loads the built-in "blue" theme and swaps in the Jarvis colours (accent = a deeper HUD cyan, so white button text stays readable). Colours are (light, dark) pairs. Button kinds: default = main action (accent), `**style.SECONDARY` (outlined), `**style.DANGER_BUTTON` (red, delete only), `**style.ROUND_HELP` (the "?").
- Settings pages: `_header` (title + `PAGE_INFO` line) is added by `_build`; group settings with `s = self._section(page, "Title")` and fill `s`. `_menu` / `_entry` / `_check` put the name on the left and the control on the right (`_field`); `_check` is an on/off switch now (still a BooleanVar). Hint lines: `_label(..., color="gray60")` (small, muted); warnings: `color="orange"`.
- `_dialog` replaces Windows' message boxes (help "?", "Are you sure?", update confirm) so they match; `_ask_yes` uses it.
- Screenshots are made on Linux with Xvfb (fonts differ a little from Windows). NOT verified on a real PC: MANUAL_TESTS 15.

## First-time setup guide (2026-12-02) — `jarvis/core/ui/setup_guide.py`, `tests/test_setup_guide.py`
- Opens at startup instead of Settings when no usable AI key is saved (same check as before in `App.run`; `App.open_setup_guide`). 4 steps: name/personality/replies; AI (Gemini by default, "Use a different AI instead" offers `OTHER_AIS` from `providers.PRESETS`, Test lists the provider's models into a Model box); mic (live level bar, "Try Hey Jarvis" through hook `test_wake(report_to)`; picking a mic switches to it at once via hook `use_mic`); home city + start with Windows.
- Rules are plain functions: `step_problem(step, choices)` (what blocks Next) and `apply_choices(cfg, choices)` (new cfg + provider id for the key). Another AI is put first in `providers` with the picked model; the Gemini entry stays as a spare (skipped while it has no key). Keys go through `secrets`. "Set up later" or closing the window opens Settings, like before.
- Always drawn in the standard colours (`style.use_palette(None)`), whatever Settings theme is picked. Ollama's note says it wants a strong PC and runs faster with an AMD or NVIDIA card.
- NOT verified on Windows: the window on a real PC, the wake test and level bar with a real mic, a real key test.

## Extra features guide (2026-12-02) — `jarvis/core/ui/extras_guide.py`, `tests/test_extras_guide.py`
- Settings > General "Extra features guide..." (hook `open_extras`; the app closes Settings first so it can't save over the guide) and after the setup guide's Finish (switch "Show me the extra features next", on by default).
- `FEATURES` is plain data: each has a hover `tip`, a hardware tag `hw` (any/gpu/net, `HW_TAGS`) and a full `hw_text`, and either `sets` (+ `fields`) that "Turn on" writes, or a `settings_page` for things needing a sign-in/pairing (Spotify, OBS, Calendar, ClickUp, Linked PCs, custom wake word): those change nothing and Settings opens on that page after Turn on. `apply_features(cfg, picked, values, turn_off)` and `problem(feature, values)` hold the rules. The pick list starts from the current settings (`Feature.is_on`: `sets` match, or `on_check` for Settings-page features: Spotify refresh token, OBS password, calendar/clickup/link enabled, a custom wake word). Unticking a simple feature turns it off (`off` values); Settings-page features that are on show locked (turned off in Settings). Each row has ONE hover box on the row (a box per child showed two at once). "Better hearing" has "Check my PC" (`windows_gpu_names` via PowerShell Win32_VideoController + `gpu_verdict`; names only, can't check video memory).

## Hover descriptions (2026-12-02) — `jarvis/core/ui/tooltip.py`
- `tip(widget, text)`: a small box after 450 ms of resting the mouse (binds the widget's inner parts too, hides on click). Used in both guides and Settings.
- Settings: `_field(..., hover=)`; `_menu/_entry/_check` look up `HOVER[name]`, else the setting's `HELP_TEXTS` entry. Only `QUESTION_BUTTONS` (long list-style help: auto_look, history_mode, wake_sensitivity) keep a "?" button; the other help texts are hover-only. `SettingsWindow.hovers` maps caption -> text (tests).

## Settings window themes (2026-12-01) — `jarvis/core/ui/settings_themes.py`
- Setting `settings_theme` (General > Look): "standard" (default, style.py's own colours) or one theme per pop-up look in `looks.LOOKS` (hud, glass, tactical, waveform, orbit, neon, minimal). Picked when the window opens (`settings_themes.apply` in `SettingsWindow.__init__`, before `style.apply_theme`). Saving a different theme calls `SettingsWindow.restyle()`: it applies the new theme, builds a new `self.shell` frame (sidebar, bottom bar, and only the page you're on) while it's still hidden, then destroys the old shell and packs the new one, so the look swaps in one go (rebuilding all 12 pages on the visible window took seconds and painted bit by bit). The other pages wait in `self._pending` and are built one per idle tick (`_build_next_pending`), or at once by `show_page`, the search box and `collect_form` (`_ensure_page` / `_ensure_all`). Code that needs another page's widgets after a restyle must call `_ensure_page(name)` first. Every page's wrapping labels go through `autowrap()`, which wraps them at the width they really get (at most their `wraplength`), so long captions can't be cut off in themes with wider padding. Anything with a timer must stop when its page is replaced (`LinkedPage._poll` checks `sw.linked_page is self`).
- `style.use_palette(dict, button_text=, radius=, font_family=)` swaps colours into the style module (plain colour = same in light and dark) and rebuilds the button kinds and `_OVERRIDES`; `use_palette(None)` restores `style.STANDARD`. Code that reads `style.X` at build time (dialogs, "?" tests window) follows automatically.
- Per theme: `THEMES[key]` = (palette, button text colour, corner radius, font or None, box border or None); `DECOR[key]` = how `_section` boxes are dressed (`decorate_section`); `sidebar_badge` replaces the "JARVIS" name. Glass and Neon badges are drawn by the pop-up code itself (looks.py); the others by `draw_emblem`. All drawn with Pillow at 8x and shrunk (smooth), at 2x for high-DPI screens. Owner rule: never visibly pixelated.
- NOT verified on a real PC: MANUAL_TESTS 17.

## Manual test list and self-check (2026-12-03) — `MANUAL_TESTS.md`, `jarvis/core/ui/manual_tests.py`, `jarvis/core/selfcheck.py`, `jarvis/core/ui/screens_check.py`, `selfcheck.bat`, `tests/test_manual_tests.py`, `tests/test_selfcheck.py`
- Settings: "?" + "Tests to run" at the bottom left of the button bar, and Settings > About > "Show tests to run". One scrollable window: the self-check card on top, then one drop-down card per test. The file ships in the friends' zip (not export-ignored) and the updater copies it.
- MANUAL_TESTS.md format (read by `parse_tests`): `## N. Name`, `Added:`, `Time: about N minutes`, then plain lines (shown under "More info": what you need, hardware, why), then numbered steps `N. Do this. Expected: that.`. Steps starting "Extra:" go in the "More steps if you have time" fold. Keep the main steps short; reasons and background go in the info lines.
- Results (`jarvis/core/test_results.py`): Passed / Mixed / Failed on each test header, saved in `%APPDATA%/Jarvis/test_results.json` under the list's `For version:` (a new version starts empty) and logged as "manual test ...". Mixed/Failed opens "What went wrong?" (step menu, note, include self-check + log tail) and sends a filled-in GitHub issue via `feedback.issue_url("test", ...)`, labelled "feedback" like Send feedback, or copies it. Text goes through `feedback.clean` (no keys, emails or user names).
- The list is grouped into ~10 walkthroughs (one per sitting: Settings tour, Pop-up tour, Two PCs...). Add new steps to the walkthrough they belong to instead of a new test, and leave out anything the self-check covers.
- Self-check (2026-12-03): "Run self-check" in that window (hook `self_check_env` gives the running cfg, voice and link) or `selfcheck.bat` (`python -m jarvis --self-check`, logs to `selfcheck.log`, no single-instance lock). `selfcheck.CHECKS` are plain functions `check_x(env) -> Result(area, ok|problem|skip, detail, short, fix)` (short = the few words on the row, fix = what to do; the window shows problems first, working checks as one line each and the details in drop-downs), read-only and with no AI requests (keys are tested by listing models; a test greps the module for save/send calls). Hearing: edge-tts says "Hey Jarvis. What time is it?", decoded to 16 kHz, scored by a fresh `WakeWord` and transcribed by the running Transcriber (or a new one). Screens (`screens_check.start`, Tk `after` steps): opens Settings in every theme, shows each page, scrolls and stitches it with `ImageGrab`, and flags text whose label is wider than its box or the scroll area (`find_cut_off`); pop-up looks are rendered straight from `looks.py` onto a sample backdrop. Pictures go to `%APPDATA%/Jarvis/selfcheck/`. A new check: add a function to `CHECKS` (it must not change anything), plus a test.
- First run on Linux/Xvfb fonts already flagged cut-off captions (Integrations "Your own Spotify Client ID...", and several in the Tactical theme's monospace font). Not fixed yet; check what Windows shows.
- Rule in CLAUDE.md (Team workflow 5): PRs add real-PC tests there, passed tests are removed, and every version bump updates its `For version:` line (the test fails until it matches `__version__`).

## Send feedback (2026-12-01) — `jarvis/core/feedback.py`, `jarvis/core/ui/feedback_window.py`, `.github/ISSUE_TEMPLATE/feedback.yml`, `tests/test_feedback.py`
- Button in the settings window's bottom bar and "Send feedback..." in the tray menu. Builds a link to GitHub's new-issue page with the feedback form filled in; the user presses Submit there. Jarvis holds no GitHub token and never posts by itself. "Copy" gives the same text for people without a GitHub account.
- The form (`feedback.yml`) adds the "feedback" label for anyone. Query parameter names must match the form's field ids (`details`, `system`, `log`); a test checks this.
- The repo is public, so feedback issues are public. `feedback.clean()` hides keys/tokens, emails and the Windows user name in the log tail and the user's text; the log is shown (editable) before sending. Links stay under ~7.5 KB (oldest log lines dropped first).
- Claude picks up open issues labelled "feedback" in the daily polish run.

## Jarvis Link v1 (2026-12-01, waiting for a two-PC test) — `jarvis/core/link/`, `jarvis/pc/link_tools.py`, `jarvis/core/ui/linked_pcs_page.py`, `tests/test_link.py`
- Design: `docs/jarvis-link-design.md`. Built: L1 presence (`linked_pcs` tool, tray "Linked PCs" submenu, settings page) and L2 intercom (`send_intercom`). Not built: L3 remote media/lock/sleep, L4 reminders. Never: shutdown/restart, syncing.
- Off by default (`link_enabled`, `link_name`, `link_port` 47390). `__main__.start_link` + settings `apply` hook call `link.apply(cfg)`; App shutdown stops it.
- Private networks only: `discovery.private_local_ips()` runs Get-NetConnectionProfile + Get-NetIPAddress (PowerShell, no window) and the server binds only to IPv4 addresses on Private/DomainAuthenticated networks; rechecked every 60 s (also pings paired PCs then). Remote addresses outside private ranges are refused.
- Discovery: zeroconf `_jarvis._tcp.local.`, instance name = device id; props id/name/v only. "Link by address" fallback.
- Identity: `link/cert.pem` + encrypted `link/key.pem` (EC P-256), password in keyring `Jarvis/link_key_password`; lost password = new identity = pair again.
- Pairing ("click Link, type the code in the popup", 2026-12-04): PC B clicks Link next to PC A -> `request_link` makes a `HostPairing` (code shown on B, `target_id` = A's device id from A's hello) and sends A a `pair_request` (no secret, grants nothing). A stores one `LinkRequest` and calls `link.on_link_request(name)`; the app shows `ui/link_request.py` (topmost popup, 6 digit boxes). The person at A types B's code -> `accept_request` connects back to B (IP of the request + its port) and runs the unchanged SPAKE2 exchange (`_pair_with(..., expect=B's id)`). One popup at a time (`busy`), "Not now" blocks that PC for 60 s (`not_now`), requests and codes last 5 min, 3 tries per code. SPAKE2 (`spake2` 0.9) + HMAC key confirmation over both cert fingerprints. The 4-word check phrase is no longer shown (SPAKE2 + key confirmation already stop a man in the middle); `check_phrase` and `begin_pairing` stay for the tests. An older Jarvis answers `pair_request` with bad_message -> "Update Jarvis on both PCs". Pairing/permissions/removal only in settings.
- Linked PCs page: the on/off switch and "Save name" (under "Change name") save straight away (`_save_link` -> config.save + hooks apply); found PCs have Link buttons; the code box sits at the top of "PCs at home".
- Transport: websockets 17 over TLS 1.3, one request per connection. Client pins the server cert fingerprint (CA checks off on purpose); server checks the client's ECDSA signature over its nonce + server fingerprint with the cert saved at pairing. Client uses `proxy=None` (websockets would otherwise follow HTTPS_PROXY). 16 KB max, fixed types in `messages.py`, 30 connections/min per IP.
- Incoming intercom: cleaned with `core/safe_text.safe_line` (120 chars), "Message from <name>: ...", via `registry.announce`; refused while the tray mic is muted (`registry.is_muted`). Never reaches the AI or the log.
- `linked_pcs` is brings_data (peer names come from the other PC), so a side-effect tool later in that turn needs a yes.
- Checked here: 43 tests (two links on 127.0.0.1), zeroconf announce/browse on one Linux box. Not checked: two real Windows PCs, Windows Firewall prompt, the PowerShell network check, the settings page on screen (no Tk in the cloud box), tray submenu.

## Jumpscares on a linked PC (2026-12-02, waiting for a two-PC test) — `jarvis/pc/jumpscare.py`, `jarvis/core/ui/scare.py`, bulk transfer in `jarvis/core/link/transport.py`
- Design/plan: `docs/superpowers/specs/2026-12-02-linked-pc-jumpscare-design.md`, `docs/superpowers/plans/2026-12-02-linked-pc-jumpscare.md`. Owner decisions: prank (no accept box), Esc closes, clicks pass through, receiver sets size cap + volume limit, biggest size = fit to screen, transparent PNGs work.
- Permission `jumpscare` per peer, **off by default**; per-peer `scare_max_size` (small/medium/fit, default medium) and `scare_volume` (0-100, default 40) in peers.json, settings window only. No voice tool.
- Bulk transfer: `link.on(type, perm, fn, parts={name: max bytes}, ready=fn)` / `link.send_bulk(...)`. One connection: `bulk_begin` (answered ok/error; permission, `ready` (mute, 30 s cooldown) and one-at-a-time checked before any data) → `bulk_chunk`s (base64, 12 000 chars) → the request. Declared sizes, sha256, part names and a 20 s deadline enforced; 5 MB total.
- Sender re-encodes: picture → PNG ≤1600 px ≤4 MB (RGBA kept); sound → WAV mono 16-bit 24 kHz ≤5 s (miniaudio). Receiver accepts only that: PNG size checked before decoding, one frame; WAV via `wave` only. Memory only, never saved, never to the AI; log says only "jumpscare from <PC>".
- Pop-up: `ScareWindow` on the overlay's Tk thread (`Overlay.jumpscare`), Pillow render (LANCZOS, 2x corner mask), layered window, click-through, monitor of the foreground window, fade 0.12 s / show 4 s / fade 0.4 s, Esc via a watch-only pynput listener. Sound via `registry.play_sound` (speaker `play_now`).
- Settings page uses `link.extras["jumpscare_send" / "jumpscare_preview"]` (set by `pc/jumpscare.register`) so `core` doesn't import `pc`.
- Saved scares (sender PC): `jarvis/pc/scare_library.py`, `%APPDATA%/Jarvis/scares/` (scares.json + prepared `<id>.png`/`<id>.wav`, so originals can move). Favourites first; `find` is fuzzy (score >= 65, "foxie" -> Foxy); `pick_random` = random favourite, else any. Settings only (add/edit/star/delete); voice only reads.
- Voice: `jumpscare_pc(pc, scare)` (side effect; empty/"random"/"favourite" -> random favourite) and `list_scares` (read-only), topic "jumpscare"; scare names and PC "Call it" names go into STT hint words.
- "Call it" name per paired PC: `Peer.call_name` (sender side, settings only), `Peer.label`; `link_tools.find_peer` matches it and the PC's own name.
- Drag and drop: `tkinterdnd2` 0.7.0 (tkdnd via `TkinterDnD._require(win)`, then `tkdnd::drop_target register` + `<<Drop>>` bound with Tcl directly because CTk widgets aren't DnDWrapper subclasses). If it fails to load, the page works without drops.
- Checked here: unit tests (bulk transfer between two links on 127.0.0.1, hostile PNG/WAV inputs, size maths, render alpha, library, voice tools over a real link), settings page screenshots in all 8 themes under Xvfb (drop registration loads there too). Not checked: the real pop-up window, Esc, click-through, sound, real drag-and-drop and voice on Windows (manual tests 24, 25).

## Learn about me (2026-11-19) — `jarvis/pc/profile.py`, `Brain._maybe_learn`, `tests/test_pc_profile.py`
- Opt-in `learn_about_me` (Settings > General, off by default). After a conversation ends (end_conversation,
  clear, shutdown) or every `LEARN_EVERY`=8 questions, one background request to `model_fallback` extracts lasting
  facts as a JSON list into `%APPDATA%/Jarvis/profile.json` (max 80, oldest-seen dropped, near-duplicates merged).
- Safety: learns ONLY from the user's own lines (never replies/screen/audio/web), skips "off the record" lines,
  drops secret-looking facts and instruction-like strings; facts reach prompts wrapped as data, only those that fit
  the question. Tools: `what_you_know_about_me` (read-only), `forget_about_me` (destructive, confirm; "all" works).
  core stays independent: profile.py sets `registry.learner`. Not yet tried by voice on a real PC.
- Per-game facts: a fact may have `"game"` (no key = all games, so old profile.json files work). The profile
  context records the focused game per question (`note_turn`; `set_game_provider`, which register() points at
  `games.current_game`, same idea as notes' scope provider), so a fact is tagged with the game focused when the
  user said it, not when learning runs. The extraction prompt marks those lines `[while playing X]`; the model
  returns `{"fact", "game"}` objects for game-only facts, and a game it wasn't given is dropped. Context and
  `relevant_facts(query, game=)` send global facts plus the focused game's (small score bonus), never another
  game's; duplicates are checked per game. `what_you_know_about_me(game=)` takes 'current', a name, or
  'all games'. Not yet tried with a real game focused.
- Settings > "What Jarvis knows" tab: lists facts with Save (edit) / Delete, "Forget everything" (Are-you-sure
  dialog), and shows whether Learn about me is on (follows the General tick box live). Changes save at once.
  It reaches pc code only through app.py hooks `profile_facts/profile_update/profile_delete/profile_forget_all`.
  Each row has a game box ("All games" or a game name; a new name can be typed); general facts list first,
  then each game's together. `profile.update_fact(id, text, game=<keep>)` applies the add_facts rules
  (`_clean`, min 6 chars, refuses `looks_secret`, cut to `MAX_FACT_LEN`) and returns None or a plain reason;
  game "" means all games. UI only: no voice tool changes it.
  Not yet clicked through on a real PC.

## "Clip that" (2026-11-18) — `jarvis/pc/obs_clip.py`, confirmed with real OBS 2026-11-18
- Tool `clip_that`: OBS Replay Buffer via obs-websocket v5 (OBS 28+, port `obs_port` 4455, password in keyring
  `Jarvis/obs_password`). Protocol checked against obs-websocket protocol.md. No key presses (user chose OBS over
  Game Bar/NVIDIA hotkeys, which would break the no-keystrokes rule). Buffer off -> Jarvis starts it and says so.
  Settings > Integrations > OBS: port, password, Test OBS. "clip that" skips auto-look.

## Proactive briefings (2026-11-19) — `jarvis/pc/briefings.py`, `jarvis/pc/timers.py`, `tests/test_briefings.py`
- Reminders: tool `set_reminder(text, when)`; `timers.parse_when` reads "in 20 minutes", "in half an hour", "at 6"
  (next 6:00 or 18:00), "6:30 pm", "tomorrow at 9" (= 9 am). Saved to `%APPDATA%/Jarvis/reminders.json` (max 50);
  timers and alarms stay in memory. A reminder fired over 2 min late (Jarvis was off) says "While I was off...".
  `cancel_timer` and `list_timers` cover reminders too.
- `briefings.Briefings`: a daemon thread that ticks every 30 s and does nothing until a setting is on. Reads `cfg`
  live (the settings window updates it in place). `tick()` is what the tests drive.
- Calendar heads-up (`calendar_headsup`, `calendar_headsup_minutes` 1-120, default 10): needs `calendar_enabled` and
  a connected calendar; asks Google every 5 min (`google_calendar.upcoming`), timed events only, once per event.
  Titles go through `safe_title` (one line, no control chars, 80 chars) and are only spoken/shown via
  `registry.announce`, never sent to the AI.
- ClickUp heads-up (`clickup_headsup`, `clickup_headsup_minutes` 1-120, default 30; Settings > Integrations under
  ClickUp): needs ClickUp set up (`clickup.available`); asks every 5 min (`clickup.upcoming`: my open tasks with
  `due_date_gt`/`due_date_lt`), skips tasks with `due_date_time: false` (date only), once per task+due date (keys
  `cu|id|due`, same `seen` set). Names go through `safe_title`; spoken/shown only, never sent to the AI.
- Morning brief (`morning_brief`, `morning_brief_time` "HH:MM"): reuses the startup Daily brief text
  (`ui/app.brief_sources` + `greeting.daily_brief`); once a day, within an hour after the time; last date in
  `%APPDATA%/Jarvis/briefings.json` so a restart doesn't repeat it.
- `get_morning_brief` tool (read-only, `brings_data`): the same brief on request at any time, whether or not
  `morning_brief` is on; doesn't touch `briefings.json`, so the automatic brief still comes. Topic words: brief,
  briefing, rundown, catch me up, my day.
- Not yet checked on a real PC: spoken timing, the settings rows, heads-up with a real Google Calendar or ClickUp.

## Safety rules (2026-11-17) — `jarvis/core/registry.py`, `tests/test_safety.py`
- `Tool.side_effect` (default True), `Tool.brings_data`, `Tool.gate`. `registry.tainted` is set when a data tool runs or an auto-look screenshot is attached; then side-effect tools need confirm_action in a later turn.
- Secret notes: `jarvis/core/secrets.py` `looks_secret` (lenient: 'password', 'PIN', card/key shapes) -> note gets `secret`+`title`; AI sees the title only (`notes.shown_text`); settings list shows 'SECRET (local only)'; heard-text log lines are redacted. The 'Save a readable log' history file still holds what was said (user's own choice). Privacy line is at the top of the Brain/key settings tab. Not done: search-grounding taint isn't detected.
- **For the A6 README privacy note:** questions, transcripts, notes sent in prompts, Calendar/ClickUp data, and screenshots/PC audio (only when asked) go to whichever AI providers the user added (Gemini, OpenAI, Anthropic, Groq...), not just Google. Free tiers may use data for training.

## Stage A8 (Gemini Live, experimental) — `jarvis/core/voice/live.py`, state LIVE in assistant.py
- Off by default (`live_mode`). Settings > Voice: toggle, `live_model` (default `gemini-3.8-live`, GA per Google models page), `live_idle_seconds` (20).
- **Live only works on API version `v1alpha`** (`live_api_version`): v1beta and v1 give HTTP 404 at the websocket handshake (checked 2026-11-17, all model names).
- Smoke test 2026-11-17: connection + our config accepted, then 1011 "You exceeded your current quota". Google's docs (checked 2026-11-22) list `gemini-3.8-live` as the current Live model and publish no free-tier Live limit, so a free key may simply have no Live quota. The same day a Live model was typed into the *main* model box, which gave 404 on every normal request; the settings window now refuses Live-only names (`is_live_only_model`) in the main/backup boxes. NOT verified: real audio reply, latency, tool call by voice.
- Flow: wake/PTT -> LIVE: mic frames streamed (16 kHz PCM), Gemini audio (24 kHz) -> speaker.play_now. Wake word is off in LIVE (only runs in IDLE). Gemini's own VAD handles turns and barge-in (`interrupted` -> speaker.interrupt). PTT press in LIVE = cut Jarvis off. "stop" in the input transcript ends the session. Idle `live_idle_seconds` -> close, back to wake word. Mute closes it.
- Tools: same Registry; tool results sent with send_tool_response, `_media` images sent as realtime video frames. Confirmations: the input transcript is passed to registry.begin_turn at turn end / before a tool call, so a spoken "yes" works (if the transcript arrives late the model just asks again).
- Fallback: error before Gemini answered -> notice ("Google says Live mode is out of quota on this key (free keys may not include it, or today's limit is used up), so I'm using normal mode") and the audio heard so far is replayed into the normal endpointer -> whisper -> brain (any provider). Live paused 10 min after a quota error, 2 min after other errors. Error after an answer -> "Live mode dropped out".
- Known limits: with speakers (no headphones) Gemini may hear itself and cut itself off; Live requests are not counted in the usage meter.

## Stage A5 (optional integrations) — `jarvis/pc/google_calendar.py`, `jarvis/pc/clickup.py`
- Off by default. `Tool.available` (new) hides a tool from the AI and refuses calls unless on + connected, so friends never see them.
- Calendar: REST v3 via httpx, scope `calendar.events`, user's own Desktop-app OAuth client copied to %APPDATA%/Jarvis/google_credentials.json;
  sign-in via google-auth-oauthlib 1.5.0 `run_local_server(port=0)`; refresh token in keyring `Jarvis/google_calendar_token`.
  Testing-mode Google apps expire refresh tokens after 7 days (guide says how to publish). Guide: GOOGLE_CALENDAR_SETUP.md.
- ClickUp: API v2, personal token (pk_) in keyring `Jarvis/clickup_token`; first workspace used; default list picked in settings.
- add_calendar_event / create_clickup_task ask for a yes (read back date/name). Daily brief greeting adds both (app._greet extras).
- Tests use an in-memory keyring (conftest autouse) — never the real Credential Manager. NOT verified live (no real Google/ClickUp calls).

## Stage A2 (voice) — `jarvis/core/voice/`
- assistant.py state machine: idle(wake) / listen / ptt / busy(think+speak, listens only for "stop") / followup / mic_lost.
- Wake: openwakeword 0.6.0 `hey_jarvis`, ONNX. Paused while speaker busy + 0.5 s. Rules in `voice/wakegate.py`
  (pure, tested): threshold = 1 - wake_sensitivity, and the score must stay over it for `patience` frames in a row
  (2; 3 when the slider is at 0.2 or lower). Log: "wake word (score X held N frames, needs Y)".
- Wake word tuning (2026-12-04): measured with the real model on Kokoro TTS clips (8 voices x 3 commands, said in one
  breath and with a 1 s pause; 12 near-miss sentences like "Hey Travis", "Hey Charles", "Hey Javier"; white/brown
  noise, chords, gunshot and keyboard noise, alone and mixed in). Real "Hey Jarvis": 5-8 frames over 0.5 in a row.
  Near-misses: "Hey Charles" one frame at 0.91, "Hey Travis" 3 frames up to 0.97; noise alone never over 0.25.
  So a threshold can't stop one-frame spikes on speech (why friends still got false wakes at the lowest
  sensitivity); 2 frames in a row removed them with no extra misses (clean or noisy), 3 at the strict end also
  removed "Hey Travis". Tried and rejected: openWakeWord's Silero VAD gate (`vad_threshold=0.5`): no fewer false
  wakes here and 15-20 more misses in noise. Not tried: a per-user verifier model (openWakeWord
  `custom_verifier_models`), the next step if false wakes remain.
- Cut-off fix (2026-12-04): after a wake the endpointer ignores speech that starts and stops in its first 480 ms
  (`WAKE_SETTLE_MS`, `EndpointSettings.ignore_ms`). The listen beep (140 ms) picked up by the mic, plus the end of
  a drawn-out "Jarvis", counted as the command starting, so "Hey Jarvis ... (pause) ... what time is it" ended in
  the pause and the command was lost (6 of 24 clips with the beep audible; 0 of 24 after). Speech still going at
  480 ms counts (one-breath commands), and if speech only happened inside the window the turn is handed over at the
  5 s start timeout instead of dropped. Simulation: the real VoiceAssistant with real wake model + webrtcvad,
  fake mic/STT (scratch only; HF is blocked in cloud sessions, so Whisper wasn't run).
- STT: faster-whisper `base.en` local CPU int8 (free, no quota, ~0.4 s); models in %APPDATA%/Jarvis/models/whisper. Hint words -> `hotwords`.
- VAD: webrtcvad mode 3, 20 ms frames; endpoint.py (pure, tested). Follow-up needs 300 ms clear speech.
- Follow-up noise filter: `text.looks_like_noise` drops follow-up transcripts with no real words (music bleed on a
  Line In mic gave "Daaaa…": letter runs of 3+, "lalala"/"la la la la" loops, filler, punctuation, stray 1-2 letter
  bits) and goes back to idle quietly (logs "follow-up ignored"). Follow-up only; wake/PTT turns are never filtered.
  Real short replies (yes/no/stop/thanks/what?/numbers/mm-hmm) pass. Whisper's own no_speech/logprob cut is
  unchanged (both engines); no stricter follow-up threshold yet, as the log has no values to tune it on.
- TTS: edge-tts en-GB-RyanNeural (first call 1.4 s cold, ~0.6-0.8 s warm; warmed at startup) -> miniaudio decode -> sounddevice;
  pyttsx3 fallback (David) for 60 s after an edge failure.
- Jarvis's voice volume (2026-12-04): cfg `voice_volume` 0-100 (default 100), separate from the PC volume.
  `voice/volume.py` (clamp, squared gain: 50 % = -12 dB); `Speaker.loudness` scales each 50 ms block in `_play_loop`,
  so everything Jarvis plays (speech, beeps, Live replies, jumpscare sounds) follows it at once. Voice tools in
  pc/media.py: get/set/change_jarvis_volume (step 15; "speak up", "your voice"; bare "volume"/"louder" stays the PC
  volume). Settings > Voice slider applies live via hooks `set_voice_volume(p, done)` (release saves + beep) and
  `voice_volume()` (`_poll_meter` and Save pick up voice changes). "speak up"/"your voice" skip auto-look.
- Devices: WASAPI only, auto_convert; Stereo Mix / CABLE Output / loopback names filtered unless unlocked by name in cfg `allowed_virtual_mics` (user routes processed mic via VB-Cable; console `/mic N yes`, settings "Show virtual inputs"). **Every thread that opens a
  WASAPI stream must call devices.com_init() first** (else PaErrorCode -9999 WDM-KS error).
- Mic lost -> wake paused, retry every 2 s (device re-scan max every 10 s); PTT then says the mic isn't connected
  (strict reading of "only the selected mic").
- Self-test (scratch a2_selftest.py, edge-tts clips): 2 voices wake+transcribe exactly; own voice wake 0.003; "stop" works;
  hiss wake 0.33 (<0.5), no false follow-up. STT 0.3 s, backup Gemini first chunk 1.6 s, edge first chunk 0.6-1.5 s.
- Main model 503 "high demand" can take 24 s to fail -> main gets a 10 s deadline (`main_timeout_s`, server min 10 s), any server error on main goes straight to backup (no retry),
  then backup for 60 s. NOT verified: live mic, speakers, real latency (log `latency:` lines). See A2_MORNING_CHECKLIST.md.
- GPU speech (opt-in `stt_gpu`, "Use graphics card for speech", branch stt-accuracy): `gpu_stt.py` + `gpu_worker.py`.
  Whisper large-v3-turbo ONNX fp16 (HF onnx-community, ~1.9 GB) on onnxruntime-directml 1.24.4 (AMD/Intel/NVIDIA).
  Own venv in %APPDATA%/Jarvis/gpu_speech, built + downloaded in the background on first use (CPU engine meanwhile),
  because faster-whisper's `onnxruntime` overwrites the DirectML package. Worker talks over stdin/stdout; main process
  does Silero VAD (silence never reaches the GPU, else Whisper says "you"), log-mel features and token decoding.
  DirectML gotchas: use the split decoders (merged one = garbage), ORT_ENABLE_BASIC (ALL crashes), float32 I/O.
  Any error/timeout (20 s) -> CPU engine for the rest of the session. Real run (RX 7900 XT): load 2 s, 0.3-0.6 s/command.
  Not built: Groq cloud STT option (owner approved, skipped to save usage).
- Single instance: named mutex; a second launch sets event `Local\JarvisShowSettings` -> running Jarvis opens settings.

## Stage A3 (PC tools) — `jarvis/pc/`, each module has `register(reg, cfg)`, loaded by `__main__.load_modules`
- apps.py: Start Menu .lnk/.url + shell:AppsFolder (Store apps) + Steam/Epic (libraries.py) + cfg app_aliases.
  Match tiers: exact > whole word (shortest wins) > close spelling (same first letter, >=85). Else candidates.
  close_app destructive (WM_CLOSE, terminate after a wait; protected system processes refused).
- media.py (pycaw `GetSpeakers().EndpointVolume`, CoInitialize per thread), system.py (shutdown/restart fixed args, sleep
  destructive), weather.py (Open-Meteo; httpx missing -> falls back to httpx2 from google-genai), timers.py (timers/alarms in
  memory, reminders saved; see Proactive briefings; `register` returns the manager; announce via registry.announce), notes.py (notes.json, scopes, keyword context),
  routines.py (create/run/delete confirmed; steps validated, no listen/look/routine tools inside routines;
  routine names+steps go into the prompt context so "start my music" runs routine "start music" (verified live).
  after an open_app step it waits for the app window (max 20 s) + 2 s before the next step; `wait` tool for explicit pauses).
- core/game_profiles.py + games.py (foreground exe vs libraries / game_list / fullscreen heuristic, context line),
  screen.py (look_at_screen + auto-look "games"; mss.MSS; black-capture and never_screenshot checks;
  `_NON_VISUAL` skips the screenshot for volume/music wording like "turn music up 20%", "down 10%", "louder",
  otherwise the screenshot taints the turn and spotify_volume asks for a yes; logs "auto-look: screenshot attached"),
  listen.py (PyAudioWPatch loopback; only when the request asks to listen/hear/song; loopback gives no frames in silence).
  If recording or a screenshot fails, the user hears a plain line ("...The details are in the log."), never an exception name;
  listen.py's own ValueError ("No input device matching ...") is passed through as is.
- clipboard.py (added 2026-11-17, waiting for the user's test): copy_to_clipboard(text | last_answer) via ctypes Win32,
  sets the clipboard only (never pastes/types), max 20k chars, text never logged; brain sets registry.last_reply.
- Live with Gemini (backup model, startfile faked): 13 requests all correct incl. confirmations. Not verified: real
  open/close, volume set, media keys, spoken timer, in-game screenshot/auto-look, real audio, Epic.

## Stage A4 (UI) — `jarvis/core/ui/`, run `python -m jarvis --gui` (`run_gui_test.bat`, pythonw)
- app.py ties it together: overlay.py owns the only Tk thread; settings_window.py (customtkinter) is built on it via
  `overlay.call(fn)`; tray.py (pystray) own thread; FrontEnd forwards voice status to panel + tray.
- Settings layout (reorganised 2026-12-02, branch `claude/project-thread-29zl6z`): left sidebar of pages in labelled groups
  (`PAGE_GROUPS` -> `PAGES`): JARVIS = General, Look, Voice, AI, Memory & privacy; WHAT JARVIS CAN DO = PC & games,
  Screen & audio, Routines, Integrations, Linked PCs; then a line, About, Minecraft (greyed, last). Each page = its own
  builder (`_general`, `_look`, `_ai`, `_privacy`, `_screen_audio`, ...); `show_page(name)`.
  AI = one list of providers; Gemini's card holds its key box (`key_entry`, typed text kept in `_gemini_typed` across
  Move up/down redraws) and model_main/model_fallback (vars made once in `_ai`), then today's usage and Smart tools.
  Memory & privacy = privacy note, Notes (plain frame), Learn about me + "What Jarvis knows", history + Clear.
  Screen & audio = auto-look + never-screenshot, PC-audio listening lengths. Config keys and `self.vars` names unchanged.
  Search: `_label`/`_check` add (page, text) to `search_index` while building (coloured notes/warnings are skipped);
  pure `find_settings(index, query)` = every query word in the label. Typing greys pages without a hit, lights up
  matching labels and jumps to the first hit's page (stays put if the current page has one). Help: `HELP_TEXTS`
  dict + `_help(row, key)` "?" button (messagebox); `_menu`/`_check` take `help=`.
- Settings hooks: test_key (models.get, no quota; keep the Client object alive or the SDK closes it), test_wake,
  mic_level (va.tap), reopen_mic, apply (updates the shared cfg dict in place), clear_history, check_usage, tool_names.
- Mute = `va.muted` (frames dropped, PTT ignored). Long answers in reply mode "both": speak `spoken_sentence_limit`
  (3) sentences + "The rest is on screen." autostart.py = HKCU Run "Jarvis". greeting.py off/simple/brief.
- Custom wake word: voice/wakewords.py. cfg wake_model = "hey_jarvis" or a file name in %APPDATA%/Jarvis/wakewords/;
  wakewords.load() falls back to hey_jarvis if missing/broken; Save hot-swaps the model (app._swap_wake). "Import or
  remove..." (Settings > Voice) imports an .onnx made elsewhere (e.g. openWakeWord's Colab notebook), checking input
  shape [*,16,96].
- Make my own wake word (2026-12-06, owner wants least hands-on time, computer time doesn't matter):
  `ui/wake_maker.py` (3 pages: phrase + "Record my voice too", say it 20 times, progress) -> hooks
  wake_train_start/status/stop and record_takes (sets `va.take_tap` + `va.hold_wake`, so the wake word is ignored
  while recording) -> `voice/wake_train/kit.py` `Trainer` (owned by App; `resume()` at startup carries on a run saved in
  wake_training/current.json; `close()` on quit keeps it). `record.Takes` cuts mic frames into takes (energy over the
  learned room floor; 0.4-3 s kept). kit.build_kit makes %APPDATA%/Jarvis/wake_training/venv: Python 3.11 via uv
  (openWakeWord's training stack needs numpy 1.x: speechbrain 0.5 needs setuptools<81 and torchaudio 2.8 with
  set_audio_backend, acoustics needs scipy<1.15) with the pinned `PACKAGES`; bump KIT_VERSION when they change.
  `wake_train/worker.py` runs in that Python (BELOW_NORMAL priority, no window) and prints JSON progress lines. It is
  openWakeWord's own train.py recipe (piper-sample-generator v2.0.0 voices, adversarial near-misses, MIT room echoes,
  AudioSet background, ACAV100M negative features ~16 GB and validation features from Hugging Face; the owner OK'd
  these datasets). Windows fixes: piper-phonemize has no Windows wheel, so `wake_train/piper_phonemize.py` gives the
  same espeak phonemes through piper-tts; torch >=2.6 safe loading of the voice file via `safe_load.py` (pinned
  sha256), never by turning weights_only off. The user's 20 takes are copied x10 into the positives (every 5th held
  back to test the model). Skips finished steps, so a restarted run carries on. Graphics card: not used. Measured in a
  cloud 4-core run: speech making and clip prep dominate, the training loop is ~130 steps/s on the processor, so a
  graphics card would save little; AMD's ROCm PyTorch for Windows also doesn't list the RX 7900 XT and needs Python 3.12.
  Time estimate = kit.estimate_hours (calibrate CPU_HOURS_4_CORES from a real PC's report["minutes"]).
  NOT verified: a full-size run on Windows (Hugging Face downloads are blocked in the cloud).
- Moving the panel (2026-12-01): tray "Move on-screen panel" (ticked while on) -> `App.move_panel` -> `overlay.set_move_mode`. In move mode the panel isn't click-through and shows `MOVE_HINT`; double-click or right-click it ends move mode (`on_move_done` unticks the tray item). The tray tick reads `App.panel_moving`, not the overlay, because the overlay applies jobs later on its own thread. Saved `overlay_pos` is clamped to the whole desktop (all monitors, `GetSystemMetrics` virtual screen) so an unplugged monitor can't lose the panel (`overlay.clamp_pos`). The process is made per-monitor DPI aware (`overlay.make_dpi_aware`, mode 2) before the first Tk window: customtkinter does the same when Settings first opens, and before 2026-12-04 a spot saved after that (real pixels) came back at a different place on the next start (scaled pixels). The settings window and guides save a copy of cfg taken when they opened, so the `apply` hook keeps the live `app.PANEL_KEYS` (`overlay_pos`, `overlay_widths`) instead of that copy and re-saves. While a drag is in progress `_place` only resizes, so a reply arriving mid-drag doesn't snap the panel back. Tray hover text adds "- mic muted" / "- microphone missing" (`Tray.TIP_STATE`).
- Pop-up looks (2026-12-01): `ui/looks.py` holds 7 looks (cfg `theme`: hud = Arc Reactor, glass, tactical, waveform, orbit, neon, minimal). Owner rule: never visible pixels, so every look is painted with Pillow at 2x and scaled down with LANCZOS (`Pen`), text drawn with Pillow fonts (Segoe UI/Consolas on Windows, fallbacks elsewhere). `render(ctx, k)` paints still parts on text/state change; `compose(phase, level)` adds moving parts (`sprite_boxes`/`sprite`) ~30 fps only while not idle. `k` = display scale from Tk's DPI. On Windows `ui/layered.py` shows the RGBA picture with `UpdateLayeredWindow` (per-pixel alpha: smooth corners and glows over the desktop; never set Tk `-alpha` then, it breaks ULW). Elsewhere, or if ULW fails, it falls back to a canvas PhotoImage on `looks.OUTSIDE` + Tk `-alpha`. Settings > General "Preview" -> hook `preview_look` -> `overlay.preview_look(key)` shows a look for `PREVIEW_S` with fake voice level, saving nothing. Unknown theme keys fall back to Arc Reactor. Smoothness: glows are cached blurred masks (`_soft_mask`, `Pen.soft`), turning parts use `Look.spin` (angle integrated over time, speed eases, so a state change never jumps), the overlay eases the voice level (`_level`) and runs ~50 fps when a frame costs under 8 ms, else ~30. Width: `looks.get(key, width, right)`; each look clamps width to `MIN_W`..`MAX_W` x its normal width. In move mode dragging within `EDGE` px of the left/right side resizes (`_resize_to`, the opposite edge stays put), and the release saves cfg `overlay_widths[look]` (each look its own) through `on_moved`. Size (2026-12-04): cfg `overlay_size` 75-150 % in steps of 5 (`overlay.clamp_size`), Settings > Look slider -> hook `set_panel_size(p, done)` -> `Overlay.set_size`; the drawing scale is `Overlay._scale()` = DPI `k` x size, so the panel is redrawn at that size (never a stretched picture). Queued slider values are drawn once per poll (`_size_due`), shown as a preview, and the corner nearest the screen edge stays put (`keep_corner`); release saves. Text: `looks.font` keeps fractional px and `looks.wrap` measures at `REF_PX`, so lines break the same at every size (test `test_size_setting_scales_the_whole_panel_evenly`). Orb side: cfg `orb_side` left|right (one setting for every look, Settings > General); looks mirror their layout with `X`/`XB`/`tx` and the `cx` property. Preview passes the unsaved side (`preview_look(key, side)`).
- NOT verified: real look on screen (see-through corners, glow on Windows), dragging the panel on a real PC (MANUAL_TESTS 10), game FPS, autostart reboot.

## Voice fixes (2026-11-17, merged to main)
- Log evidence: edge-tts `NoAudioReceived` -> pyttsx3 fallback; the NEXT reply was never spoken (pyttsx3
  runAndWait hangs on a reused engine) -> Jarvis stuck "busy" until restart.
- Fixed: edge-tts tried twice per sentence; unspeakable chunks (```, **, ---) skipped; offline voice runs in a
  child process with a 20 s timeout (real test: 3 calls ok, 0.35 s each); online voice retried after 30 s.
- STT: base.en and small.en both transcribe a clean synthetic clip perfectly (30% volume + noise): base.en 0.4 s,
  small.en 1.2 s, so mis-hearings likely come from the VB-Cable signal chain. Settings now offer stt_model.
- Flaky test_wake_command_reply_followup_then_idle: GC ran leftover Tk font __del__ (dead Tk thread, ~1 s per
  call) inside the voice-turn thread. Test-only; fixed with gc.collect() in make().
- Mis-hearing (fixed 2026-11-18, waiting for the user's test): real levels were fine (-4 to -14 dB). Cause: wake turns
  started with only 0.24 s before the wake fired = the tail of "Jarvis", which Whisper heard as "Just ..." / "Please ..." /
  "service, ..." / "this, ..." (reproduced exactly with edge-tts clips + the real wake model). Now wake turns keep 1.6 s
  (`WAKE_PREROLL`), "Jarvis" is a hint word, and `text.strip_wake_command` cuts the wake phrase and any chatter before it
  (first 8 words only, so a later "Jarvis" stays). 24/24 synthetic clips clean (3 voices). PTT keeps 0.24 s. Live mode unchanged.
  Peak level is still in "heard" lines; below about -30 dB = too quiet.
  Owner's real test (2026-11-18): base.en heard all 15 real commands exactly after this fix. Remaining problems were
  behaviour (Spotify volume, playlists, repeated confirm), not hearing. small.en: too slow, no better.

## Jamaican Jarvis (2026-12-01)
- Settings: personality "jamaican" (light Patois, phonetic lowercase spelling; default title "bas") and voice
  "jamaican" (`tts_voice`). Both off by default; they work best together.
- `core/voice/jamaican.py`: Meta MMS Jamaican (CC-BY-NC-4.0) as ONNX, `Phoonnx/vits-jam-mms-graphemes`
  (model.onnx + config.json, 114 MB, downloaded on first use to `%APPDATA%/Jarvis/models/jamaican`), on
  onnxruntime CPU (no GPU, no PyTorch). Recipe step 1 only, "steadier": noise_scale 0.4, noise_scale_w 0.5,
  length_scale 1.0. Ids: blank 0 between and around each char. 16 kHz output resampled to 24 kHz.
  Input names are read from the session (x/x_length/noise_scale/length_scale/noise_scale_w, or Piper-style
  input/input_lengths/scales); the log line "Jamaican voice loaded; inputs ..." shows them.
- On screen vs voice: the personality writes readable texting-style Patois ("Wah gwaan, boss! Yuh want mi fi
  check di weather today?"), which the pop-up shows as is. Only the voice runs it through `to_mms_text`, so
  RESPELL also maps those everyday spellings (wah, yuh, nuh, pon, someting...) to the model's spelling.
- `to_mms_text`: lowercase, numbers to Patois number words, `RESPELL` dict (English word, or a Patois spelling
  the model garbles, -> MMS spelling), q->k, x->ks, drops anything outside a-z space ' -. A tuple value means
  "take turns" (`_TURNS`, one itertools.cycle per word). "timer's" is looked up as "timer".
- Speaker: while the model downloads, or if it fails, edge-tts Ryan speaks. Live mode keeps Gemini's own voice.
  A failed download is retried at most every 10 min; a model file that won't load sets `broken` (normal voice
  until restart). Credit + CC BY-NC (non-commercial) note in README "Credits and licences".
- Not built: recipe step 3 (Chatterbox re-voicing onto a deeper copy). Needs PyTorch (2 GB+) and ran ~0.6x
  real time on CPU, too slow for replies. ONNX candidates for later: `onnx-community/chatterbox-ONNX`,
  `ResembleAI/chatterbox-turbo-ONNX` (DirectML, would need a graphics card: say so in settings).

## Jamaican voice research (2026-11-30)
- Picked voice: `docs/voice_research/jamaican_recipe.py` (MMS steadier -> Chatterbox re-voice onto a
  2-semitone-lower MMS sample). No Jamaican voice in edge-tts, Piper or Kokoro.
- Owner rejected: Chatterbox cloning of accent-archive speakers (too light), Turbo with Patois (rambles),
  Parler-TTS, plain pitch shifts ("robotic"), Chatterbox TTS reading Patois ("old version is better").
- Text style: "a little" lighter than full Patois, e.g. `wa gwaan bas mi a jarvis yu waan mi fi help yu wid
  somting tudeh` / `jos aks mi enitaim an mi wi du it kwik kwik` (keep "kwik kwik", "aks", "help", "somting").
- Clarity (2026-12-01): tuned by the owner's ear in 3 rounds of A/B clips made with the live ONNX voice (not
  Chatterbox). Speech-to-text scores are NOT used to judge: they favour robotic voices. Picks, now in RESPELL:
  timer taim-a, ready now reddi nau, app/application ap-li-kie-shan, forty fuorti, minutes minits,
  settings setinz peij, update ap-deit, alarm alaam; kept: kompyuuta, volyum, myuuzik, pan yu.
  Take turns: remember memba/rimemba/ri-mem-ba, screenshot skriin-shot/skriin pikcha.
  A dash inside a long word ("taim-a", "ap-li-kie-shan") tends to help. Phrasing matters too: "di myuuzik a
  plie nou" / "mi staat di myuuzik" were clearer than "mi a plie di myuuzik". Still weak: "skriinshat"
  ("shat"), "wan nyuu" (new).
- Naturalness (round 4, 2026-12-02): research report in the project files ("Why the Jamaican voice sounds
  robotic"). The model itself is the main limit (one narrator reading the Bible, 16 kHz). Jarvis made it
  worse in 3 ways, now fixed in `jamaican.py`: noise 0.4/0.5 flattened pitch and rhythm (now the model's
  0.667/0.8, owner's pick), punctuation was dropped (now `phrases()` splits at , ; : and adds 0.2 s
  pauses), and straight-line 16->24 kHz resampling dulled the treble (now windowed-sinc `resample()`).
  Per-phrase loudness evening made it too loud, so it's not used. Owner: better but "still not where I
  want it"; next step depends on what still sounds off (rhythm, muffled, buzzy, thin, words).
  Staging the 114 MB model to the cloud times out; clips were made on the owner's PC by Remote Control.
- Gemini voice (round 5, 2026-12-02): owner compared Chatterbox re-voicing (CPU, 2x slower than real
  time, "sounds really bad") with Gemini speech + a Jamaican-accent prompt and picked Gemini. Built as
  voice `jamaican-gemini` (`voice/gemini_tts.py`): v1beta API (speechConfig is rejected on the default
  endpoint), prebuilt voice `gemini_tts_voice` (default Charon). Free limits aren't published; measured
  ~100 requests/day and ~10/min per speech model, so the Speaker joins queued sentences into one request,
  a model that answers 429 is skipped until midnight Pacific (60 s for per-minute), and the local
  `jamaican` voice takes over when all are used up or offline. Owner still wants a LOCAL voice as good as
  Gemini; that search continues (Chatterbox VC rejected).
- How clips were made: the model is too big to copy to the cloud, so short scripts ran on the owner's PC in
  `dist\voice_research\` (gitignored), importing `jamaican.py` unchanged. Each clip = options 1-3, with 1-3
  beeps before each option.

## Local backup brain and PC audio written out locally (2026-12-06) — `jarvis/core/hardware.py`, `jarvis/core/local_brain.py`, `tests/test_local_brain.py`
- `hardware.py`: graphics cards + video memory from the display-class registry key (`HardwareInformation.qwMemorySize`;
  Win32_VideoController.AdapterRAM caps at 4 GB), RAM (psutil), threads. `Gpu.discrete` filters built-in chips.
  Rough per-PC estimates (rules of thumb in the file: bandwidth ~45 GB/s per GB of VRAM, capped 1000; 2,000 prompt +
  60 reply tokens per answer). Real numbers go to `%APPDATA%/Jarvis/perf.json` ("brain" from setup/self-check,
  "listen" from each real use) and replace the guess; the text then says "Measured on this PC".
- Model per PC (`plan_brain`): VRAM >= 10 GB qwen3.5:9b (6.6 GB), >= 6 GB qwen3.5:4b, else CPU: 4b with 16 GB RAM, 2b
  with 8 GB, none below. Qwen 3.5 has tools + vision, so the entry has `images: True` (in-game auto-look works).
- `local_brain.setup`: winget `Ollama.Ollama` (fallback: OllamaSetup.exe /VERYSILENT; per user, no admin) -> `ollama
  serve` -> /api/pull -> /api/create `jarvis-local` with num_ctx 12288 (Ollama gives 4k under 24 GB VRAM, too small
  for the skills list) -> timed /api/generate (think false) -> unload. Settings > AI "Set up local brain" runs it in
  a thread and saves the provider list itself (no Save click). Entry flags: `local_brain`, `reasoning_effort: "none"`
  (sent on /v1), `timeout_s: 120` (brain uses it). OpenAIAdapter unloads the model 60 s after its last answer
  (keep_alive 0) so games get their VRAM back, and restarts Ollama once if the connection is refused.
- Self-check "Local backup brain" asks one question and saves the measured speed. Extras guide has the feature too.
- listen_to_audio (`listen_local`, default on): writes out the recording with `registry.transcriber` (GPU Whisper if
  stt_gpu, else faster-whisper), 28 s chunks. Speech questions send only the words (wrap_data), so any provider can
  answer; sound questions (`wants_sound`: song, music, noise, identify...) and no-speech clips still attach the WAV.
- NOT verified on a real PC: the install, download, ROCm on the RX 7900 XT, real speeds (manual test 5, steps 8-13).

## Multiple AI providers (2026-11-17)
- `core/providers.py`: adapters behind `generate(key, model, system, contents, tools) -> list[types.Part]`
  and `list_models(key)`. History stays in google-genai `types.Content`; adapters convert it.
  `OpenAIAdapter` = Chat Completions at any base URL (OpenAI, Groq, OpenRouter, Mistral, Ollama, custom);
  `AnthropicAdapter` = Messages API (`anthropic-version: 2023-06-01`). Plain urllib, no new packages.
  Non-Gemini replies are not streamed (whole reply at once), so first-word latency is higher there.
- Config `providers` = ordered list; Gemini entry uses `model_main`/`model_fallback`, others have `models`.
  Keys: keyring user `provider:<id>` (`secrets.get/set/delete_provider_key`). Usage/limits keyed `<id>/<model>`.
- `Brain._request` walks slots in order: skips disabled, blocked, quota-full, missing/bad key (moves on),
  and providers lacking image/audio input for this question (one-off notice, no "switch").
  Notices: Gemini backup = old BACKUP_NOTICE; other provider = "Switching to X for a bit." once.
  Gemini-only setups behave exactly as before (all old tests unchanged).
- Per-minute limits: the provider's "try again in Xs" hint (`retry_after`) is used; <= 3 s is waited out,
  otherwise the slot is blocked for that long (max 60 s). Groq free tier = 8,000 tokens/min per model and
  a Jarvis request is ~3,500 tokens (~3,000 = the 40 tool declarations, ~490 = instructions).
- Prompt caching (all providers in `Brain._call_slot`; Live mode unchanged): `personality.split_prompt`
  gives fixed instructions (no clock) + a `[Context]` note (time, routines, notes, game) that
  `_with_context_note` puts before the latest question, for that request only (not saved in history). So
  instructions + tools + earlier turns stay identical and can be cached. Groq: cached tokens don't count
  toward its per-minute limit (docs). Gemini free tier limits requests, not tokens, so there it's only a
  possible speed-up. Log line "<model> tokens: prompt N (cached M)". Checked live 2026-11-18: Groq
  sometimes reports 512 cached tokens, often 0; a small help at best.
- Smart tool list (`smart_tools`, default on, checkbox on the settings main page): each PC module has a
  `TOPICS` list (topic, words regex or function, tool names, optional send_all), registered by
  `__main__.load_modules`. `Registry.pick_tools` sends only matching topics + topics used in the last 3
  turns + tools in no topic (confirm_action, end_conversation). No topic matched, or "create a routine"
  (send_all) → every tool. Cuts tool text from ~3,000 to ~200–900 tokens for most questions. Live mode
  always gets every tool. Tests: `tests/test_tool_picking.py`.
- Earlier tool calls/results for tools not sent this request, and calls made by non-Gemini providers
  (tracked by id, `Brain._foreign_calls`), are sent as text notes (`_calls_as_text`); otherwise the API
  rejects unknown tool names / Gemini 400s with "missing a thought_signature".
- Settings: "AI providers" tab (add preset, key, Test key = lists models, models comma list, Up/Down,
  on/off, Remove deletes key). Capabilities per preset: images on for OpenAI/Anthropic/OpenRouter,
  audio only Gemini (flags `images`/`audio` in config if a model differs).
- Groq confirmed working by user 2026-11-18. OpenAI/Anthropic/others: formats from public docs, NOT verified live.
- Not done: streaming for non-Gemini providers; Test key doesn't fill the models field automatically.

## Team setup (2026-11-18)
- Shared rules: `CLAUDE.md` (developers use branches + PRs; only the owner bumps versions and releases). Owner-only rules: `CLAUDE.local.md` (gitignored, owner's PC). Human guide for developers: `CONTRIBUTING.md`.
- Zip friends get `packaging/CLAUDE_zip.md` as `Jarvis/CLAUDE.md` (added by `make_zip.bat`); CONTRIBUTING and packaging/ are export-ignored.

