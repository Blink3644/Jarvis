"""Settings > Linked PCs (Jarvis Link: presence, intercom, jumpscares).

The only place where the link is turned on, PCs are paired or removed, and per-PC permissions are set.
Nothing here can be done by voice. Pairing and permission changes save straight away (they aren't
form settings); the on/off switch, name and port save with the normal Save button.
"""
import logging
import threading

from jarvis.core.link import DEFAULT_PORT, LinkError, link
from jarvis.core.link.peers import PERMISSIONS

from . import style

log = logging.getLogger(__name__)

POLL_MS = 1500
SIZE_LABELS = {"small": "Small", "medium": "Medium", "fit": "Fit to screen"}
PICTURE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.gif *.webp *.bmp"), ("All files", "*.*")]
SOUND_TYPES = [("Sounds", "*.mp3 *.wav *.ogg *.flac"), ("All files", "*.*")]


class Choice:
    """A row of buttons where one is picked (Small / Medium / Fit to screen). Built from normal buttons so
    every settings theme colours it right: the picked one is a main (accent) button, the rest are outlined."""

    def __init__(self, ctk, parent, values, current, command=None):
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.command, self.value, self.buttons = command, current, {}
        for v in values:
            b = ctk.CTkButton(self.frame, text=v, width=max(64, 9 * len(v) + 24), height=28,
                              command=lambda v=v: self._pick(v))
            b.pack(side="left", padx=(0, 4))
            self.buttons[v] = b
        self._paint()

    def pack(self, **kw):
        self.frame.pack(**kw)

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        self._paint()

    def _pick(self, value):
        self.set(value)
        if self.command:
            self.command(value)

    def _paint(self):
        for v, b in self.buttons.items():
            if v == self.value:
                b.configure(fg_color=style.ACCENT, hover_color=style.ACCENT_HOVER, text_color=style.BUTTON_TEXT,
                            border_width=0)
            else:
                b.configure(**style.SECONDARY)


