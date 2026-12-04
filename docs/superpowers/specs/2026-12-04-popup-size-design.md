# Pop-up size setting (approved 2026-12-04)

**Why:** the owner wants the pop-up bigger or smaller as a whole: frame, orb, glow and text together,
keeping its shape. Not a drag-to-resize that reflows text.

**Approaches:** (1) bitmap-stretch the rendered picture: rejected, it blurs/pixelates (owner rule: never
visible pixels). (2) multiply the drawing scale (Windows DPI `k`) by the size, so every look redraws at the
target size: chosen, the looks already draw in logical units at any `k`.

**Design:** Settings > Look > "Size of the on-screen panel" slider, 75-150 % in 5 % steps (cfg
`overlay_size`). The pop-up previews while dragging; release saves. Text uses fractional font sizes and
line breaks measured at one fixed size, so lines never re-flow between sizes. The corner nearest the
screen edge stays put when the size changes. Edge-drag width still works on top.
