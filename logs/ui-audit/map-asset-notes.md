# Map plate asset notes — NASA Blue Marble (October 2004)

**Status:** delivered 2026-12-26 · task-2 · owner `map-scout`
**Recommendation:** use **`web/assets/map/map-plate-world-ink-2880x1800.webp`** (or `.jpg`) as the atlas plate. It is pixel-registered to the lead's 1440×900 world box, already graded to the deep ink-green / bone / celadon palette, and has **no vignette baked in**. Keep **`map-plate-world-raw-2880x1800.jpg`** as the neutral natural-colour fallback if you prefer to tint in CSS.

---

## 1. Source and license

| | |
|---|---|
| Dataset | **NASA Blue Marble: Next Generation with Topography and Bathymetry** — October 2004 monthly composite |
| Landing page | https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry/ (the old Visible Earth URL `https://visibleearth.nasa.gov/images/73909/...` redirects here; month selector `#october`) |
| Direct original downloaded | https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-topography-bathymetry/october/world.topo.bathy.200410.3x21600x10800.jpg |
| Alternative rendition URL (do not use for hi-res) | `https://assets.science.nasa.gov/dynamicimage/assets/science/esd/eo/images/bmng/bmng-topography-bathymetry/october/world.topo.bathy.200410.3x21600x10800.jpg?w=21600&h=10800&fit=clip` — **do not use for hi-res: the dynamicimage endpoint silently caps at 1280×640**. Use the `/content/dam/...` path above. |
| Original file | 21600×10800 JPEG RGB, 27.5 MiB (28,835,957 bytes; `sha256 af9bea6c86e684923d72842e629be0a9401d0d4f0cb76411199c8519519114ce`), downloaded 2026-12-26 |
| Scratch copy | `logs/ui-audit/.cache/map/world.topo.bathy.200410.3x21600x10800.jpg` |
| Global projection | equirectangular / plate carrée, **60 px per degree on both axes**, full globe: x=(lon+180)/360×21600, y=(90−lat)/180×10800; lon −180…180, lat 90…−90 |
| License | **NASA public domain** (U.S. Government work; NASA content generally not subject to copyright in the US) — no CC licence, no share-alike, no commercial restriction in the source licence; educational/informational use explicitly permitted. Not a third-party copyrighted image. Credit requested, not legally mandatory. |
| Required credit text (NASA EO) | “Anyone using or republishing Blue Marble: Next Generation please credit **‘NASA Earth Observatory.’**” |
| Full credit | “Blue Marble: Next Generation was produced by Reto Stöckli, NASA Earth Observatory (NASA Goddard Space Flight Center).” |
| License reference | NASA Images and Media Usage Guidelines — https://www.nasa.gov/nasa-brand-center/images-and-media/ — quote: “NASA content – images, audio, video, and media files used in the rendition of 3-dimensional models, such as texture maps and polygon data in any format – generally are not subject to copyright in the United States. You may use this material for educational or informational purposes, including photo collections, textbooks, public exhibits, computer graphical simulations and Internet Web pages.” Also: “NASA should be acknowledged as the source of the material.” |
| Suggested on-page attribution | `Plate: NASA Blue Marble: Next Generation (Oct 2004) · NASA Earth Observatory / Reto Stöckli, NASA GSFC · public domain` |
| Caveat | Do not use the NASA insignia/logo (not public domain) and do not imply NASA endorsement. This is a course project (educational). |

**Why October:** four 5400×2700 seasonal candidates (Jan / Apr / Jul / Oct) were downloaded and visually compared (`logs/ui-audit/.cache/map/contact_seasons.jpg`). October had the strongest landform contrast: snow-bright Himalaya / Tian Shan, clear tan Taklamakan & Gobi, green east/south, deep blue shelf and trench bathymetry; January is over-snowed in the north, July is flat green and hazier over the Tibetan Plateau. No labels, borders, graticules or text are present in the source.

---

## 2. Deliverables (all under `web/assets/map/`)

### 2.1 Primary — registered to the 1440×900 world box (2880×1800 @2x)

