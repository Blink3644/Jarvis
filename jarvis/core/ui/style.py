"""The look of Jarvis's windows (settings, the "?" tests list, small dialogs): colours, fonts and button styles.

One place for the palette, so every window matches. Colours are (light mode, dark mode) pairs, the way
customtkinter takes them. The accent is a deeper shade of the HUD panel's cyan (overlay.THEMES["hud"]),
dark enough that white button text stays readable.

apply_theme(ctk) must run before the first widget is made; SettingsWindow does it in __init__.
"""
import logging

log = logging.getLogger(__name__)

ACCENT = ("#1786b0", "#1a8cba")          # main buttons, switches, sliders
ACCENT_HOVER = ("#126c8f", "#14739a")
ACCENT_TEXT = ("#0f7aa3", "#35d8ff")     # section headings, the JARVIS name, search hits
WINDOW_BG = ("gray94", "#17191b")
SIDEBAR_BG = ("gray88", "#1f2224")
CARD_BG = ("#ffffff", "#24272a")         # the rounded boxes that group settings
INNER_BG = ("gray95", "#2c3034")         # a box inside a box (a note row, a provider)
FIELD_BG = ("#ffffff", "#1c1f21")        # text boxes
FIELD_BORDER = ("gray75", "#3d4246")
MENU_BG = ("gray88", "#33373b")          # drop-down lists
MENU_BUTTON = ("gray80", "#3d4246")
TEXT = ("gray10", "#e4e6e8")
MUTED = ("gray40", "gray60")             # hints and "Hardware:" lines
SELECTED_BG = ("gray80", "#2f3337")      # the sidebar page you're on
HOVER_BG = ("gray82", "#2a2e31")
WARNING = ("#b35900", "#f0a04b")         # privacy and "Always" warnings
DANGER = ("#c0392b", "#b3362b")
DANGER_HOVER = ("#a03024", "#922c23")

# Button kinds. The main action of a page is a normal (accent) button.
SECONDARY = {"fg_color": "transparent", "border_width": 1, "border_color": ("gray60", "gray40"),
             "text_color": TEXT, "hover_color": HOVER_BG}
DANGER_BUTTON = {"fg_color": DANGER, "hover_color": DANGER_HOVER, "text_color": "white"}
ROUND_HELP = {"text": "?", "width": 26, "height": 26, "corner_radius": 13, "fg_color": MENU_BUTTON,
              "hover_color": HOVER_BG, "text_color": TEXT}

# Text sizes (customtkinter's default is 13).
TITLE_SIZE = 22
SECTION_SIZE = 11
HINT_SIZE = 12

_OVERRIDES = {
    "CTk": {"fg_color": WINDOW_BG},
    "CTkToplevel": {"fg_color": WINDOW_BG},
    "CTkFrame": {"corner_radius": 10, "fg_color": CARD_BG, "top_fg_color": INNER_BG},
    "CTkButton": {"corner_radius": 8, "fg_color": ACCENT, "hover_color": ACCENT_HOVER,
                  "text_color": ("#ffffff", "#ffffff"), "text_color_disabled": ("gray70", "gray55")},
    "CTkLabel": {"text_color": TEXT},
    "CTkEntry": {"corner_radius": 8, "border_width": 1, "fg_color": FIELD_BG, "border_color": FIELD_BORDER,
                 "text_color": TEXT},
    "CTkCheckBox": {"fg_color": ACCENT, "hover_color": ACCENT_HOVER, "text_color": TEXT},
    "CTkSwitch": {"progress_color": ACCENT, "text_color": TEXT},
    "CTkSlider": {"button_color": ACCENT, "button_hover_color": ACCENT_HOVER, "progress_color": ACCENT},
    "CTkProgressBar": {"progress_color": ACCENT},
    "CTkOptionMenu": {"corner_radius": 8, "fg_color": MENU_BG, "button_color": MENU_BUTTON,
                      "button_hover_color": ACCENT_HOVER, "text_color": TEXT},
    "CTkComboBox": {"corner_radius": 8, "border_width": 1, "fg_color": FIELD_BG, "border_color": FIELD_BORDER,
                    "button_color": MENU_BUTTON, "button_hover_color": ACCENT_HOVER, "text_color": TEXT},
    "CTkTextbox": {"corner_radius": 8, "border_width": 1, "fg_color": FIELD_BG, "border_color": FIELD_BORDER,
                   "text_color": TEXT},
    "DropdownMenu": {"hover_color": ACCENT_HOVER},
    "CTkScrollableFrame": {"label_fg_color": INNER_BG},
}


def apply_theme(ctk) -> None:
    """Load customtkinter's blue theme and swap in the Jarvis colours. Safe to call more than once."""
    try:
        ctk.set_default_color_theme("blue")
        theme = ctk.ThemeManager.theme
        for widget, values in _OVERRIDES.items():
            theme.setdefault(widget, {}).update(values)
    except Exception:                        # an older/newer customtkinter: keep its own look
        log.exception("could not apply the Jarvis colours")


def font(ctk, size=None, bold=False):
    kw = {"weight": "bold"} if bold else {}
    if size:
        kw["size"] = size
    return ctk.CTkFont(**kw)
