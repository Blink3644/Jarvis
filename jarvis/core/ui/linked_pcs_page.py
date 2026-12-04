"""Settings > Linked PCs (Jarvis Link: presence, intercom, jumpscares).

The only place where the link is turned on, PCs are linked or removed, and per-PC permissions are set.
Nothing here can be done by voice. Everything on this page saves straight away: the on/off switch,
"Save name", linking and the per-PC switches.

Linking: click Link next to a PC found on the network (or type its address). This PC shows a code and
the other PC pops up "<this PC> wants to link"; the person there types the code (see link_request.py).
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
                     "Nothing is shared or synced between PCs: each keeps its own notes, routines and settings.",
                  wrap=640)
        self.switch = sw._check(p, "link_enabled", c.get("link_enabled", False),
                                "Link this PC with other Jarvis PCs at home")
        if self.switch is not None:
            self.switch.trace_add("write", lambda *_: self._switched())
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(0, 2))
        self.status = ctk.CTkLabel(row, text="", anchor="w", justify="left", wraplength=520)
        self.status.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(row, text="Change name", width=_text_width("Change name"), **style.SECONDARY,
                      command=self._toggle_more).pack(side="right")
        self.more = ctk.CTkFrame(p, fg_color="transparent")          # hidden until "Change name"
        sw._entry(self.more, "link_name", c.get("link_name", ""),
                  "Name of this PC, as other PCs see it (empty = the Windows computer name)", width=220)
        sw._entry(self.more, "link_port", c.get("link_port", DEFAULT_PORT),
                  "Network port (leave at 47390 unless told)", width=80)
        r = ctk.CTkFrame(self.more, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=(2, 4))
        ctk.CTkButton(r, text="Save name", width=100, command=self._save_name).pack(side="right")
        self.more_open = False
        sw._label(p, "Works only on networks Windows calls Private (your home), never on Public Wi-Fi. The first "
                     "time, Windows Firewall asks whether to allow Python: tick Private networks only, then "
                     "Allow.", color="gray60", wrap=640)

        p = sw._section(page, "PCs at home")
        self.code_box = ctk.CTkFrame(p, fg_color=style.INNER_BG, border_width=2, border_color=style.ACCENT)
        top = ctk.CTkFrame(self.code_box, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(10, 0))
        self.code_title = ctk.CTkLabel(top, text="", anchor="w", font=style.font(ctk, bold=True))
        self.code_title.pack(side="left")
        self.code_button = ctk.CTkButton(top, text="Cancel", width=80, **style.SECONDARY, command=self._code_button)
        self.code_button.pack(side="right")
        self.code_hint = ctk.CTkLabel(self.code_box, text="", text_color=style.MUTED, wraplength=520)
        self.code_hint.pack(fill="x", padx=12, pady=(6, 0))
        self.code_label = ctk.CTkLabel(self.code_box, text="", font=style.font(ctk, 40, bold=True))
        self.code_label.pack(fill="x", padx=12)
        self.code_wait = ctk.CTkLabel(self.code_box, text="", text_color=style.MUTED,
                                      font=style.font(ctk, style.HINT_SIZE))
        self.code_wait.pack(fill="x", padx=12, pady=(0, 10))
        self.found_box = ctk.CTkFrame(p, fg_color="transparent")
        self.found_box.pack(fill="x", padx=8)
        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(r, text="Can't see a PC? Make sure Jarvis is open on it with the switch above on.",
                     anchor="w", text_color=style.MUTED).pack(side="left")
        ctk.CTkButton(r, text="Link by address", width=_text_width("Link by address"), **style.SECONDARY,
                      command=self._toggle_addr).pack(side="right")
        self.addr_row = ctk.CTkFrame(p, fg_color="transparent")       # hidden until "Link by address"
        self.addr_entry = ctk.CTkEntry(self.addr_row, width=220, placeholder_text="e.g. 192.168.1.20")
        self.addr_entry.pack(side="left")
        ctk.CTkButton(self.addr_row, text="Link", width=70,
                      command=lambda: self._link(self.addr_entry.get())).pack(side="left", padx=6)
        self.addr_open = False
        self.code_shown = False

        p = sw._section(page, "Linked PCs")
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
                     "Only works if that PC turned on Jumpscares for this PC (under its Linked PCs). Save scares "
                     "with a name to say \"Jarvis, scare Carsen with Foxy\"; star favourites for \"a random "
                     "favourite\". Drag pictures or sounds from File Explorer onto this box to add one. "
                     "No graphics card needed.", color="gray60", wrap=640)
        self.lib_box = ctk.CTkFrame(p, fg_color="transparent")
        self.lib_box.pack(fill="x", padx=8, pady=(2, 4))

        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(r, text="Send to", anchor="w").pack(side="left")
        self.scare_target = ctk.CTkOptionMenu(r, values=["(no PCs linked)"], width=150)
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
        names = list(self.scare_to) or ["(no PCs linked)"]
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
        if link.listening:
            self.status.configure(text=f"On. Other PCs see it as {link.name}.")
        else:
            self.status.configure(text=link.status)
        self._draw_code(link.pairing_status())
        found = [(f["device_id"], f["name"], f["address"], f["port"]) for f in link.found()]
        peers = [(s["device_id"], s["name"], s["state"], tuple(sorted(s["peer"].permissions.items())),
                  s["peer"].label) for s in link.peer_states()]
        key = (found, peers, link.listening)
        if key != self._shown:
            self._shown = key
            self._draw(found, peers)
            self._scare_targets(peers)

    def _draw(self, found, peers):
        ctk = self.ctk
        for box in (self.found_box, self.paired_box):
            for w in box.winfo_children():
                w.destroy()
        if not found:
            text = ("Looking for other Jarvis PCs on your home network..." if link.listening
                    else "Switch on the link above to see the Jarvis PCs in your home.")
            ctk.CTkLabel(self.found_box, text=text, anchor="w", text_color=style.MUTED).pack(fill="x", pady=4)
        for dev, name, addr, port in found:
            row = ctk.CTkFrame(self.found_box, fg_color=style.INNER_BG)
            row.pack(fill="x", pady=3)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=12, pady=6)
            ctk.CTkLabel(info, text=name, anchor="w", font=style.font(ctk, bold=True)).pack(fill="x")
            ctk.CTkLabel(info, text="Not linked yet", anchor="w", text_color=style.MUTED,
                         font=style.font(ctk, style.HINT_SIZE)).pack(fill="x")
            ctk.CTkButton(row, text="Link", width=70,
                          command=lambda a=f"{addr}:{port}", n=name: self._link(a, n)).pack(side="right", padx=10)
        if not peers:
            ctk.CTkLabel(self.paired_box, text="None yet. PCs you link show up here, with what each one may do "
                                               "on this PC.", anchor="w", text_color=style.MUTED).pack(fill="x")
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
    # ---- this PC: switch and name (save straight away)
    def _save_link(self, **changes):
        from jarvis.core import config
        cfg = dict(self.sw.cfg)
        cfg.update(changes)
        try:
            config.save(cfg)
        except OSError:
            log.exception("could not save the link settings")
            return self.sw._say("Couldn't save. Details are in the log.")
        self.sw.cfg = cfg
        self.sw.h.call("apply", cfg)

    def _switched(self):
        on = bool(self.switch.get())
        if on == bool(self.sw.cfg.get("link_enabled")):
            return
        self._save_link(link_enabled=on)
        self.sw._say("Link on. Looking for PCs at home..." if on else "Link off.")
        link.recheck()

    def _toggle_more(self):
        self.more_open = not self.more_open
        if self.more_open:
            self.more.pack(fill="x", after=self.status.master)
        else:
            self.more.pack_forget()

    def _save_name(self):
        from ..safe_text import safe_line
        v = self.sw.vars
        name = safe_line(v["link_name"].get(), 40)
        try:
            port = int(str(v["link_port"].get()).strip())
        except ValueError:
            port = -1
        if not 1024 <= port <= 65535:
            return self.sw._say("The network port must be a number from 1024 to 65535.")
        self._save_link(link_name=name, link_port=port)
        self.sw._say("Saved.")
        self._toggle_more()

    # ---- linking: this PC shows a code, the other PC types it in its popup
    def _toggle_addr(self):
        self.addr_open = not self.addr_open
        if self.addr_open:
            self.addr_row.pack(fill="x", padx=8, pady=(2, 6))
        else:
            self.addr_row.pack_forget()

    def _link(self, address, name=""):
        if self.busy:
            return
        address = (address or "").strip()
        if not address:
            return self.sw._say("Type the other PC's address, or click Link next to a PC in the list.")
        self.busy = True
        self.sw._say(f"Asking {name or address} to link...")

        def work():
            try:
                link.request_link(address, name)
                msg = ""
            except LinkError as e:
                msg = str(e)
            except Exception:
                log.exception("link request failed")
                msg = "Linking went wrong. Details are in the log."

            def done():
                self.busy = False
                if msg:
                    self.sw._say(msg)
                else:
                    self.addr_entry.delete(0, "end")
                self.refresh()
            self.sw._later(done)
        threading.Thread(target=work, name="link-request", daemon=True).start()

    def _code_button(self):
        """Cancel while waiting; OK once it's over (linked, ran out or too many wrong tries)."""
        link.cancel_pairing()
        self.refresh()

    def _big_code(self, show):
        """The big code and its 'waiting' line only take space while there is a code to type."""
        if show == getattr(self, "_big_shown", True):
            return
        self._big_shown = show
        if show:
            self.code_hint.pack_configure(pady=(6, 0))
            self.code_label.pack(fill="x", padx=12)
            self.code_wait.pack(fill="x", padx=12, pady=(0, 10))
        else:
            self.code_label.pack_forget()
            self.code_wait.pack_forget()
            self.code_hint.pack_configure(pady=(6, 12))

    def _draw_code(self, st):
        """The code box at the top of 'PCs at home' (only while this PC is linking)."""
        if not st:
            if self.code_shown:
                self.code_box.pack_forget()
                self.code_shown = False
            return
        who = st.get("target_name") or "the other PC"
        state = st["state"]
        if state == "waiting":
            self.code_title.configure(text=f"Linking with {who}")
            self.code_hint.configure(text=f"A box just popped up on {who}. Type this code there:")
            self._big_code(True)
            self.code_label.configure(text=f"{st['code'][:3]} {st['code'][3:]}")
            m, sec = divmod(st["seconds_left"], 60)
            self.code_wait.configure(text=f"Waiting for {who} (the code works for {m}:{sec:02d} more)")
            self.code_button.configure(text="Cancel")
        else:
            self.code_title.configure(text=f"Linked with {st['peer_name']}" if state == "paired"
                                      else f"Not linked with {who}")
            self.code_hint.configure(text={
                "paired": "Done. Choose what it may do on this PC under Linked PCs below.",
                "expired": "The code ran out. Click Link again to get a new one.",
                "failed": "Too many wrong tries. Click Link again to get a new code.",
            }.get(state, ""))
            self._big_code(False)
            self.code_button.configure(text="OK")
        if not self.code_shown:
            self.code_box.pack(fill="x", padx=8, pady=(2, 6), before=self.found_box)
            self.code_shown = True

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
                                                    f"you link them again."):
            return
        link.remove(device_id)
        self.sw._say(f"Removed {name}.")
        self.refresh()