| File | Dim | Format | Size |
|---|---|---|---|
| `map-plate-world-ink-2880x1800.webp` | 2880×1800 | WebP q84 | 670.8 KB |
| `map-plate-world-ink-2880x1800.jpg` | 2880×1800 | JPEG q86 progressive | 959.7 KB |
| `map-plate-world-raw-2880x1800.webp` | 2880×1800 | WebP q86 | 694.3 KB |
| `map-plate-world-raw-2880x1800.jpg` | 2880×1800 | JPEG q88 progressive | 1036.4 KB |
| `map-plate-world-ink-1440x900.webp` / `.jpg` | 1440×900 | WebP / JPEG | 194.6 KB / 270.9 KB |
| `map-plate-world-raw-1440x900.webp` / `.jpg` | 1440×900 | WebP / JPEG | 187.9 KB / 283.9 KB |

`ink` = tone-tested deep ink-green/charcoal grade (recommended). `raw` = untouched natural-colour NASA crop (resized only).

### 2.2 Optional alternate — China-centric 16:9 full-bleed hero

Not registered to the 1440×900 world box; a separate, tighter, China-filling plate for a full-viewport 16:9 background when no world-box overlay is needed.

| File | Dim | Size |
|---|---|---|
| `map-plate-china16x9-ink-3200x1800.webp` / `.jpg` | 3200×1800 | 1029.7 KB / 1364.5 KB |
| `map-plate-china16x9-raw-3200x1800.webp` / `.jpg` | 3200×1800 | 999.5 KB / 1367.9 KB |

Extent **lon 69.0…141.0, lat 15.25…55.75** (72°×40.5°, exactly 16:9), equal scale 44.4444 px/degree:
`x=(lon−69)×3200/72`, `y=(55.75−lat)×1800/40.5`; inverse `lon=69+x×72/3200`, `lat=55.75−y×40.5/1800`.
Source crop: x 14940…19260, y 2055…4485 (4320×2430) → LANCZOS to 3200×1800. China dominates the frame (Hainan, Taiwan, Korea, most of Japan included). Raw preview: `logs/ui-audit/.cache/map/candidate_A2.jpg`; graded preview: `logs/ui-audit/.cache/map/alt_china16x9_ink_preview_1440.jpg`.
Graded luminance for this alt: mean 32.5 %, p50 28.4 %, p95 70.0 %.

---

## 3. Registration and mapping (primary plate)

### 3.1 The lead's world box

```
1440 × 900 CSS-pixel stage
x = 385 + (lon − 70) × 12.5
y = 40  + (54.5 − lat) × 12.5
```

China reference rectangle: lon 70→138 maps to x 385→1235; lat 54.5→17.5 maps to y 40→490 (850×450 px, 12.5 px/deg).

### 3.2 Exact plate extent

Solving the world-box mapping at the four stage edges:

| Edge | Value |
|---|---|
| `lon_min` (left edge, x=0) | **39.2° E** |
| `lon_max` (right edge, x=1440) | **154.4° E** |
| `lat_max` (top edge, y=0) | **57.7° N** |
| `lat_min` (bottom edge, y=900) | **−14.3°** (= 14.3° S) |

Plate size 1440×900 is 16:10; 115.2° lon / 72.0° lat = 1.6 = 1440/900. Scale is **12.5 px/deg on both axes at 1x, 25 px/deg at 2x** (square-degree plate carrée, no cos(lat) correction).

### 3.3 Formulas

