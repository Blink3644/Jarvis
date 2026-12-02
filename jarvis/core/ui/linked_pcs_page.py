"""Settings > Linked PCs (Jarvis Link v1: presence + intercom).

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
        self._shown = (None, None)
        self.busy = False
        link.recheck()
        self._poll()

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