class LinkedPage:
    def __init__(self, sw, tab):
        """sw: the SettingsWindow (for its helpers and form variables)."""
        self.sw, self.ctk = sw, sw.ctk
        c = sw.cfg
        ctk = self.ctk
        page = sw._scroll(tab)
        p = sw._section(page, "This PC")
        sw._label(p, "Link Jarvis on other PCs in your home (for example a sibling's or the living room PC), so "
                     "you can ask \"is the laptop on?\" or say \"tell the living room dinner's ready\". "
                     "Only PCs you pair here, with a code, can reach this one. Nothing is shared or synced "
                     "between PCs: each keeps its own notes, routines and settings.", wrap=640)
        sw._check(p, "link_enabled", c.get("link_enabled", False),
                  "Let other Jarvis PCs on my home network find this one")
        sw._entry(p, "link_name", c.get("link_name", ""),
                  "Name of this PC, as other PCs see it (empty = the Windows computer name)", width=220)
        sw._entry(p, "link_port", c.get("link_port", DEFAULT_PORT), "Network port (leave at 47390 unless told)",
                  width=80)
        sw._label(p, "Works only on networks Windows calls Private (your home), never on Public Wi-Fi. The first "
                     "time, Windows Firewall asks whether to allow Python: tick Private networks only, then "
                     "Allow. Click Save after changing the options above.", color="gray60", wrap=640)
        self.status = sw._label(p, "")

        p = sw._section(page, "Pair a new PC")
        sw._label(p, "On this PC: click the button and a 6-digit code appears. On the other PC: open Linked PCs, "
                     "pick this PC in its list (or type this PC's address) and type the code there.",
                  color="gray60", wrap=640)
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        ctk.CTkButton(row, text="Pair a new PC (show a code)", width=210, command=self._show_code).pack(side="left")
        ctk.CTkButton(row, text="Cancel code", width=100, **style.SECONDARY,
                      command=self._cancel_code).pack(side="left", padx=6)
        self.code_label = ctk.CTkLabel(p, text="", anchor="w", font=ctk.CTkFont(size=22, weight="bold"))
        self.code_label.pack(fill="x", padx=8)

        p = sw._section(page, "Pair with a PC that shows a code")
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        self.code_entry = ctk.CTkEntry(row, width=120, placeholder_text="6-digit code")
        self.code_entry.pack(side="left")
        self.addr_entry = ctk.CTkEntry(row, width=200, placeholder_text="or its address, e.g. 192.168.1.20")
        self.addr_entry.pack(side="left", padx=6)
        ctk.CTkButton(row, text="Pair by address", width=120,
                      command=lambda: self._pair(self.addr_entry.get())).pack(side="left")
        sw._label(p, "Jarvis PCs found on your network (type the code above, then click Pair):", color="gray60")
        self.found_box = ctk.CTkFrame(p, fg_color="transparent")
        self.found_box.pack(fill="x", padx=8)

        p = sw._section(page, "Paired PCs")
        sw._label(p, "The switches below are what that PC may do on THIS PC. Changes save straight away.",
                  color="gray60")
        self.paired_box = ctk.CTkFrame(p, fg_color="transparent")
        self.paired_box.pack(fill="x", padx=8)
        self.scare_picture = self.scare_sound = None
        self.scare_to = {}                      # shown name -> device id
        if link.extras.get("jumpscare_send"):
            self._scare_card(page)
        self._shown = (None, None)
        self.busy = False
        link.recheck()
        self._poll()

    def _scare_card(self, page):
        """Send a jumpscare: a picture (and optional sound) pops up on another PC, as in the mockup."""
        sw, ctk = self.sw, self.ctk
        p = sw._section(page, "Send a jumpscare")
        sw._label(p, "A prank: your picture pops up on the other PC, partly see-through, for a few seconds. "
                     "Only works if that PC turned on Jumpscares for this PC (under its Paired PCs). Transparent "
                     "PNGs keep their see-through parts. No graphics card needed.", color="gray60", wrap=640)

        def row(text):
            r = ctk.CTkFrame(p, fg_color="transparent")
            r.pack(fill="x", padx=8, pady=3)
            ctk.CTkLabel(r, text=text, anchor="w", width=150).pack(side="left")
            return r
        r = row("Send to")
        self.scare_target = ctk.CTkOptionMenu(r, values=["(no PCs paired)"], width=220)
        self.scare_target.pack(side="left")
        r = row("Picture")
        ctk.CTkButton(r, text="Choose picture...", width=140, **style.SECONDARY,
                      command=self._choose_picture).pack(side="left")
        self.scare_thumb = ctk.CTkLabel(r, text="", width=96)
        self.scare_thumb.pack(side="left", padx=8)
        r = row("Sound (optional)")
        ctk.CTkButton(r, text="Choose sound...", width=140, **style.SECONDARY,
                      command=self._choose_sound).pack(side="left")
        ctk.CTkButton(r, text="Clear", width=60, **style.SECONDARY,
                      command=self._clear_sound).pack(side="left", padx=6)
        self.scare_sound_label = ctk.CTkLabel(r, text="(none)", anchor="w", text_color=style.MUTED)
        self.scare_sound_label.pack(side="left", padx=4)
        r = row("Size")
        self.scare_size = Choice(ctk, r, list(SIZE_LABELS.values()), SIZE_LABELS["fit"])
        self.scare_size.pack(side="left")
        r = row("See-through")
        self.scare_see = ctk.CTkSlider(r, from_=0, to=80, number_of_steps=16, width=220,
                                       command=lambda v: self.scare_see_label.configure(text=f"{int(v)} %"))
        self.scare_see.set(30)
        self.scare_see.pack(side="left")
        self.scare_see_label = ctk.CTkLabel(r, text="30 %", width=50)
        self.scare_see_label.pack(side="left", padx=6)
        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=(6, 4))
        ctk.CTkButton(r, text="Send jumpscare", width=150, command=self._send_scare).pack(side="right")
        ctk.CTkButton(r, text="Preview here", width=120, **style.SECONDARY,
                      command=self._preview_scare).pack(side="right", padx=6)
        sw._label(p, "Exclusive-fullscreen games can hide it; borderless or windowed works. On the other PC, "
                     "Esc closes it and it fades out by itself.", color="gray60", wrap=640)

    def _scare_targets(self, peers):
        if not hasattr(self, "scare_target"):
            return
        self.scare_to = {name: dev for dev, name, *_ in peers}
        names = list(self.scare_to) or ["(no PCs paired)"]
        self.scare_target.configure(values=names)
        if self.scare_target.get() not in names:
            self.scare_target.set(names[0])

    def _ask_file(self, title, types):
        from tkinter import filedialog
        return filedialog.askopenfilename(parent=self.sw.win, title=title, filetypes=types) or None

    def _choose_picture(self):
        path = self._ask_file("Choose a picture", PICTURE_TYPES)
        if not path:
            return
        try:
            from PIL import Image, ImageChops, ImageDraw
            with Image.open(path) as im:
                im.seek(0)
                im = im.convert("RGBA")
                im.thumbnail((192, 128), Image.BOX)          # 2x, so it stays sharp at 150-200 % scaling
            w, h = im.size
            mask = Image.new("L", (w * 4, h * 4), 0)              # rounded corners, smoothed (no jagged edge)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=48, fill=255)
            im.putalpha(ImageChops.multiply(im.getchannel("A"), mask.resize((w, h), Image.BOX)))
            size = (max(1, w // 2), max(1, h // 2))
            self.scare_thumb.configure(image=self.ctk.CTkImage(light_image=im, dark_image=im, size=size), text="")
            self.scare_picture = path
        except Exception:
            log.info("jumpscare picture unreadable", exc_info=True)
            self.sw._say("I couldn't open that picture. Try a PNG or JPG.")

    def _choose_sound(self):
        path = self._ask_file("Choose a sound", SOUND_TYPES)
        if path:
            import os
            self.scare_sound = path
            self.scare_sound_label.configure(text=os.path.basename(path)[:40] + " (first 5 s)")

    def _clear_sound(self):
        self.scare_sound = None
        self.scare_sound_label.configure(text="(none)")

    def _scare_choice(self):
        label = self.scare_size.get()
        size = next((k for k, v in SIZE_LABELS.items() if v == label), "fit")
        return size, int(self.scare_see.get())

    def _preview_scare(self):
        if not self.scare_picture:
            return self.sw._say("Choose a picture first.")
        size, see = self._scare_choice()
        self.sw._say(link.extras["jumpscare_preview"](self.scare_picture, self.scare_sound, size, see))

    def _send_scare(self):
        if not self.scare_picture:
            return self.sw._say("Choose a picture first.")
        dev = self.scare_to.get(self.scare_target.get())
        if not dev:
            return self.sw._say("Pair a PC first, then pick it under Send to.")
        if self.busy:
            return
        size, see = self._scare_choice()
        picture, sound = self.scare_picture, self.scare_sound
        self.busy = True
        self.sw._say("Sending...")

        def work():
            try:
                msg = link.extras["jumpscare_send"](dev, picture, sound, size, see)
            except Exception:
                log.exception("jumpscare send failed")
                msg = "Sending failed. Details are in the log."

            def done():
                self.busy = False
                self.sw._say(msg)
            self.sw._later(done)
        threading.Thread(target=work, name="link-scare", daemon=True).start()

    # ---- refresh
    def _poll(self):
        try:
            if not self.sw.win.winfo_exists() or getattr(self.sw, "linked_page", self) is not self:
                return                  # window closed, or redrawn in a new theme (a new page took over)
        except Exception:
            return
        try:
            self.refresh()
        except Exception:
            log.exception("linked PCs page refresh failed")
        try:
            self.sw.win.after(POLL_MS, self._poll)
        except Exception:
            pass

    def refresh(self):
        self.status.configure(text="Status: " + link.status)
        st = link.pairing_status()
        if st and st["state"] == "waiting":
            self.code_label.configure(text=f"Code: {st['code'][:3]} {st['code'][3:]}   "
                                           f"({st['seconds_left']} s left, {st['tries_left']} tries)")
        elif st and st["state"] == "paired":
            self.code_label.configure(text=f"Paired with {st['peer_name']}. Check words: {st['phrase']}")
        elif st:
            self.code_label.configure(text={"expired": "The code ran out. Make a new one.",
                                            "failed": "Too many wrong tries. Make a new code."}.get(st["state"], ""))
        else:
            self.code_label.configure(text="")
        found = [(f["device_id"], f["name"], f["address"], f["port"]) for f in link.found()]
        peers = [(s["device_id"], s["name"], s["state"], tuple(sorted(s["peer"].permissions.items())))
                 for s in link.peer_states()]
        if (found, peers) != self._shown:
            self._shown = (found, peers)
            self._draw(found, peers)
            self._scare_targets(peers)

    def _draw(self, found, peers):
        ctk = self.ctk
        for box in (self.found_box, self.paired_box):
            for w in box.winfo_children():
                w.destroy()
        if not found:
            ctk.CTkLabel(self.found_box, text="(none found yet)", anchor="w", text_color=style.MUTED).pack(fill="x")
        for dev, name, addr, port in found:
            row = ctk.CTkFrame(self.found_box, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=f"{name}  ({addr})", anchor="w", width=300).pack(side="left")
            ctk.CTkButton(row, text="Pair", width=70,
                          command=lambda a=f"{addr}:{port}": self._pair(a)).pack(side="left")
        if not peers:
            ctk.CTkLabel(self.paired_box, text="(no PCs paired)", anchor="w", text_color=style.MUTED).pack(fill="x")
        for dev, name, state, perms in peers:
            box = ctk.CTkFrame(self.paired_box, fg_color=style.INNER_BG)
            box.pack(fill="x", pady=3)
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=(6, 2))
            ctk.CTkLabel(row, text=f"{name}: {state}", anchor="w", width=360,
                         font=ctk.CTkFont(weight="bold")).pack(side="left")
            ctk.CTkButton(row, text="Remove", width=80, **style.DANGER_BUTTON,
                          command=lambda d=dev, n=name: self._remove(d, n)).pack(side="right")
            pdict = dict(perms)
            for perm, text in PERMISSIONS.items():
                v = ctk.BooleanVar(value=bool(pdict.get(perm)))
                ctk.CTkSwitch(box, text=text, variable=v, onvalue=True, offvalue=False,
                              command=lambda d=dev, k=perm, var=v: self._set_perm(d, k, var.get())
                              ).pack(anchor="w", padx=16, pady=2)
                if perm == "jumpscare" and pdict.get(perm):
                    self._scare_limits_rows(box, dev)

    # ---- actions
    def _show_code(self):
        try:
            link.begin_pairing()
        except LinkError as e:
            return self.sw._say(str(e))
        self.refresh()

    def _cancel_code(self):
        link.cancel_pairing()
        self.refresh()

    def _pair(self, address):
        if self.busy:
            return
        code, address = self.code_entry.get(), (address or "").strip()
        if not address:
            return self.sw._say("Type the other PC's address, or click Pair next to a PC in the list.")
        self.busy = True
        self.sw._say("Pairing...")

        def work():
            try:
                name, phrase = link.pair_with(address, code)
                msg = f"Paired with {name}. Check that the other PC shows the same words: {phrase}"
            except LinkError as e:
                msg = str(e)
            except Exception:
                log.exception("pairing failed")
                msg = "Pairing went wrong. Details are in the log."

            def done():
                self.busy = False
                self.code_entry.delete(0, "end")
                self.sw._say(msg)
                self.refresh()
            self.sw._later(done)
        threading.Thread(target=work, name="link-pair", daemon=True).start()

    def _scare_limits_rows(self, box, dev):
        """Under an enabled Jumpscares switch: this PC's own limits for that PC's scares."""
        ctk = self.ctk
        peer = link.store.get(dev)
        if not peer:
            return
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", padx=40, pady=2)
        ctk.CTkLabel(r, text="Biggest size allowed", anchor="w", width=170).pack(side="left")
        Choice(ctk, r, list(SIZE_LABELS.values()), SIZE_LABELS[peer.scare_max_size],
               command=lambda label, d=dev: self._set_scare_limits(
                   d, max_size=next(k for k, v in SIZE_LABELS.items() if v == label))).pack(side="left")
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", padx=40, pady=(2, 6))
        ctk.CTkLabel(r, text="Sound volume limit", anchor="w", width=170).pack(side="left")
        val = ctk.CTkLabel(r, text=f"{peer.scare_volume} %", width=50)
        sl = ctk.CTkSlider(r, from_=0, to=100, number_of_steps=20, width=200,
                           command=lambda v, lab=val: lab.configure(text=f"{int(v)} %"))
        sl.set(peer.scare_volume)
        sl.pack(side="left")
        val.pack(side="left", padx=6)
        sl.bind("<ButtonRelease-1>", lambda e, d=dev, s=sl: self._set_scare_limits(d, volume=int(s.get())))

    def _set_scare_limits(self, device_id, max_size=None, volume=None):
        link.store.set_scare_limits(device_id, max_size=max_size, volume=volume)
        self.sw._say("Saved.")

    def _set_perm(self, device_id, perm, on):
        link.store.set_permission(device_id, perm, on)
        self.sw._say("Saved.")

    def _remove(self, device_id, name):
        if not self.sw._ask_yes("Remove linked PC", f"Remove {name}? It won't be able to reach this PC until "
                                                    f"you pair again."):
            return
        link.remove(device_id)
        self.sw._say(f"Removed {name}.")
        self.refresh()
