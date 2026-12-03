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
PICTURE_EXTS = ("png", "jpg", "jpeg", "gif", "webp", "bmp")
SOUND_EXTS = ("mp3", "wav", "ogg", "flac")
PICTURE_TYPES = [("Pictures", " ".join("*." + e for e in PICTURE_EXTS)), ("All files", "*.*")]
SOUND_TYPES = [("Sounds", " ".join("*." + e for e in SOUND_EXTS)), ("All files", "*.*")]


def _text_width(text: str) -> int:
    """A button width that fits its text in every theme (Tactical's monospace font is the widest)."""
    return 9 * len(text) + 28


class Choice:
    """A row of buttons where one is picked (Small / Medium / Fit to screen). Built from normal buttons so
    every settings theme colours it right: the picked one is a main (accent) button, the rest are outlined."""

    def __init__(self, ctk, parent, values, current, command=None):
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.command, self.value, self.buttons = command, current, {}
        for v in values:
            b = ctk.CTkButton(self.frame, text=v, width=max(64, _text_width(v)), height=28,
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
        if link.extras.get("scare_library"):
            self._scare_card(page)
        self._shown = (None, None)
        self.busy = False
        link.recheck()
        self._poll()

    def _scare_card(self, page):
        """Send a jumpscare: saved scares (with favourites) and the add/edit form, as in the mockups."""
        sw, ctk = self.sw, self.ctk
        self.lib = link.extras["scare_library"]()
        self.editing = None                      # id of the saved scare being edited, or None (adding)
        p = sw._section(page, "Send a jumpscare")
        self.scare_section = p
        sw._label(p, "A prank: your picture pops up on the other PC, partly see-through, for a few seconds. "
                     "Only works if that PC turned on Jumpscares for this PC (under its Paired PCs). Save scares "
                     "with a name to say \"Jarvis, scare Carsen with Foxy\"; star favourites for \"a random "
                     "favourite\". Drag pictures or sounds from File Explorer onto this box to add one. "
                     "No graphics card needed.", color="gray60", wrap=640)
        self.lib_box = ctk.CTkFrame(p, fg_color="transparent")
        self.lib_box.pack(fill="x", padx=8, pady=(2, 4))

        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(r, text="Send to", anchor="w").pack(side="left")
        self.scare_target = ctk.CTkOptionMenu(r, values=["(no PCs paired)"], width=150)
        self.scare_target.pack(side="left", padx=6)
        self.saved_pick = ctk.CTkOptionMenu(r, values=["(no saved scares)"], width=150)
        self.saved_pick.pack(side="left", padx=(0, 6))
        ctk.CTkButton(r, text="Send", width=64, command=self._send_saved_pick).pack(side="left")
        ctk.CTkButton(r, text="Random favourite", width=_text_width("Random favourite"), **style.SECONDARY,
                      command=self._send_random).pack(side="left", padx=6)

        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=(2, 6))
        ctk.CTkButton(r, text="+ Add a scare...", width=130, **style.SECONDARY,
                      command=lambda: self._open_form()).pack(side="left")
        self.form_anchor = r

        # the add/edit form (hidden until "+ Add a scare..." / Edit / a drop)
        f = self.form = ctk.CTkFrame(p, fg_color=style.INNER_BG)
        self.form_title = ctk.CTkLabel(f, text="Add a scare", anchor="w", font=ctk.CTkFont(weight="bold"))
        self.form_title.pack(fill="x", padx=12, pady=(8, 2))

        def row(text):
            rr = ctk.CTkFrame(f, fg_color="transparent")
            rr.pack(fill="x", padx=12, pady=3)
            ctk.CTkLabel(rr, text=text, anchor="w", width=140).pack(side="left")
            return rr
        rr = row("Name (what you say)")
        self.scare_name = ctk.CTkEntry(rr, width=220, placeholder_text="e.g. Foxy")
        self.scare_name.pack(side="left")
        rr = row("Picture")
        ctk.CTkButton(rr, text="Choose picture...", width=140, **style.SECONDARY,
                      command=self._choose_picture).pack(side="left")
        self.scare_thumb = ctk.CTkLabel(rr, text="", width=96)
        self.scare_thumb.pack(side="left", padx=8)
        rr = row("Sound (optional)")
        ctk.CTkButton(rr, text="Choose sound...", width=140, **style.SECONDARY,
                      command=self._choose_sound).pack(side="left")
        ctk.CTkButton(rr, text="Clear", width=60, **style.SECONDARY,
                      command=self._clear_sound).pack(side="left", padx=6)
        self.scare_sound_label = ctk.CTkLabel(rr, text="(none)", anchor="w", text_color=style.MUTED)
        self.scare_sound_label.pack(side="left", padx=4)
        rr = row("Size")
        self.scare_size = Choice(ctk, rr, list(SIZE_LABELS.values()), SIZE_LABELS["fit"])
        self.scare_size.pack(side="left")
        rr = row("See-through")
        self.scare_see = ctk.CTkSlider(rr, from_=0, to=80, number_of_steps=16, width=220,
                                       command=lambda v: self.scare_see_label.configure(text=f"{int(v)} %"))
        self.scare_see.set(30)
        self.scare_see.pack(side="left")
        self.scare_see_label = ctk.CTkLabel(rr, text="30 %", width=50)
        self.scare_see_label.pack(side="left", padx=6)
        rr = ctk.CTkFrame(f, fg_color="transparent")
        rr.pack(fill="x", padx=12, pady=(6, 10))
        self.save_button = ctk.CTkButton(rr, text="Save scare", width=120, command=self._save_scare)
        self.save_button.pack(side="right")
        ctk.CTkButton(rr, text="Send once (don't save)", width=170, **style.SECONDARY,
                      command=self._send_scare).pack(side="right", padx=6)
        ctk.CTkButton(rr, text="Preview here", width=110, **style.SECONDARY,
                      command=self._preview_scare).pack(side="right")
        ctk.CTkButton(rr, text="Cancel", width=80, **style.SECONDARY,
                      command=self._close_form).pack(side="left")

        sw._label(p, "Exclusive-fullscreen games can hide it; borderless or windowed works. On the other PC, "
                     "Esc closes it and it fades out by itself.", color="gray60", wrap=640)
        self._enable_drop(p)
        self._draw_library()

    # ---- saved scares
    def _thumb(self, source, box=(192, 128)):
        """A smooth, rounded thumbnail (CTkImage) from a file path or PNG bytes, or None."""
        try:
            import io
            from PIL import Image, ImageChops, ImageDraw
            with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as im:
                im.seek(0)
                im = im.convert("RGBA")
                im.thumbnail(box, Image.BOX)                  # 2x, so it stays sharp at 150-200 % scaling
            w, h = im.size
            mask = Image.new("L", (w * 4, h * 4), 0)              # rounded corners, smoothed (no jagged edge)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=48, fill=255)
            im.putalpha(ImageChops.multiply(im.getchannel("A"), mask.resize((w, h), Image.BOX)))
            return self.ctk.CTkImage(light_image=im, dark_image=im, size=(max(1, w // 2), max(1, h // 2)))
        except Exception:
            log.info("thumbnail failed", exc_info=True)
            return None

    def _draw_library(self):
        ctk = self.ctk
        for w in self.lib_box.winfo_children():
            w.destroy()
        scares = self.lib.all()
        if not scares:
            ctk.CTkLabel(self.lib_box, text="No saved scares yet. Drag a picture here, or click + Add a scare.",
                         anchor="w", text_color=style.MUTED).pack(fill="x", pady=4)
        for sc in scares:
            row = ctk.CTkFrame(self.lib_box, fg_color=style.INNER_BG)
            row.pack(fill="x", pady=3)
            try:
                img = self._thumb(self.lib.files(sc.id)[0], box=(128, 84))
            except OSError:
                img = None
            ctk.CTkLabel(row, text="" if img else "?", image=img, width=64).pack(side="left", padx=(8, 2), pady=5)
            ctk.CTkButton(row, text="\u2605" if sc.favorite else "\u2606", width=30, height=28,
                          fg_color="transparent", hover_color=style.HOVER_BG,
                          text_color=("#c9930a", "#f5c542") if sc.favorite else style.MUTED,
                          font=ctk.CTkFont(size=18),
                          command=lambda i=sc.id, f=sc.favorite: self._star(i, not f)).pack(side="left")
            ctk.CTkButton(row, text="Delete", width=60, **style.SECONDARY,
                          command=lambda i=sc.id, n=sc.name: self._delete_scare(i, n)).pack(side="right", padx=(3, 8))
            ctk.CTkButton(row, text="Edit", width=46, **style.SECONDARY,
                          command=lambda i=sc.id: self._open_form(edit=i)).pack(side="right", padx=3)
            ctk.CTkButton(row, text="Preview", width=66, **style.SECONDARY,
                          command=lambda i=sc.id: self.sw._say(link.extras["jumpscare_preview_saved"](i))
                          ).pack(side="right", padx=3)
            info = ctk.CTkFrame(row, fg_color="transparent")             # name above its details
            info.pack(side="left", fill="x", expand=True, padx=4)
            ctk.CTkLabel(info, text=sc.name, anchor="w", font=ctk.CTkFont(weight="bold")).pack(fill="x")
            ctk.CTkLabel(info, text=sc.meta(), anchor="w", text_color=style.MUTED,
                         font=ctk.CTkFont(size=style.HINT_SIZE)).pack(fill="x")
        names = [sc.name for sc in scares] or ["(no saved scares)"]
        self.saved_pick.configure(values=names)
        if self.saved_pick.get() not in names:
            self.saved_pick.set(names[0])
        hint = link.extras.get("hint_words")
        if hint:
            hint()

    def _star(self, sid, on):
        self.lib.update(sid, favorite=on)
        self._draw_library()

    def _delete_scare(self, sid, name):
        if not self.sw._ask_yes("Delete scare", f"Delete the scare {name}?"):
            return
        self.lib.delete(sid)
        if self.editing == sid:
            self._close_form()
        self._draw_library()
        self.sw._say(f"Deleted {name}.")

    def _open_form(self, edit=None, picture=None, sound=None):
        """Show the form: empty (add), filled from a saved scare (edit), or from dropped files."""
        self.editing = edit
        self.scare_picture, self.scare_sound = picture, sound
        self.scare_name.delete(0, "end")
        sc = self.lib.get(edit) if edit else None
        self.form_title.configure(text=f"Edit {sc.name}" if sc else "Add a scare")
        self.save_button.configure(text="Save changes" if sc else "Save scare")
        if sc:
            self.scare_name.insert(0, sc.name)
            self.scare_size.set(SIZE_LABELS[sc.size])
            self.scare_see.set(sc.see_through)
            self.scare_see_label.configure(text=f"{sc.see_through} %")
            img = self._thumb(self.lib.files(sc.id)[0])
            self.scare_thumb.configure(image=img, text="" if img else "?")
            self.scare_sound_label.configure(text=f"{sc.sound_name} (kept)" if sc.has_sound else "(none)")
            self.keep_sound = sc.has_sound
        else:
            from jarvis.pc.scare_library import name_from_file
            if picture:
                self.scare_name.insert(0, name_from_file(picture))
            self.scare_size.set(SIZE_LABELS["fit"])
            self.scare_see.set(30)
            self.scare_see_label.configure(text="30 %")
            img = self._thumb(picture) if picture else None
            self.scare_thumb.configure(image=img, text="" if img or not picture else "?")
            self.keep_sound = False
            self._show_sound_name()
        self.form.pack(fill="x", padx=8, pady=(0, 6), after=self.form_anchor)
        self._scroll_to_form()

    def _scroll_to_form(self):
        """Bring the form into view (it opens below the list)."""
        def go():
            try:
                w = self.form
                while w is not None and not hasattr(w, "_parent_canvas"):
                    w = w.master
                canvas = w._parent_canvas
                canvas.update_idletasks()
                top = self.form.winfo_rooty() - canvas.winfo_rooty() + canvas.canvasy(0)
                total = float(canvas.bbox("all")[3]) or 1.0
                canvas.yview_moveto(max(0.0, (top - 120) / total))
            except Exception:
                log.debug("scroll to form failed", exc_info=True)
        try:
            self.sw.win.after(60, go)
        except Exception:
            pass

    def _close_form(self):
        self.editing = None
        self.form.pack_forget()

    def _show_sound_name(self):
        import os
        self.scare_sound_label.configure(
            text=os.path.basename(self.scare_sound)[:40] + " (first 5 s)" if self.scare_sound else "(none)")

    def _save_scare(self):
        from jarvis.pc.jumpscare import BadMedia
        size, see = self._scare_choice()
        name = self.scare_name.get()
        try:
            if self.editing:
                sc = self.lib.update(self.editing, name=name, size=size, see_through=see,
                                     picture_path=self.scare_picture, sound_path=self.scare_sound,
                                     remove_sound=not self.keep_sound and not self.scare_sound)
            else:
                if not self.scare_picture:
                    return self.sw._say("Choose a picture first.")
                sc = self.lib.add(name, self.scare_picture, self.scare_sound, size=size, see_through=see)
        except BadMedia as e:
            return self.sw._say(str(e))
        self._close_form()
        self._draw_library()
        self.saved_pick.set(sc.name)
        self.sw._say(f"Saved {sc.name}. Say \"scare <PC> with {sc.name}\" to send it.")

    def _send_saved_pick(self):
        sc = next((x for x in self.lib.all() if x.name == self.saved_pick.get()), None)
        if not sc:
            return self.sw._say("Save a scare first (+ Add a scare).")
        self._send_in_background(lambda dev: link.extras["jumpscare_send_saved"](dev, sc.id))

    def _send_random(self):
        sc = self.lib.pick_random()
        if not sc:
            return self.sw._say("Save a scare first (+ Add a scare).")
        self._send_in_background(lambda dev: link.extras["jumpscare_send_saved"](dev, sc.id))

    # ---- drag and drop (tkinterdnd2; without it, the box just doesn't take drops)
    def _enable_drop(self, widget):
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD._require(self.sw.win)
            targets = [widget] + list(widget.winfo_children())
            for t in targets:
                t.tk.call("tkdnd::drop_target", "register", t._w, DND_FILES)
                cmd = t.register(self._on_drop)
                t.tk.call("bind", t._w, "<<Drop>>", cmd + " %D")
            self.drop_ok = True
        except Exception:
            log.info("drag and drop unavailable (tkinterdnd2); use + Add a scare", exc_info=True)
            self.drop_ok = False

    def _on_drop(self, data):
        try:
            paths = list(self.sw.win.tk.splitlist(data))
        except Exception:
            paths = [data]
        self.add_dropped(paths)
        return "copy"

    def add_dropped(self, paths):
        """Files dropped from File Explorer: the first picture and the first sound fill the Add form."""
        pics = [x for x in paths if x.lower().rsplit(".", 1)[-1] in PICTURE_EXTS]
        snds = [x for x in paths if x.lower().rsplit(".", 1)[-1] in SOUND_EXTS]
        if not pics and snds and self.form.winfo_ismapped():
            self.scare_sound = snds[0]                   # a sound dropped onto an open form: add it there
            return self._show_sound_name()
        if not pics:
            return self.sw._say("Drop a picture (PNG, JPG, GIF, WebP or BMP), with a sound if you like.")
        self._open_form(picture=pics[0], sound=snds[0] if snds else None)
        if len(pics) > 1:
            self.sw._say("Added the first picture. Save it, then drop the next one.")

    # ---- the form's own buttons
    def _scare_targets(self, peers):
        if not hasattr(self, "scare_target"):
            return
        self.scare_to = {label: dev for dev, _name, _state, _perms, label in peers}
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
        img = self._thumb(path)
        if img is None:
            return self.sw._say("I couldn't open that picture. Try a PNG or JPG.")
        self.scare_thumb.configure(image=img, text="")
        self.scare_picture = path
        if not self.scare_name.get().strip():
            from jarvis.pc.scare_library import name_from_file
            self.scare_name.insert(0, name_from_file(path))

    def _choose_sound(self):
        path = self._ask_file("Choose a sound", SOUND_TYPES)
        if path:
            self.scare_sound = path
            self._show_sound_name()

    def _clear_sound(self):
        self.scare_sound = None
        self.keep_sound = False
        self.scare_sound_label.configure(text="(none)")

    def _scare_choice(self):
        label = self.scare_size.get()
        size = next((k for k, v in SIZE_LABELS.items() if v == label), "fit")
        return size, int(self.scare_see.get())

    def _preview_scare(self):
        if not self.scare_picture:
            if self.editing:
                return self.sw._say(link.extras["jumpscare_preview_saved"](self.editing))
            return self.sw._say("Choose a picture first.")
        size, see = self._scare_choice()
        self.sw._say(link.extras["jumpscare_preview"](self.scare_picture, self.scare_sound, size, see))

    def _send_scare(self):
        if not self.scare_picture:
            return self.sw._say("Choose a picture first.")
        size, see = self._scare_choice()
        picture, sound = self.scare_picture, self.scare_sound
        self._send_in_background(lambda dev: link.extras["jumpscare_send"](dev, picture, sound, size, see))

    def _send_in_background(self, send):
        dev = self.scare_to.get(self.scare_target.get())
        if not dev:
            return self.sw._say("Pair a PC first, then pick it under Send to.")
        if self.busy:
            return
        self.busy = True
        self.sw._say("Sending...")

        def work():
            try:
                msg = send(dev)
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
        peers = [(s["device_id"], s["name"], s["state"], tuple(sorted(s["peer"].permissions.items())),
                  s["peer"].label) for s in link.peer_states()]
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
        for dev, name, state, perms, label in peers:
            box = ctk.CTkFrame(self.paired_box, fg_color=style.INNER_BG)
            box.pack(fill="x", pady=3)
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=(6, 2))
            ctk.CTkLabel(row, text=f"{name}: {state}", anchor="w", width=360,
                         font=ctk.CTkFont(weight="bold")).pack(side="left")
            ctk.CTkButton(row, text="Remove", width=80, **style.DANGER_BUTTON,
                          command=lambda d=dev, n=name: self._remove(d, n)).pack(side="right")
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=2)
            ctk.CTkLabel(row, text="Call it", anchor="w").pack(side="left")
            e = ctk.CTkEntry(row, width=160, placeholder_text="e.g. Carsen")
            if label != name:
                e.insert(0, label)
            e.pack(side="left", padx=6)
            for ev in ("<Return>", "<FocusOut>"):
                e.bind(ev, lambda _e, d=dev, w=e: self._set_call_name(d, w.get()))
            ctk.CTkLabel(row, text="what you say for this PC, e.g. \"scare Carsen\". Only on this PC.",
                         anchor="w", text_color=style.MUTED).pack(side="left", padx=4)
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

    def _set_call_name(self, device_id, name):
        peer = link.store.get(device_id)
        if not peer or name.strip() == peer.call_name:
            return
        link.store.set_call_name(device_id, name)
        hint = link.extras.get("hint_words")
        if hint:
            hint()
        self.sw._say("Saved.")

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
