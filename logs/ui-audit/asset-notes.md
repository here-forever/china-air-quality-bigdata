# Lanxu / 岚序 — font & mist asset notes

_Owner: `asset-maker` (shared task-3) · last updated 2026-12-26 17:52 +08:00_

Everything below is delivered in the scoped folders only:

- `web/assets/fonts/` — Inter variable + Noto Sans SC (3 variants) + OFL licenses + ready `fonts.css`
- `web/assets/mist/` — 3 mist textures + 1 grain tile
- `logs/ui-audit/mist-preview.jpg` — 1680×1856 contact sheet / in-context proof
- `logs/ui-audit/.cache/assets/` — unshipped sources, generator scripts, screenshots, validation JSON

No production HTML/JS/CSS was edited by me. Scratch scripts and the 17.8 MB Noto source live in `.cache`
and are **not** part of the deliverable.

---

## 1. Final deliverables at a glance

| File | Bytes | KiB | What |
|---|---:|---:|---|
| `web/assets/fonts/inter-latin-var.woff2` | 48,368 | 47.2 | Inter Latin variable, wght 100–900, 230 cps |
| `web/assets/fonts/noto-sans-sc-500.woff2` | 573,164 | 559.7 | Noto Sans SC **static 500**, full 4,710-glyph set |
| `web/assets/fonts/noto-sans-sc-var-lite.woff2` | 681,576 | 665.6 | Noto Sans SC **variable 300–700**, 2,200 CJK (under 700 KB) |
| `web/assets/fonts/noto-sans-sc-var.woff2` | 1,052,244 | 1,027.6 | Noto Sans SC **variable 300–700**, full 4,710-glyph set |
| `web/assets/fonts/fonts.css` | 5,039 | 4.9 | ready @font-face + usage notes (default = static 500) |
| `web/assets/fonts/Inter-OFL.txt` | 4,377 | 4.3 | SIL OFL 1.1 — Inter |
| `web/assets/fonts/NotoSansSC-OFL.txt` | 4,388 | 4.3 | SIL OFL 1.1 — Noto Sans SC |
| `web/assets/mist/mist-veil-1400x800.png` | 221,518 | 216.3 | wide low-frequency haze, RGBA |
| `web/assets/mist/mist-wisp-1000x560.png` | 241,993 | 236.3 | wind-shredded filaments, RGBA |
| `web/assets/mist/mist-bank-700x420.png` | 109,003 | 106.4 | denser low bank / corner accent, RGBA |
| `web/assets/mist/grain-160x160.png` | 18,678 | 18.2 | seamless film-grain tile, RGBA |
| `logs/ui-audit/mist-preview.jpg` | 554,755 | 541.8 | 1680×1856 preview contact sheet (viewed) |

Mist total = 572,514 B (559.1 KiB) for the three mist layers, 591,192 B (577.3 KiB) incl. grain.