**At 2x (2880×1800 asset — continuous, edge-based pixel coordinates):**
```
x2 = (lon − 39.2) × 25          = 770 + (lon − 70) × 25
y2 = (57.7 − lat) × 25          = 80  + (54.5 − lat) × 25
lon = 39.2 + x2 / 25
lat = 57.7 − y2 / 25
```
**At 1x (1440×900, same as the lead's stage):**
```
x = (lon − 39.2) × 12.5         = 385 + (lon − 70) × 12.5
y = (57.7 − lat) × 12.5         = 40  + (54.5 − lat) × 12.5
lon = 39.2 + x / 12.5
lat = 57.7 − y / 12.5
```
The 2x image is exactly `2 ×` the 1x coordinates, so any 1440×900 overlay drawn in stage coordinates lines up with either asset.

**CSS / SVG usage:**
```css
.atlas-stage { position: relative; width: 100%; aspect-ratio: 1440 / 900; overflow: hidden; }
.atlas-stage > img.plate { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.atlas-stage > svg.overlay { position: absolute; inset: 0; width: 100%; height: 100%; }
```
```html
<svg class="overlay" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">…
```
`object-fit: cover` on the 2880×1800 `<img>` and `preserveAspectRatio="xMidYMid slice"` on the SVG both crop the same 16:10 stage identically, so the lon/lat formula keeps holding at any viewport aspect. (Or use `preserveAspectRatio="xMidYMid meet"` on both if you letterbox.) If the stage is authored at 1440×900 and scaled with CSS `transform`/`zoom`, coordinates are simply scaled with it.

**Source crop → output:** source 21600×10800 @ 60 px/deg. Crop box `(13152, 1938) → (20064, 6258)` = 6912×4320 px, then LANCZOS resize ×5/12 → 2880×1800. Check: source x=13152 ↔ lon 39.2; x=20064 ↔ lon 154.4; y=1938 ↔ lat 57.7; y=6258 ↔ lat −14.3. Pixel scale error is zero (all integer boundaries).

### 3.4 What the frame contains

lon 39.2…154.4 E × lat −14.3…57.7 N: all of China (incl. Hainan, Taiwan, South China Sea down past Zengmu Ansha), Korea, Japan, Mongolia, Indochina, India, much of Central Asia / Iran, western Pacific, northern Australia tip, Indonesia. China sits in the centre-upper band as requested: lon 73.5→135.1 ≈ x 428→1199, lat 53.56→18.2 ≈ y 52→494. Nothing is cut off except edges far outside China (eastern Hokkaido is near right edge; far Siberia at top).

---

## 4. Visual character

- **Raw:** natural-colour NASA October 2004 composite — warm tan Taklamakan/Gobi/Thar, snow-white Himalaya & Tian Shan, moss/olive eastern China, rich blue ocean with bathymetric ridges, shelves and the Mariana trench. Photographic, high landform contrast, no labels/borders.
- **Ink grade:** deep ink-green/charcoal atlas, sky and abyss near-black green; shallow shelves and trenches glow muted celadon; land is a gradient from ink-green vegetation → olive → warm sand/bone → bone-white snow. The warm/bone ridges and amber-tan deserts were kept to harmonise with warm amber UI; ocean is cool so celadon/amber overlays separate cleanly. Snow reads as pale bone (max luminance ~90.6 %) and is the only high-key element; median stays 22 %.
- No vignette, graticule, texture grain or labels are baked into the delivered plates. If you want a vignette, add it as a separate CSS layer (suggested: `radial-gradient(ellipse at 50% 42%, transparent 45%, rgba(3,10,8,.55) 100%)`), so it can be tuned against the glass cards.

### Grade recipe (reproducible)
Land luminance gradient map (source perceptual luma, auto-levels 0.035–0.80, contrast 1.06, gamma 0.70) through stops:
`#050f0c → #0c211b → #1e4034 → #3a5f4b → #6a7555 → #9d8d63 → #c5b88c → #eae3c4`.
Ocean mask (`B − max(R,G)` smoothstep 0.012–0.075, bright snow excluded); ocean luma auto-levels 0.012–0.29, contrast 1.06, gamma 1.06, ×0.90 through stops:
`#020b0a → #041714 → #082823 → #0c3c34 → #155148 → #266659`.
Warm/cool mineral modulation from source `R−B` (±14 %) on land; **no vignette**.

**Measured graded plate luminance (sRGB luma, 2880×1800):** mean **25.8 %**, median **22.0 %**, p5 3.5 %, p95 69.3 %, max 90.6 %; land mean 40.4 %, ocean mean 12.4 %. This lands in the requested low-mid 25–45 % mean band. (Raw natural colour mean is ~22 % because of the dark blue ocean; the graded version is what to use for the night-atlas look.)

---

## 5. Verification (previews in `logs/ui-audit/`)

| Preview | What it shows |
|---|---|
| `map-plate-preview-markers-1440x900.jpg` | graded plate + 3 lead-supplied crosshairs **北京 (965, 222.5)**, **石河子 (585, 167.5)**, **汕尾 (952.5, 436.25)** with labels |
| `map-plate-preview-raw-markers-1440x900.jpg` | same three crosses on the raw natural-colour plate |
| `map-plate-preview-geo-alignment-1440x900.jpg` | graded plate + all 35 province outlines from `data/geo/china.json` (thin celadon) + all 390 city dots from `data/geo/city_geo.json` (amber) + the same 3 crosshair rings — alignment proof |
| `.cache/map/geo_zoom_check.jpg` | 2× zoom crops: North China/Beijing, Pearl River/Shanwei, Hainan/Taiwan, Xinjiang/Shihezi |

**Marker check (1440×900 stage):** mapping the dataset coordinates vs the lead's pixel coordinates:

| City | lon, lat (city_geo.json) | mapped (x, y) | lead px | Δ (px) |
|---|---|---|---|---|
| 北京 | 116.4053, 39.9050 | 965.07, 222.44 | 965, 222.5 | +0.07, −0.06 |
| 石河子 | 86.0411, 44.3059 | 585.51, 167.43 | 585, 167.5 | +0.51, −0.07 |
| 汕尾 | 115.3642, 22.7745 | 952.05, 436.57 | 952.5, 436.25 | −0.45, +0.32 |

(using rounded 116.4/39.9 etc. gives the same within 0.1 px). All deltas ≤ 0.52 px at 1440 scale (~0.04°); visually each cross sits on the correct landform: Beijing at the northern edge of the North China Plain / Yanshan foothills, Shihezi on the northern Tian Shan slope in Xinjiang, Shanwei on the eastern Guangdong coast.

**GeoJSON check:** drew `data/geo/china.json` (35 features, MultiPolygon) and `data/geo/city_geo.json` (390 points) with the same formula. Province borders follow the terrain and the coastlines of Shandong/Liaodong, Hainan, Taiwan, Guangdong, and Zhejiang align with the satellite coastline within ~1–2 px at 1440 (~0.1°); no systematic shift was observed — the project geo files are directly compatible with this WGS84 Blue Marble crop. No GCJ-02 offset correction is needed for `data/geo/*` as supplied. (If an external AMap/GCJ-02 coordinate source is later mixed in, convert WGS84→GCJ-02 first.)

**Visual inspection:** raw & graded 1440 previews and the 16:9 alternate were opened with `read_image`; all marker/geo previews were inspected. Recommended: ink 2880×1800.

---

## 6. Caveats / notes for the build

1. **This is 2004 imagery**, a monthly composite — not a current satellite pass. Snow on Himalaya/Tian Shan and some cloud/mountain snow in Siberia (top edge) are part of that October scene, not an error. No political borders are drawn in the raster; it is a physical land-cover/relief plate, not an official map (coastlines are 2004 MODIS).
2. **Projection distortion is intentional:** plate carrée gives equal px per degree on both axes, so at 35°N east–west ground distances are cos 35° ≈ 0.82× the north–south scale. That is what makes the linear lon/lat formula exact; do not apply a cos(lat) correction to the overlay.
3. **Linear coordinates are edge-based continuous** (x=0 is left image edge, not pixel centre 0.5). SVG viewBox coordinates are continuous, so formula matches directly; for `<img>`/CSS background at 100% width it is exact.
4. **The 1440×900 stage is 16:10, not 16:9.** Keep the plate and the overlay in the same box and use matching `cover`/`slice` or `meet`; the mapping then holds. The 16:9 alternate is a separate, non-registered crop for a full-bleed hero.
5. **Do not use the dynamicimage URL** for the 21600 original — it returns 1280×640. The exact source is the `/content/dam/...` file above; a copy is kept at `logs/ui-audit/.cache/map/world.topo.bathy.200410.3x21600x10800.jpg` so no network is needed to regenerate crops.
6. **Attribution** should appear in a credits/footer line (educational project): `NASA Blue Marble: Next Generation (Oct 2004) — NASA Earth Observatory / Reto Stöckli, NASA GSFC · public domain`. Do not use NASA logos, do not imply NASA endorsement.
7. **Graded plate is a derivative artwork** of NASA public-domain imagery (tonal remap only, plus resize/crop); original NASA credit conditions still apply as courtesy. Raw file is the unmodified content (crop + resize only).
8. **Previews are audit artefacts**, not production assets: everything in `logs/ui-audit/*.jpg` is for inspection; production assets live only under `web/assets/map/`. No production HTML/CSS/JS was touched.
9. **Files are under 2 MB each**: primary 2880×1800 ink JPG 0.96 MB / WebP 0.67 MB; raw JPG 1.04 MB / WebP 0.69 MB; 16:9 alternate ~1.0–1.37 MB. Prefer WebP for the site with the JPG as fallback/OG image.
10. **Scratch cache** (`logs/ui-audit/.cache/map/`) holds: 27.5 MB original, 5400×2700 seasonal candidates (jan/apr/jul/oct), `contact_seasons.jpg`, candidate crops, processing scripts (`crop_world.py`, `build_final.py`, `build_alt.py`, `make_previews.py`), previews. Safe to delete before packaging; keep the original if re-crops may be needed.

---

## 7. Reproduce

```powershell
# 在仓库根目录执行；.cache/map 为本地构建缓存（未随仓库分发）
$py = 'python'
$root = (Get-Location).Path
$cache = "$root\logs\ui-audit\.cache\map"
& $py "$cache\crop_world.py" $cache          # 6912×4320 (39.2–154.4E, −14.3–57.7N) → 2880×1800 raw PNG
& $py "$cache\build_final.py" $cache "$root\web\assets\map"   # raw + ink JPG/WebP, 2x and 1x
& $py "$cache\make_previews.py" $root $cache # marker + geo alignment previews
```
(The authoritative mapping lives in `crop_world.py` / `build_final.py`; `build_alt.py` builds the optional 16:9 crop from the source.)

---

## 8. Integrity manifest (`web/assets/map/`, sha256)

| File | sha256 |
|---|---|
| `map-plate-world-ink-2880x1800.webp` | `b8a7fe3e416b7b2195ec9a420a46673434388fd1f62eaa99357bd5d6a2b92282` |
| `map-plate-world-ink-2880x1800.jpg` | `1e64e7f5c063651cf7a3a29e3c56c24a59bd1cffee9b48eefae6e787a26e012a` |
| `map-plate-world-raw-2880x1800.webp` | `04a0a495c362fd1e7409a67d648dbafa77573bed071af39c870ec2c21caab24d` |
| `map-plate-world-raw-2880x1800.jpg` | `6864445bd59cd26160a858f9008b8a6b72e71c57b1a7d7d78ad19d1f310aa6b3` |
| `map-plate-world-ink-1440x900.webp` | `8d2ea96ae415d69cd1ce5fbe441cb46475fe54dd1418bab60c238565a05ed8f7` |
| `map-plate-world-ink-1440x900.jpg` | `efefd71f3fbf1d4d6469347f104084a9c95e6c1be1f50ef1eccb07f16da17486` |
| `map-plate-world-raw-1440x900.webp` | `b58bbab8660121d3f0ff2d7107a38d45eb7453be763ede293041e16abb44651e` |
| `map-plate-world-raw-1440x900.jpg` | `7d5f1ea05cb1b766409d043f512236858e999b9410b4b49ca309df4d2bf33361` |
| `map-plate-china16x9-ink-3200x1800.webp` | `ca45ef41030ccd9fc56a918685a9f118990a572775767fc688050b1d58447be5` |
| `map-plate-china16x9-ink-3200x1800.jpg` | `29750f6cc460345e64bdb031735d88f5cab659c50158eaeab7f1dc6a8c9d8e41` |
| `map-plate-china16x9-raw-3200x1800.webp` | `8eea7923f6ccdb8e95a1424b9b214e24c0cf1bc37d8561344019e27eb69f4ee1` |
| `map-plate-china16x9-raw-3200x1800.jpg` | `0106e5311c7d15c47397214da2cb57bdf3c0e47f318a46f4623b2bba64112f7e` |

Source original: see §1. Preview files in `logs/ui-audit/` are regenerable via `make_previews.py` (not production assets).