**Recommended pick for the page (lead's <700 KB target):** Inter variable + **`noto-sans-sc-var-lite.woff2`**
= 48,368 + 681,576 = **729,944 B (712.8 KiB) of font payload**, in 2 requests, full native 300–700 Chinese weights.
See §2.5 for the two-line swap and the fallback choice (full static `noto-sans-sc-500.woff2`, 559.7 KiB, covers all 3,500).
The static full 500 is also under the original task's 600 KB target by itself.

---

## 2. Fonts

### 2.1 Provenance & licenses

**Inter (Latin variable, 100–900)**
- Fetched from the official Google Fonts CSS2 endpoint `https://fonts.googleapis.com/css2?family=Inter:wght@100..900&display=swap`
  using a modern Chrome User-Agent; the `/* latin */` block's gstatic URL was used as-is:
  `https://fonts.gstatic.com/s/inter/v21/UcC73FwrK3iLTeHuS_nVMrMxCp50SjIa1ZL7.woff2`
- Unmodified official variable WOFF2 (Google Fonts v21), only renamed locally to `inter-latin-var.woff2`.
- 230 code points; `fvar` wght 100–900 (default 400); wOF2.
- License: **SIL Open Font License 1.1**, © 2020 The Inter Project Authors (https://github.com/rsms/inter).
  Full text shipped as `web/assets/fonts/Inter-OFL.txt`.

**Noto Sans SC (Simplified Chinese)**
- Full variable TTF: `https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf`
  (`ofl/notosanssc/NotoSansSC[wght].ttf`), saved to `logs/ui-audit/.cache/assets/NotoSansSC-VF.ttf`
  (17,772,300 B; `fvar` wght 100–900, default 100; 30,890 cmap entries).
- Subset locally with fontTools/pyftsubset and WOFF2-compressed with `fontTools.ttLib.woff2 compress`
  (`brotlicffi` is installed, so real WOF2 works; WOFF fallback not needed).
- License: **SIL Open Font License 1.1**; upstream `ofl/notosanssc/OFL.txt` shipped as
  `web/assets/fonts/NotoSansSC-OFL.txt` (© 2014–2021 Adobe, Reserved Font Name “Source”).
  The subset is a modified version allowed by the OFL; keep the two OFL text files alongside the fonts.
- Attribution line for the page footer if you want one: `Type: Inter & Noto Sans SC — SIL Open Font License 1.1`.

**Common-character reference lists (for the CJK coverage)** — two public 3,500-char lists, identical after parsing:
- `https://raw.githubusercontent.com/shengdoushi/common-standard-chinese-characters-table/master/level-1.txt`
- `https://raw.githubusercontent.com/lqfeng/ChineseCharacters/master/通用规范汉字表(2013)一级字表(3500字).txt`
- Character-frequency ordering for the trimmed variable used the `jieba` dict (`jieba-dict.txt`, 5.07 MB in cache).

### 2.2 What is in each Noto file (verified with fontTools)

| | `noto-sans-sc-500.woff2` | `noto-sans-sc-var-lite.woff2` | `noto-sans-sc-var.woff2` |
|---|---:|---:|---:|
| Bytes / KiB | 573,164 / 559.7 | 681,576 / 665.6 | 1,052,244 / 1,027.6 |
| Flavor / magic | woff2 / `wOF2` | woff2 / `wOF2` | woff2 / `wOF2` |
| `fvar` wght axis | — (static) | 300–700 (default 300) | 300–700 (default 300) |
| `OS/2.usWeightClass` | 500 | 300 (default) | 300 (default) |
| cmap code points | 4,710 | 3,343 | 4,710 |
| CJK (`U+4E00–9FFF`) | 3,567 | **2,200** | 3,567 |
| Non-CJK (punct/Latin/symbols) | 1,143 | 1,143 | 1,143 |
| Level-1 3,500 present | 3,500 / 3,500 | 2,133 / 3,500 | 3,500 / 3,500 |
| Core-49 chars | 49/49 | 49/49 | 49/49 |

Coverage details:
- **Full files** = all 3,500 common level-1 chars + 67 non-level-1 CJK chars seen in the repo/API/geo
  (place names, 岚, 汕, 噶, 霾 …) + the 48 unique required core characters (49 with repeated 风) +
  1,143 non-CJK glyphs (ASCII, Latin-1, digits, `→ ← ↑ ↓ ≤ ≥ ≈ ℃ μ µ ³ · — … “” ‘’ 《》【】、。，；：！？ % + − × ± ° ① ② ③ ✓ ▲ ▼ ● ○` …).
  `fontTools.subset` was given every requested code point available in the Noto source: **4,710 of 6,255**
  requested; 1,545 requested cps (mostly rare `other` chars / unused ranges) do not exist in the VF and were filtered out.
- **Lite variable** = 2,200 CJK, composed as:
  - all **1,351** CJK chars seen in the 75 repo/docs/data/API/geo text sources at build time (1,286 are level-1 + 65 non-level-1),
  - + 2 curated non-level-1 domain chars (`噶`, `霾`) → 67 non-level-1 total,
  - + **847** highest-frequency level-1 chars by jieba character-frequency (ranks below all “must” chars),
  - + all **1,143** non-CJK glyphs (so every symbol, unit, punctuation, circled number etc. is intact).
  This is 2,133/3,500 of the common list and covers **97.71 %** of level-1 character-frequency mass in the jieba dict.
  Dropped = 1,367 lower-frequency level-1 chars. A fresh rescan (17:50) saw 1,350 CJK in current `web/src` copy and
  **0 missing from the lite file**; the lite set contains every character currently used anywhere in the project.
- **Required core string** (all present in every Noto file; checked against cmap):
  `岚序全国空气质量观测台浓度场省界总览地图预警城市简报动态数据北京石河子汕尾优良轻度污染颗粒物臭氧风`
  + required symbols `μg/m³ → ≤ ≥ ≈ ℃` + all tested symbols (`→ ← ↑ ↓ ≤ ≥ ≈ ℃ μ µ ³ · — … “” ‘’ 《》【】、。，；：！？%+−×÷±°①②③✓▲▼●○`) — zero missing in Noto.
- **Inter** (230 cps) has Latin, digits and `↑ ↓ µ ° ³ · −` but **not** `→ ← ≤ ≥ ≈ ℃`, Greek `μ` (U+03BC), or CJK punctuation;
  Noto has all of those. So always keep `"Noto Sans SC"` right after `"Inter"` in the font stack and per-glyph fallback
  works (e.g. the arrow in “AQI →” and the `℃` unit come from Noto; visible in the preview).
- Internal name-table note: the instancer keeps the VF's original name strings (“Noto Sans SC Thin / Regular”) even
  though `OS/2.usWeightClass` is 500 / variable default 300. It is cosmetic only — Chrome resolves the `@font-face`
  family/weight descriptors correctly (verified in §2.4) — don't be surprised if a font inspector shows “Thin”.

### 2.3 Size story — why there are three Noto files

Earlier probes on the full **3,500-char** build showed variable Noto cannot reach <700 KB at that coverage:

| Build on 3,500-char + extras set | WOFF2 size |
|---|---:|
| full variable wght 100–900 | 992.9 KB |
| variable wght 300–700 | 975.8 KB |
| variable wght 400–700 | 939.5 KB |
| static 500 | 529.7 KB (on the 4,143-glyph UI set) |
| final full set static 500 (4,710 cps) | **573,164 B = 559.7 KiB** |
| final full set variable 300–700 (4,710 cps) | **1,052,244 B = 1,027.6 KiB** |
| final trimmed variable 300–700 (2,200 CJK + 1,143 symbols) | **681,576 B = 665.6 KiB** |

So the resolution is: full coverage + single weight → **static 500** (smallest, full 3,500); real 300–700 hierarchy
→ **lite variable** (covers everything the site actually says, 665.6 KiB); full coverage + variable → **full variable**
(1.03 MiB, over budget, but the current `web/src/dashboard.css` points here — see §2.5 for the swap).

Build recipe (`logs/ui-audit/.cache/assets/make_noto.py`, `make_noto_lite.py`):
1. `fontTools.subset NotoSansSC-VF.ttf --unicodes-file=noto-unicodes.txt --output-file=final-var-base.ttf --layout-features=kern,liga,ccmp,locl --no-hinting`
2. Full static 500: `fontTools.varLib.instancer final-var-base.ttf wght=500` → `fontTools.ttLib.woff2 compress` → `noto-sans-sc-500.woff2`
3. Full variable: `... instancer wght=300:700` → `... woff2 compress` → `noto-sans-sc-var.woff2`
4. Lite: rebuild the 2,200-CJK unicode list (`noto-var-lite-unicodes.txt`, U+XXXX per line), subset the base,
   instance `wght=300:700`, compress → `noto-sans-sc-var-lite.woff2`.
5. `validate_fonts.py` re-checks magic/flavor/axes/cmap coverage and writes `font-validation.json`.

Original task target was <600 KB for the Chinese companion; the **static 500** meets that with the full 3,500 set.
The lead's later target was <700 KB; **lite variable** meets that with native 300–700 weights. Both are shipped.

### 2.4 Browser verification (Chrome 158.0.8127.37, headless, HTTP)

Test page `logs/ui-audit/.cache/assets/font-test.html` (served from the local HTTP server on 127.0.0.1:8124,
which was still running at test time) linked `fonts.css` and additionally aliased `noto-sans-sc-var-lite.woff2`
as a 300–700 test face. Result (`font-test-result.json`; raw DOM in `font-test-dom.html`):

- `document.fonts`: `Inter | 100 900 | loaded`, `Noto Sans SC | 500 | loaded`, `NotoLiteTest | 300 700 | loaded`;
  after explicit `document.fonts.load()` all remain `loaded`.
- Network resources actually fetched and decoded:
  - `inter-latin-var.woff2` — transfer 48,668 B, decoded 48,368 B, 9 ms
  - `noto-sans-sc-500.woff2` — transfer 573,464 B, decoded 573,164 B, 13 ms
  - `noto-sans-sc-var-lite.woff2` — transfer 681,876 B, decoded 681,576 B, 82 ms
- **Variable axis is really applied** (canvas ink-pixel counts at 38 px, same text):
  - Noto lite 300 / 500 / 700 → 1,714 / 2,490 / 2,973 ink pixels, three distinct hashes;
  - Inter 300 vs 800 → 1,677 vs 3,043 ink pixels, distinct hashes.
- The 1680 px contact sheet was rendered by the same Chrome from the real `fonts.css`; Chinese and Latin glyphs in
  the preview screenshot confirm the real webfonts are being painted (not system fallback).

This is also the WASM-free “browser-compatible WOF2” check: both static and both variable files decode in Chrome;
fontTools loads all four as `flavor=woff2` and magic `wOF2`.

### 2.5 CSS usage — recommended for the page

**Short version for the current build:** `web/src/dashboard.css` currently declares:

```css
@font-face{font-family:"Inter"; font-weight:100 900; src:url("assets/fonts/inter-latin-var.woff2") format("woff2");}
@font-face{font-family:"Noto Sans SC"; font-weight:300 700; src:url("assets/fonts/noto-sans-sc-var.woff2") format("woff2");}
```

Recommended one-line swap (same family, same 300–700 axis, −362.0 KiB / −35 %):

```css
/* was: noto-sans-sc-var.woff2 (1,027.6 KiB) */
src:url("assets/fonts/noto-sans-sc-var-lite.woff2") format("woff2");   /* 665.6 KiB, covers all current copy */
```

Both files are already in `web/assets/fonts/`, so this is a zero-risk filename change. Keep the full
`noto-sans-sc-var.woff2` only if you need the whole 3,500-char list; otherwise no need to load it. If
new Chinese copy is added later and includes a character outside the lite set, the browser falls back per glyph
to `"PingFang SC"/"Microsoft YaHei"` from the stack — or just return to the full variable file. Ping me and I can
re-scan and rebuild the lite subset.

Standalone CSS snippet (what `web/assets/fonts/fonts.css` implements; default there is static 500):

```html
<link rel="stylesheet" href="assets/fonts/fonts.css">
```
```css
/* Option B — variable 300–700, under 700 KB; best visual hierarchy. */
@font-face{font-family:"Inter";font-style:normal;font-weight:100 900;font-display:swap;
  src:url("assets/fonts/inter-latin-var.woff2") format("woff2")}
@font-face{font-family:"Noto Sans SC";font-style:normal;font-weight:300 700;font-display:swap;
  src:url("assets/fonts/noto-sans-sc-var-lite.woff2") format("woff2")}

:root{--font:"Inter","Noto Sans SC","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif}
body{font-family:var(--font);-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale;
  text-rendering:optimizeLegibility;font-feature-settings:"kern" 1,"liga" 1,"ccmp" 1}
```

- Set **real weights** with the variable face: body 400, labels 500, eyebrows/section labels 600, display 700.
  Chinese at 300 is available for very light large text but gets thin at 11–12 px — use 400+ for small copy.
- If you only link `fonts.css` unchanged, it serves the **static 500** face (all weights resolve to the 500 design,
  with synthetic bold for 600–700); that is the full-coverage, smallest option.
- URL prefix: `assets/fonts/...` works from root-level HTML / `web/index.html`; from `web/css/*.css` it would be
  `../assets/fonts/...`; from the inline rules in `web/src/dashboard.css` (injected into root-level page) the current
  `assets/fonts/...` prefix is correct. Or simply link `assets/fonts/fonts.css`.
- Do not add `unicode-range`; the subset cmap already limits coverage, and fallback to Noto from Inter is per glyph.
- Optional small typographic guard for the numbers: Inter's tabular figures are already enabled by the page's
  `font-variant-numeric: tabular-nums`; `font-feature-settings:"tnum" 1` is a harmless belt-and-braces addition.

### 2.6 Font caveats

- The lite variable is a **content-aware** subset: with the current copy (re-scanned 17:50, 1,350 CJK) it is complete;
  arbitrary user-entered or later-added Chinese outside its 2,200 CJK set will fall back to system Chinese fonts
  (if the stack has them). The full static/var files cover the complete 3,500 common set + all project strings.
- `noto-sans-sc-var-lite.woff2`'s default instance is wght **300**; always supply `font-weight` on elements (or
  inherit a body weight) — unpainted default would be light, not 400. The `@font-face` in `fonts.css` declares `300 700`.
- Inter latin subset has 230 glyphs, no Cyrillic/Greek; `μ` (Greek mu, U+03BC) falls to Noto, `µ` (micro sign,
  U+00B5) is in both. Units like `μg/m³`, `→`, `℃`, `≤` rely on Noto being second in the stack.
- Only Chrome 158 was tested (the tool available here). WOF2 support is universal in evergreen browsers
  (Chrome/Edge 36+, Firefox 39+, Safari 12+); the two families use plain `format("woff2")`, no COLR/CSS features.

---

## 3. Mist & grain textures

All are fully procedural (numpy/scipy/PIL) — no stock images, no text, no license encumbrance (original work for this
project). Generator: `logs/ui-audit/.cache/assets/make_mist.py` (seed-stable, re-runnable, seconds).

| File | Dims | Bytes | Alpha max | Alpha mean | Coverage >2 % alpha | Border alpha | Suggested role |
|---|---:|---:|---:|---:|---:|---:|---|
| `web/assets/mist/mist-veil-1400x800.png` | 1400×800 | 221,518 | 186/255 = 0.729 | 0.0675 | 36.7 % | 0 | broad low-frequency veil, mid/lower-left |
| `web/assets/mist/mist-wisp-1000x560.png` | 1000×560 | 241,993 | 198/255 = 0.776 | 0.0715 | 36.1 % | 0 | wind-shredded thin filaments, upper/center-right |
| `web/assets/mist/mist-bank-700x420.png` | 700×420 | 109,003 | 222/255 = 0.871 | 0.167 | 48.8 % | 0 | denser low bank / corner pool, lower-left |
| `web/assets/mist/grain-160x160.png` | 160×160 | 18,678 | 20/255 = 0.078 | 0.055 | — | — | seamless film grain (exact periodic tile) |

**Look & construction**
- RGB is near-white / light warm-neutral grey (≈243–255), **straight (non-premultiplied) alpha**; tint-neutral so CSS
  opacity + `mix-blend-mode: screen` (or `soft-light`) decides colour. Use `screen` for haze lightening, `soft-light`
  for the grain; do not bake in a colour.
- FFT fractal noise (1/f^β) in 3 bands (low broad + mid wisps + fine detail), domain-warped; `wisp` adds ridged
  filaments for wind-shredded streaks; `veil` is wide & soft; `bank` is denser with a tighter corner envelope.
- Rendered at 1.35–1.5× and Lanczos-downsampled; **alpha is edge-faded to exactly zero on all four borders**
  (border alpha max = 0) so no rectangular cut is visible even without a mask.
- **Seamless-ish**: not a toroidal repeat of the cloud itself — the edges fade to zero, so a horizontal repeat has a
  clean fade at the join (contact sheet's “tiling check” row uses `repeat-x`; no hard seam). Best practice: use
  `no-repeat` with `background-size: cover/100% 100%` inside an `overflow:hidden` stage, drift with a transform that
  never exposes an edge (or blend at low opacity). Do not tile vertically.
- Grain tile is a true seamless 160×160 FFT-periodic tile: many fine white speckles, alpha 0–7.8 %; tile at native
  160 px via `background-size:160px 160px; repeat`. It reads as photographic grain, not noise dirt, at ~0.55–0.7 soft-light.

**Preview contact sheet:** `logs/ui-audit/mist-preview.jpg` — 1680×1856, 554,755 B (JPEG q90, viewed with read_image).
Built from `logs/ui-audit/.cache/assets/preview.html` (screenshot `preview-1680.png`, cropped from 1680×2000 at content
end y=1808 to 1680×1856; extra 48 px bottom pad). Contents:
1. **Hero 1440×900 in context** — the real `map-plate-world-ink-1440x900.jpg` with `mist-veil` screen 0.22,
   `mist-wisp` screen 0.24, `mist-bank` screen 0.19, `grain` soft-light 0.70, plus a **mock** glass KPI card / brand /
   3 city callouts using real numbers from `data-brief.md` (2026-12-11: 334 cities, AQI 54.3 良, 16 cities >100,
   石河子 141.4 轻度污染, 汕尾 12.1 优, 北京 64.4 良; “较前日 +9.7”). Marked
   “MOCK UI FOR TEXTURE-IN-CONTEXT ONLY — NOT PRODUCTION LAYOUT”; it is just to judge the textures behind UI.
2. **Asset cards** at boosted opacity 0.68 (grain 0.95) so alpha structure is easy to judge.
3. **Tiling check** — `repeat-x` strips over the map, “SEAM α 0”.
- Visual read: mist behaves like atmospheric haze/fog, no cartoon blobs, no banding or hard rectangle; text stays
  crisp; the hero shows the veil lifting the lower-left ocean and wisps across the east, while the KPI card and map
  labels remain legible. The tiling strips show no visible join. The preview is a contact sheet, not a final layout.

**Recommended CSS integration** (independent of your dashboard CSS; adapt class names):

```css
.map-stage{position:relative;overflow:hidden;isolation:isolate}
.map-stage > .mist{
  position:absolute; pointer-events:none; background-repeat:no-repeat; background-position:center;
  background-size:100% 100%; mix-blend-mode:screen; will-change:transform; z-index:2;
  animation:lanxu-mist-drift 68s ease-in-out infinite alternate;
}
.mist--veil{ left:-5%; top:-6%; width:112%; height:112%; opacity:.20;      /* range .16–.24 */
  background-image:url("assets/mist/mist-veil-1400x800.png"); animation-duration:64s; }
.mist--wisp{ left:30%; top:-8%; width:78%; height:82%; opacity:.15;        /* range .14–.24 */
  background-image:url("assets/mist/mist-wisp-1000x560.png"); animation-duration:68s; animation-delay:-12s; }
.mist--bank{ left:-6%; bottom:-8%; width:58%; height:58%; opacity:.14;     /* range .12–.20 */
  background-image:url("assets/mist/mist-bank-700x420.png"); animation-duration:80s; animation-delay:-30s; }

@keyframes lanxu-mist-drift{
  from{ transform:translate3d(-4%,0,0) scale(1.04); }
  to  { transform:translate3d( 4%,0,0) scale(1.04); }   /* slow left→right drift; alternate = gentle return */
}

.grain{position:absolute; inset:0; z-index:5; pointer-events:none; opacity:.62; /* .55–.70 soft-light, or .04–.08 screen */
  mix-blend-mode:soft-light; background:url("assets/mist/grain-160x160.png") repeat;
  background-size:160px 160px;}

@media (prefers-reduced-motion: reduce){
  .map-stage > .mist{animation:none; transform:none}
}
```

- Layer order: map < mist (screen, z 2–4) < cards/labels (z 10+) ; grain above everything at z 5 in a
  pointer-events:none layer. Keep `isolation:isolate` on the stage so `screen` doesn't blend with the page beyond it.
- Drift durations 64 / 68 / 80 s with different negative delays read as independent slow air masses; `alternate`
  gives a gentle return (no jump). Animate **transform only** (compositor); don't animate `background-position`/`filter`
  on full-stage layers. `scale(1.04)` + inset bleed guarantees no edge is exposed during the ±4 % travel.
- Opacity guidance (over this dark map): veil 0.16–0.24, wisp 0.14–0.24, bank 0.12–0.20, grain 0.55–0.70 soft-light
  (or 0.04–0.08 with `screen`). Values above the top of these ranges start to look like fog rather than atmosphere;
  the contact-sheet cards are intentionally at 0.68 to show the alpha shape.
- Combine at most 2–3 mists; veil + wisp is the base pair, bank is optional corner depth.

**Current page state (read-only observation, 17:44)** — `web/src/dashboard.css` already points at:
`.mist-a` → `mist-veil-1400x800.png` opacity .17; `.mist-b` → `mist-wisp-1000x560.png` opacity .11;
`.grain` → `grain-160x160.png` opacity .62, `soft-light`, 160 px. All filenames exist exactly as referenced.
Suggestions only (I did not touch the file): raising `.mist-b` from .11 to .14–.17 makes the filaments read a bit more
on the right; `.mist-a` .17 is already in the good range; optionally add the bank as a shallow bottom-left layer at
.12–.16 with an 80 s alternate drift if you want a third depth layer; grain at .62 is good (if it feels heavy,
.55–.60; if it disappears over bright desert, .65–.70). No changes required — the current values are tasteful.

---

## 4. Verification checklist (all passed)

- [x] `web/assets/fonts/`: Inter variable 100–900 (48,368 B) + Noto Sans SC full static 500 (573,164 B) +
      lite variable 300–700 (681,576 B, <700 KB) + full variable (1,052,244 B); all wOF2 / `flavor=woff2`.
- [x] OFL 1.1 texts present: `Inter-OFL.txt` (4,377 B), `NotoSansSC-OFL.txt` (4,388 B).
- [x] Required core string 49/49 in all Noto files; symbols (`→ ← ↑ ↓ ≤ ≥ ≈ ℃ μ µ ³ · — … “” 《》【】、。，；：！？ % + − × ± ° ①②③ ✓ ▲ ▼ ● ○`) all present in Noto.
- [x] Current project Chinese copy: 1,350 CJK observed (17:50 rescan; 1,351 at build) — 0 missing from both lite var and full files; extras 67/67 present.
- [x] Chrome 158: all 3 loaded faces decode; variable axis changes rasterised ink (Noto 300/500/700 and Inter 300/800); real text rendered with webfonts in the 1680 px contact sheet.
- [x] Mist: 3 RGBA PNGs 1400×800 / 1000×560 / 700×420 + seamless 160×160 grain; border alpha 0; straight alpha; white/grey RGB; contact sheet `logs/ui-audit/mist-preview.jpg` viewed with read_image (hero in context + boosted cards + tiling strips).
- [x] No writes outside `web/assets/fonts`, `web/assets/mist`, `logs/ui-audit/asset-notes.md` (plus `logs/ui-audit/mist-preview.jpg` preview & `.cache/assets` scratch, as instructed).

## 5. Reproduce / verify

```powershell
# 在仓库根目录执行
# font validation (coverage, axes, magic) → logs/ui-audit/.cache/assets/font-validation.json
python logs\ui-audit\.cache\assets\validate_fonts.py
# rebuild fonts (if lists change):
python logs\ui-audit\.cache\assets\collect_chars.py      # repo + API scan → seen_cjk.txt / extra_chars.txt
python logs\ui-audit\.cache\assets\build_unicodes.py     # → noto-unicodes.txt
python logs\ui-audit\.cache\assets\make_noto.py          # full static 500 + full var
python logs\ui-audit\.cache\assets\make_noto_lite.py     # lite-2200 base → instance 300–700 → woff2 (copy to fonts/)
# rebuild mist + preview:
python logs\ui-audit\.cache\assets\make_mist.py          # → web/assets/mist/*.png + mist-stats.json
# preview: serve repo root on 127.0.0.1:8124 and headless-screenshot cache/preview.html
```

Scratch/source artifacts in `logs/ui-audit/.cache/assets/`: `NotoSansSC-VF.ttf` (17.8 MB source),
`final-var-base.ttf`, `final-static500.ttf`, `final-var-300-700.ttf`, `lite-2200*.{ttf,woff2}`,
`axis_probe.py`, `size_probe.py`, lists (`hanzi-level1-*.txt`, `level1_chars.txt`, `seen_cjk.txt`,
`extra_chars.txt`, `noto-unicodes.txt`, `noto-var-lite-unicodes.txt`), `make_mist.py`,
`preview.html`, `preview-1680.png`, `preview-hero-crop.jpg`, `font-test.html` / `font-test-dom.html` /
`font-test-result.json`, `font-validation.json`, `mist-stats.json`. Not production assets; safe to leave in `logs`.

## 6. Open items / notes for lead

1. **Swap** `web/src/dashboard.css` Noto `src` to `noto-sans-sc-var-lite.woff2` for the <700 KB target
   (all current Chinese copy covered; sees §2.5). Current full-var reference is 1.03 MiB, over the 700 KB goal.
2. `fonts.css` defaults to the full static 500 face; Option B (lite var) is in a commented block. Link the stylesheet
   or take the inline rules from §2.5 — don't load two different Noto faces for the same family/weight range.
3. If the page copy changes after this note, re-run `collect_chars.py` and check `seen - lite`; if non-empty either
   switch to the full variable/static files or ask me to rebuild the lite subset (a few minutes).
4. Mist files match the current dashboard CSS paths; optional bank layer + minor opacity nudges in §3.
5. Preview is a texture contact sheet (mock UI), not a production layout; final page QA is the lead's.
