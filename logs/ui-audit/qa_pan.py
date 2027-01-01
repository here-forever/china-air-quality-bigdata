# -*- coding: utf-8 -*-
"""Map pan audit: drag, clamp, detail follow, reset, keyboard, resize,
touch (horizontal pan / vertical page scroll), inertia and reduced motion.

Run with the local server on :8077 (python scripts/11_serve.py --port 8077).
"""
import math
import time
import sys
from playwright.sync_api import sync_playwright
from qa_common import reset_ops

OUT = 'logs/ui-audit'
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'
BASE = 'http://127.0.0.1:8077'
HOME_1440 = (24.21, 50.86)
HOME_390 = (-33.83, 27.66)
PASS = 0
FAIL = []


def check(name, cond, extra=''):
    global PASS
    if cond:
        PASS += 1
        print('  ok  ' + name)
    else:
        FAIL.append((name, str(extra)))
        print('  FAIL ' + name + (' — ' + str(extra) if extra != '' else ''))


def near(a, b, tol=0.8):
    return abs(a - b) <= tol


ST = """() => {
  const w = document.querySelector('.world'), m = document.querySelector('#map');
  const d = document.querySelector('#detail');
  const wr = w.getBoundingClientRect(), mr = m.getBoundingClientRect();
  const num = s => parseFloat(w.style.getPropertyValue(s)) || 0;
  return {
    mx: num('--mx'), my: num('--my'),
    cls: m.className, htmlCls: document.documentElement.className,
    resetHidden: document.querySelector('#mapReset').hidden,
    resetVisible: !!document.querySelector('#mapReset').offsetParent,
    chips: document.querySelector('#chips').className,
    onChips: document.querySelectorAll('.lchip.on').length,
    open: d.classList.contains('open'), city: document.querySelector('#dCity').textContent,
    world: [wr.left, wr.top, wr.right, wr.bottom],
    map: [mr.left, mr.top, mr.right, mr.bottom],
    sy: window.scrollY, sx: window.scrollX,
    hint: getComputedStyle(document.querySelector('.maphint')).opacity,
    hintVis: getComputedStyle(document.querySelector('.maphint')).visibility,
    settling: m.classList.contains('settling'),
    dragging: m.classList.contains('dragging'),
    active: document.activeElement ? document.activeElement.id : ''
  };
}"""

ANCHOR = """(city) => {
  const r = document.querySelector(`.marker[data-city="${city}"] .mcore`).getBoundingClientRect();
  return [r.left + r.width / 2, r.top + r.height / 2];
}"""

DETAIL = """(city) => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const R = e => { const r = e.getBoundingClientRect(); return {l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height}; };
  const d = R(q('#detail'));
  const overlaps = [];
  qa('.brandgroup,.usergroup,.search,#bell,#profile,.card,.chips,.rail,.zoomctl').forEach(e => {
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none' || e.offsetParent === null) return;
    const r = R(e); const ox = Math.max(0, Math.min(d.r, r.r) - Math.max(d.l, r.l));
    const oy = Math.max(0, Math.min(d.b, r.b) - Math.max(d.t, r.t));
    if (ox * oy > 1.5) overlaps.push([e.className || e.id, Math.round(ox * oy)]);
  });
  qa('.marker').forEach(m => {
    if (m.dataset.city === city) return;
    for (const part of m.querySelectorAll('.mpill,.mcore')) {
      const r = R(part); const ox = Math.max(0, Math.min(d.r, r.r) - Math.max(d.l, r.l));
      const oy = Math.max(0, Math.min(d.b, r.b) - Math.max(d.t, r.t));
      if (ox * oy > 1.5) overlaps.push(['pin:' + m.dataset.city, Math.round(ox * oy)]);
    }
  });
  return {d: [d.l, d.t, d.w, d.h], overlaps, open: q('#detail').classList.contains('open'), city: q('#dCity').textContent};
}"""


def covers(s, tol=2.0):
    w, m = s['world'], s['map']
    return w[0] <= m[0] + tol and w[1] <= m[1] + tol and w[2] >= m[2] - tol and w[3] >= m[3] - tol


def in_view(d, w=1440, h=900):
    return d[0] >= 10 and d[1] >= 10 and d[0] + d[2] <= w - 10 and d[1] + d[3] <= h - 10


def drag(p, x1, y1, x2, y2, steps=10, hold=170):
    p.mouse.move(x1, y1)
    p.mouse.down()
    p.mouse.move(x2, y2, steps=steps)
    p.wait_for_timeout(hold)       # idle before release → no fling
    p.mouse.up()


def swipe(cdp, x1, y1, x2, y2, steps=12, delay=0.016, hold=0.04):
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [
        {'x': x1, 'y': y1, 'id': 1, 'radiusX': 4, 'radiusY': 4, 'force': 1}]})
    time.sleep(hold)
    for i in range(1, steps + 1):
        x = x1 + (x2 - x1) * i / steps
        y = y1 + (y2 - y1) * i / steps
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [
            {'x': x, 'y': y, 'id': 1, 'radiusX': 4, 'radiusY': 4, 'force': 1}]})
        time.sleep(delay)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    time.sleep(0.45)


reset_ops()
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=CHROME, headless=True)

    # ── 1. Desktop, static home frame ────────────────────────────────
    print('\n== 1. Home frame (1440×900, ?still) ==')
    ctx = br.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    p = ctx.new_page()
    errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.on('console', lambda m: errs.append('console:' + m.text) if m.type == 'error' else None)
    p.goto(BASE + '/?still', wait_until='domcontentloaded')
    p.wait_for_timeout(800)
    s = p.evaluate(ST)
    print('  home:', round(s['mx'], 2), round(s['my'], 2), '| world', [round(v) for v in s['world']])
    check('1440 home pan is anchored on 石河子 (mx≈24.21, my≈50.86)', near(s['mx'], HOME_1440[0]) and near(s['my'], HOME_1440[1]), (s['mx'], s['my']))
    check('1440 home world still covers the viewport', covers(s), s['world'])
    shz = p.evaluate(ANCHOR, '石河子')
    check('石河子 anchor rests at the old 1440×900 spot (585.5, 167.4)', near(shz[0], 585.5, 1.5) and near(shz[1], 167.4, 1.5), shz)
    for cname in ('北京', '汕尾'):
        a = p.evaluate(ANCHOR, cname)
        check(f'{cname} pin is still inside the 1440×900 viewport after zoom', 20 < a[0] < 1420 and 20 < a[1] < 880, a)
    check('reset chip is hidden at home and chips stay at the original slot', s['resetHidden'] and 'has-reset' not in s['chips'] and s['onChips'] == 2, (s['chips'], s['onChips']))
    hd = p.evaluate("""() => { const d=document.querySelector('.hint-d'), m=document.querySelector('.hint-m'), h=document.querySelector('.maphint').getBoundingClientRect(), mp=document.querySelector('#map').getBoundingClientRect(); return {d:getComputedStyle(d).display, m:getComputedStyle(m).display, txt:document.querySelector('.hint-d').textContent, r:[h.left,h.top,h.right,h.bottom], map:[mp.left,mp.top,mp.right,mp.bottom], vis:getComputedStyle(document.querySelector('.maphint')).visibility, op:getComputedStyle(document.querySelector('.maphint')).opacity}; }""")
    check('desktop drag hint is visible with its own copy, inside the map', hd['d'] != 'none' and hd['m'] == 'none' and '双击复位' in hd['txt'] and hd['vis'] == 'visible' and float(hd['op']) > .9 and hd['r'][0] >= hd['map'][0] and hd['r'][2] <= hd['map'][2] and hd['r'][1] >= hd['map'][1] and hd['r'][3] <= hd['map'][3], hd)
    check('no page errors / no page scroll at home', not errs and s['sy'] == 0, errs)
    p.screenshot(path=OUT + '/qa-1440-pan-home.png')

    # ── 2. Drag with detail open: card follows, never closes, lands clear ──
    print('\n== 2. Detail follows the pin, lands clean, reset restores ==')
    p.locator('.marker[data-city="石河子"] .mpill').click()
    p.wait_for_timeout(420)
    d0 = p.evaluate(DETAIL, '石河子')
    s0 = p.evaluate(ST)
    check('detail opens on 石河子 at the zoomed home frame without overlaps', d0['open'] and len(d0['overlaps']) == 0, d0)
    p.mouse.move(780, 530)
    p.mouse.down()
    p.mouse.move(710, 505, steps=9)
    p.wait_for_timeout(150)
    mid = p.evaluate(ST)
    dm = p.evaluate(DETAIL, '石河子')
    print('  mid drag: world', round(mid['mx'] - s0['mx'], 1), round(mid['my'] - s0['my'], 1), 'detail', round(dm['d'][0] - d0['d'][0], 1), round(dm['d'][1] - d0['d'][1], 1))
    check('drag left/up pans the world by the pointer delta (-70, -25)', near(mid['mx'] - s0['mx'], -70, 1.2) and near(mid['my'] - s0['my'], -25, 1.2), (mid['mx'] - s0['mx'], mid['my'] - s0['my']))
    check('an open detail card follows its pin 1:1 while dragging', near(dm['d'][0] - d0['d'][0], -70, 1.5) and near(dm['d'][1] - d0['d'][1], -25, 1.5) and dm['open'], (dm['d'], d0['d']))
    check('map carries the dragging state (cursor) while the pinch is held', mid['dragging'] and 'map-dragging' in mid['htmlCls'], (mid['dragging'], mid['htmlCls']))
    p.screenshot(path=OUT + '/qa-1440-pan-detail-drag.png')
    p.mouse.up()
    p.wait_for_timeout(650)
    s1 = p.evaluate(ST)
    d1 = p.evaluate(DETAIL, '石河子')
    check('slow release lands at the dragged spot and keeps the card open', near(s1['mx'], 24.21 - 70, 1.5) and near(s1['my'], 50.86 - 25, 1.5) and d1['open'] and d1['city'] == '石河子', (s1['mx'], s1['my'], d1['open']))
    check('after release the detail re-solves to a collision-free spot inside the viewport', len(d1['overlaps']) == 0 and in_view(d1['d']), d1)
    check('release clears the dragging class and shows the reset chip above the layers', not s1['dragging'] and 'map-dragging' not in s1['htmlCls'] and s1['resetVisible'] and 'has-reset' in s1['chips'] and s1['onChips'] == 2, (s1['cls'], s1['chips']))
    rb = p.locator('#mapReset').bounding_box()
    check('reset chip is fully visible, inside the viewport, and has no .on class', rb and rb['x'] > 1200 and rb['x'] + rb['width'] < 1440 and rb['y'] + rb['height'] < 460 and not p.locator('#mapReset').evaluate("e => e.classList.contains('on')"), rb)
    check('map still covers the viewport after a bounded drag', covers(s1), s1['world'])
    check('hint fades away once the map has been touched', float(s1['hint']) < .05, s1['hint'])
    p.screenshot(path=OUT + '/qa-1440-pan-detail.png')

    # dragging inside the detail is not a map drag
    p.mouse.move(800, 170)
    p.mouse.down()
    p.mouse.move(850, 210, steps=5)
    p.wait_for_timeout(120)
    p.mouse.up()
    p.wait_for_timeout(400)
    s2 = p.evaluate(ST)
    check('dragging inside the detail card does not pan the map or close the card', near(s2['mx'], s1['mx'], .6) and near(s2['my'], s1['my'], .6) and s2['open'], (s2['mx'], s2['my']))

    # reset while the card is open (still mode: immediate, no transition class)
    p.locator('#mapReset').click()
    imm = p.evaluate(ST)
    check('reset in ?still is instant: home in the same turn, no .settling class', near(imm['mx'], HOME_1440[0], .7) and near(imm['my'], HOME_1440[1], .7) and not imm['settling'], imm['mx'])
    p.wait_for_timeout(650)
    s3 = p.evaluate(ST); d3 = p.evaluate(DETAIL, '石河子')
    check('reset returns to the anchored home and hides the reset chip', near(s3['mx'], HOME_1440[0], .8) and near(s3['my'], HOME_1440[1], .8) and s3['resetHidden'] and 'has-reset' not in s3['chips'], (s3['mx'], s3['my']))
    check('reset while open keeps detail open and clear; 石河子 anchor is back at 585.5,167.4', d3['open'] and len(d3['overlaps']) == 0 and in_view(d3['d']) and all(near(a, b, 1.5) for a, b in zip(p.evaluate(ANCHOR, '石河子'), (585.5, 167.4))), p.evaluate(ANCHOR, '石河子'))
    p.keyboard.press('Escape'); p.wait_for_timeout(220)

    # ── 3. Clamp: both extremes still cover every pixel of the map ──
    print('\n== 3. Pan bounds — never expose the map background ==')
    drag(p, 720, 520, 1300, 800, steps=14, hold=120); p.wait_for_timeout(350)
    hi = p.evaluate(ST)
    print('  max pan:', round(hi['mx'], 2), round(hi['my'], 2), 'world', [round(v, 1) for v in hi['world']])
    check('drag far right/down clamps at (+129.59, +80.99) on 1440×900', near(hi['mx'], 129.59, 1.2) and near(hi['my'], 80.99, 1.2), (hi['mx'], hi['my']))
    check('at the max bound the world edges still cover all four sides', covers(hi, 1.8), hi['world'])
    check('clamping never hides the reset chip or pushes it off-screen', hi['resetVisible'] and in_view(p.locator('#mapReset').bounding_box() and [p.locator('#mapReset').bounding_box()['x'], p.locator('#mapReset').bounding_box()['y'], p.locator('#mapReset').bounding_box()['width'], p.locator('#mapReset').bounding_box()['height']]), p.locator('#mapReset').bounding_box())
    p.screenshot(path=OUT + '/qa-1440-pan-bound.png')
    drag(p, 1000, 500, 180, 120, steps=14, hold=120); p.wait_for_timeout(350)
    lo = p.evaluate(ST)
    print('  min pan:', round(lo['mx'], 2), round(lo['my'], 2), 'world', [round(v, 1) for v in lo['world']])
    check('drag far left/up clamps at (−129.59, −80.99)', near(lo['mx'], -129.59, 1.2) and near(lo['my'], -80.99, 1.2), (lo['mx'], lo['my']))
    check('at the min bound the world edges still cover all four sides', covers(lo, 1.8), lo['world'])
    p.locator('#mapReset').click(); p.wait_for_timeout(650)
    check('reset after bounds returns to home', near(p.evaluate(ST)['mx'], HOME_1440[0], .8) and near(p.evaluate(ST)['my'], HOME_1440[1], .8))

    # ── 4. Drags that start on pins pan, but they are not clicks ──────
    print('\n== 4. A drag that starts on a pin pans, never "clicks" the pin ==')
    mk = p.locator('.marker[data-city="北京"] .mpill').bounding_box()
    bx, by = mk['x'] + mk['width'] / 2, mk['y'] + mk['height'] / 2
    p.mouse.move(bx, by); p.mouse.down(); p.mouse.move(bx - 95, by + 22, steps=11); p.wait_for_timeout(150); p.mouse.up()
    p.wait_for_timeout(650)
    s4 = p.evaluate(ST)
    check('dragging from a pin pans the map but leaves the detail closed', near(s4['mx'], HOME_1440[0] - 95, 1.6) and near(s4['my'], HOME_1440[1] + 22, 1.6) and not s4['open'], (s4['mx'], s4['my'], s4['open']))
    p.screenshot(path=OUT + '/qa-1440-pan.png')
    mk = p.locator('.marker[data-city="北京"] .mpill').bounding_box()
    p.mouse.click(mk['x'] + mk['width'] / 2, mk['y'] + mk['height'] / 2); p.wait_for_timeout(480)
    d4 = p.evaluate(DETAIL, '北京')
    check('a plain click right after a drag opens 北京 normally', d4['open'] and d4['city'] == '北京', d4)
    check('the dragged view keeps the open detail clear of chrome, cards, chips, rail and other pins', len(d4['overlaps']) == 0 and in_view(d4['d']), d4)
    p.screenshot(path=OUT + '/qa-1440-pan-beijing.png')
    p.locator('#rail .rbtn[data-rail="0"]').click(); p.wait_for_timeout(650)
    ro = p.evaluate(ST)
    check('rail 总览 also recenters the panned map, closes the detail and hides reset', near(ro['mx'], HOME_1440[0], .8) and near(ro['my'], HOME_1440[1], .8) and not ro['open'] and ro['resetHidden'], (ro['mx'], ro['my'], ro['open'], ro['resetHidden']))
    check('rail 总览 keeps 石河子 at the anchored home point after recentering', all(near(a, b, 1.5) for a, b in zip(p.evaluate(ANCHOR, '石河子'), (585.5, 167.4))), p.evaluate(ANCHOR, '石河子'))

    # ── 5. Keyboard: arrows, Shift step, Home, focus stays on the map ─
    print('\n== 5. Keyboard pan & Home ==')
    p.locator('#map').focus(); p.wait_for_timeout(100)
    p.keyboard.press('Shift+ArrowRight'); p.wait_for_timeout(120)
    k1 = p.evaluate(ST)
    check('Shift+ArrowRight moves exactly 96 px and reveals reset', near(k1['mx'], HOME_1440[0] + 96, 1.0) and k1['resetVisible'] and k1['active'] == 'map', (k1['mx'], k1['resetVisible'], k1['active']))
    p.keyboard.press('ArrowDown'); p.wait_for_timeout(120)
    k2 = p.evaluate(ST)
    check('ArrowDown moves 48 px down and clamps at the bottom bound (80.99)', near(k2['my'], 80.99, 1.0) and near(k2['mx'], k1['mx'], .6), (k2['mx'], k2['my']))
    p.keyboard.press('Home'); p.wait_for_timeout(650)
    k3 = p.evaluate(ST)
    check('Home returns to the anchored frame, hides reset, and keeps map focus', near(k3['mx'], HOME_1440[0], .8) and near(k3['my'], HOME_1440[1], .8) and k3['resetHidden'] and k3['active'] == 'map', k3)

    # keyboard while detail open → position re-solves, still clear
    p.locator('.marker[data-city="石河子"] .mpill').click(); p.wait_for_timeout(420)
    p.locator('#map').focus()
    p.keyboard.press('ArrowLeft'); p.keyboard.press('ArrowLeft'); p.wait_for_timeout(450)
    kd = p.evaluate(DETAIL, '石河子'); ks = p.evaluate(ST)
    check('arrow pans while the detail is open; card re-solves without collisions', ks['open'] and near(ks['mx'], HOME_1440[0] - 96, 1.0) and len(kd['overlaps']) == 0 and in_view(kd['d']), (ks['mx'], kd['overlaps']))
    p.keyboard.press('Home'); p.wait_for_timeout(620)
    kd2 = p.evaluate(DETAIL, '石河子'); ks2 = p.evaluate(ST)
    check('Home while open restores home and a clean detail placement', near(ks2['mx'], HOME_1440[0], .8) and near(ks2['my'], HOME_1440[1], .8) and kd2['open'] and len(kd2['overlaps']) == 0, (ks2['mx'], kd2['overlaps']))
    p.keyboard.press('Escape'); p.wait_for_timeout(200)

    # ── 6. Double-click blank map resets; controls/cards never pan ────
    print('\n== 6. Double-click reset & drag exclusions ==')
    drag(p, 780, 530, 690, 500, steps=10, hold=120); p.wait_for_timeout(400)
    ds = p.evaluate(ST)
    check('map is panned before the double-click test', near(ds['mx'], HOME_1440[0] - 90, 1.5), ds['mx'])
    p.mouse.dblclick(780, 530); p.wait_for_timeout(550)
    dd = p.evaluate(ST)
    check('double-clicking blank map resets to home and hides the reset chip', near(dd['mx'], HOME_1440[0], .8) and near(dd['my'], HOME_1440[1], .8) and dd['resetHidden'], (dd['mx'], dd['my']))
    # drag starts on UI elements must not pan
    for label, x, y in [('top card', 120, 250), ('search pill', 1000, 38), ('rail', 1390, 330), ('bottom chart', 1000, 770), ('layer chip', 1310, 480)]:
        before = p.evaluate(ST)
        p.mouse.move(x, y); p.mouse.down(); p.mouse.move(x - 40, y + 30, steps=6); p.wait_for_timeout(100); p.mouse.up(); p.wait_for_timeout(220)
        after = p.evaluate(ST)
        check(f'a drag starting on the {label} never pans the map', near(after['mx'], before['mx'], .6) and near(after['my'], before['my'], .6), (label, after['mx'] - before['mx'], after['my'] - before['my']))
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    p.locator('#mapReset').click() if p.locator('#mapReset').is_visible() else None
    p.wait_for_timeout(300)

    # ── 7. Resize (panned → clamped; home recomputed; detail clear) ──
    print('\n== 7. Resize at 1280×800 ==')
    drag(p, 780, 530, 700, 505, steps=10, hold=120); p.wait_for_timeout(350)
    p.set_viewport_size({'width': 1280, 'height': 800}); p.wait_for_timeout(420)
    rs = p.evaluate(ST)
    check('after resize while panned the world still covers the reduced viewport', covers(rs, 1.8), rs['world'])
    check('resize keeps the view panned with reset available', rs['resetVisible'], rs['cls'])
    anchor_pan = p.evaluate(ANCHOR, '石河子')
    p.locator('#mapReset').click(); p.wait_for_timeout(700)
    r0 = p.evaluate(ST); ra = p.evaluate(ANCHOR, '石河子')
    exp_home = (0.4066 - .5) * 1280 * (-.18), (0.1860 - .5) * 800 * (-.18)
    check('at 1280×800 reset lands on the recomputed cover home (21.52, 45.21)', near(r0['mx'], 21.52, 1.0) and near(r0['my'], 45.21, 1.0), (r0['mx'], r0['my']))
    check('1280×800 home keeps 石河子 at the old spot (520.4, 148.2)', near(ra[0], 520.4, 2.0) and near(ra[1], 148.2, 2.0), ra)
    p.locator('.marker[data-city="石河子"] .mpill').click(); p.wait_for_timeout(420)
    rd = p.evaluate(DETAIL, '石河子')
    check('detail at 1280×800 after reset is open, in view and collision-free', rd['open'] and in_view(rd['d'], 1280, 800) and len(rd['overlaps']) == 0, rd)
    p.set_viewport_size({'width': 1440, 'height': 900}); p.wait_for_timeout(420)
    rd2 = p.evaluate(DETAIL, '石河子'); rh = p.evaluate(ST)
    check('resizing back recomputes home for 1440×900 and keeps detail clear', near(rh['mx'], HOME_1440[0], .8) and near(rh['my'], HOME_1440[1], .8) and rd2['open'] and len(rd2['overlaps']) == 0 and in_view(rd2['d']), (rh['mx'], rd2['overlaps']))
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    p.screenshot(path=OUT + '/qa-1440-pan-after-resize.png')
    check('no page errors accumulated in the desktop pan session', not errs, errs)
    ctx.close()

    # ── 8. Inertia on a normal-motion page; none in still/reduced ─────
    print('\n== 8. Bounded glide (normal motion) & no glide in reduced motion ==')
    ctxn = br.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    pn = ctxn.new_page(); ner = []
    pn.on('pageerror', lambda e: ner.append(str(e)))
    pn.goto(BASE + '/', wait_until='domcontentloaded')
    pn.wait_for_function("!document.documentElement.classList.contains('intro')", timeout=15000)
    pn.wait_for_timeout(250)
    pn.mouse.move(800, 500); pn.mouse.down(); pn.mouse.move(730, 480, steps=3); pn.mouse.move(690, 470, steps=3); pn.mouse.up()
    pn.wait_for_timeout(30)
    g1 = pn.evaluate(ST); pn.wait_for_timeout(700); g2 = pn.evaluate(ST)
    print('  glide: release→+30ms', round(g1['mx'], 1), round(g1['my'], 1), '→ settled', round(g2['mx'], 1), round(g2['my'], 1))
    check('a quick flick keeps gliding after release (bounded inertia)', (g2['mx'] < g1['mx'] - 3) or (abs(g2['my'] - g1['my']) > 12), (g1['mx'], g2['mx'], g1['my'], g2['my']))
    check('the glide settles inside the cover bounds with no exposed edge', covers(g2, 1.8) and near(g2['mx'], -129.59, 1.2) and -81.2 <= g2['my'] <= 81.2, (g2['mx'], g2['my'], g2['world']))
    check('the glide ends without leaving dragging/settling classes behind', not g2['dragging'] and not g2['settling'] and g2['resetVisible'], g2['cls'])
    pn.locator('#mapReset').click(); pn.wait_for_timeout(800)
    gr = pn.evaluate(ST)
    check('reset on the normal page animates and lands back at home+chips slot', near(gr['mx'], HOME_1440[0], .9) and near(gr['my'], HOME_1440[1], .9) and gr['resetHidden'] and not gr['settling'], (gr['mx'], gr['cls']))
    check('normal-motion session has no page errors', not ner, ner)
    ctxn.close()

    ctxr = br.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    pr = ctxr.new_page(); rer = []
    pr.on('pageerror', lambda e: rer.append(str(e)))
    pr.goto(BASE + '/', wait_until='domcontentloaded'); pr.wait_for_timeout(320)
    rintro = pr.evaluate("document.documentElement.classList.contains('intro')")
    pr.mouse.move(800, 500); pr.mouse.down(); pr.mouse.move(690, 470, steps=6); pr.wait_for_timeout(10); pr.mouse.up()
    pr.wait_for_timeout(140)
    rr = pr.evaluate(ST)
    check('reduced motion: intro skipped and a quick drag stops exactly at release (no glide)', rintro is False and near(rr['mx'], HOME_1440[0] - 110, 1.6) and near(rr['my'], HOME_1440[1] - 30, 1.6), (rintro, rr['mx'], rr['my']))
    pr.keyboard.press('Escape')
    pr.locator('#map').focus(); pr.keyboard.press('Home'); pr.wait_for_timeout(60)
    rr2 = pr.evaluate(ST)
    check('reduced motion: Home resets instantly with no settling class', near(rr2['mx'], HOME_1440[0], .7) and near(rr2['my'], HOME_1440[1], .7) and not rr2['settling'] and rr2['resetHidden'], (rr2['mx'], rr2['cls']))
    check('reduced-motion session has no page errors', not rer, rer)
    ctxr.close()

    # ── 9. Mobile: 390×844 touch, map bounds, horizontal pan, vertical scroll, detail ──
    print('\n== 9. Mobile 390×844: touch pan, vertical scroll, tap after pan ==')
    ctxm = br.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    pm = ctxm.new_page(); mer = []
    pm.on('pageerror', lambda e: mer.append(str(e)))
    pm.on('console', lambda m: mer.append('console:' + m.text) if m.type == 'error' else None)
    pm.goto(BASE + '/?still', wait_until='domcontentloaded'); pm.wait_for_timeout(800)
    cdp = ctxm.new_cdp_session(pm)
    m0 = pm.evaluate(ST); ma = pm.evaluate(ANCHOR, '石河子')
    print('  mobile home:', round(m0['mx'], 2), round(m0['my'], 2), '| anchor', [round(v, 1) for v in ma], '| map', [round(v) for v in m0['map']])
    check('390 home pan is the mobile cover anchor (−33.83, 27.66)', near(m0['mx'], HOME_390[0], .9) and near(m0['my'], HOME_390[1], .9), (m0['mx'], m0['my']))
    check('390 home world covers the map box exactly (no exposed band)', covers(m0, 2.0), m0['world'])
    check('390 home keeps 石河子 where the old mobile crop put it (74.9, 91.0)', near(ma[0], 74.9, 2.2) and near(ma[1], 91.0, 2.2), ma)
    mh = pm.evaluate("""() => { const d=document.querySelector('.hint-d'), m=document.querySelector('.hint-m'), h=document.querySelector('.maphint').getBoundingClientRect(), c=document.querySelector('#chips').getBoundingClientRect(); return {d:getComputedStyle(d).display, md:getComputedStyle(m).display, text:document.querySelector('.hint-m').textContent, r:[h.left,h.top,h.right,h.bottom], c:[c.left,c.top,c.right,c.bottom], touch:getComputedStyle(document.querySelector('#map')).touchAction}; }""")
    check('390 hint uses its mobile copy, fits in-map and clears the chip row', mh['d'] == 'none' and mh['md'] != 'none' and '左右' in mh['text'] and mh['touch'] == 'pan-y' and mh['r'][0] >= 0 and mh['r'][2] <= 390 and mh['r'][3] <= m0['map'][3] and (mh['r'][0] >= mh['c'][2] or mh['r'][3] <= mh['c'][1] or mh['r'][1] >= mh['c'][3]), (mh, m0['map']))
    check('390 initial reset chip is hidden and only 2 layer chips are lit', m0['resetHidden'] and 'has-reset' not in m0['chips'] and m0['onChips'] == 2, (m0['chips'], m0['onChips']))
    pm.screenshot(path=OUT + '/qa-390-pan-home.png')

    swipe(cdp, 250, 350, 110, 350)
    m1 = pm.evaluate(ST)
    print('  after horizontal swipe:', round(m1['mx'], 1), round(m1['my'], 1), 'scrollY', m1['sy'])
    check('a horizontal touch swipe pans the world by ~−140 px', near(m1['mx'], HOME_390[0] - 140, 5) and near(m1['my'], HOME_390[1], 2), (m1['mx'], m1['my']))
    check('the horizontal swipe does not scroll the page', m1['sy'] == 0, m1['sy'])
    check('panning reveals reset (3 visible chips in one row, all inside 390)', m1['resetVisible'] and 'has-reset' in m1['chips'] and pm.locator('#chips > button:visible').count() == 3, (m1['chips'], pm.locator('#chips > button:visible').count()))
    cbox = pm.evaluate("""() => { const b=[...document.querySelectorAll('#chips > button')].filter(e=>e.offsetParent!==null).map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom)]}); const m=document.querySelector('#map').getBoundingClientRect(); return {b, m:[Math.round(m.left),Math.round(m.top),Math.round(m.right),Math.round(m.bottom)]}; }""")
    check('the three-chip row stays within the 390 viewport and above the map bottom', all(b[0] >= 0 and b[2] <= 390 and b[3] <= cbox['m'][3] for b in cbox['b']), cbox)
    check('mobile touch swipe also fades the hint', float(m1['hint']) < .05, m1['hint'])
    pm.screenshot(path=OUT + '/qa-390-pan.png')
    pm.locator('#mapReset').tap(); pm.wait_for_timeout(650)
    m2 = pm.evaluate(ST)
    check('tapping 复位视图 returns to the anchored mobile home and hides itself', near(m2['mx'], HOME_390[0], .9) and near(m2['my'], HOME_390[1], .9) and m2['resetHidden'] and 'has-reset' not in m2['chips'], (m2['mx'], m2['my'], m2['chips']))

    # vertical swipe must scroll the page, never pan the map
    swipe(cdp, 200, 360, 200, 160)
    mv = pm.evaluate(ST)
    print('  after vertical swipe: scrollY', round(mv['sy']), 'mx', round(mv['mx'], 1))
    check('a vertical touch swipe scrolls the page (pan-y) and leaves the map at home', mv['sy'] > 150 and near(mv['mx'], HOME_390[0], .8) and near(mv['my'], HOME_390[1], .8), (mv['sy'], mv['mx']))
    pm.evaluate('window.scrollTo(0, 0)'); pm.wait_for_timeout(300)

    # tap a pin → detail; then pan with the sheet open; close & reset
    mk = pm.locator('.marker[data-city="北京"] .mpill').bounding_box()
    pm.touchscreen.tap(mk['x'] + mk['width'] / 2, mk['y'] + mk['height'] / 2)
    pm.wait_for_timeout(520)
    md = pm.evaluate("""() => { const d=document.querySelector('#detail').getBoundingClientRect(), m=document.querySelector('#map').getBoundingClientRect(); return {open:document.querySelector('#detail').classList.contains('open'), city:document.querySelector('#dCity').textContent, rect:[d.left,d.top,d.right,d.bottom], map:[m.left,m.top,m.right,m.bottom], chips:getComputedStyle(document.querySelector('#chips')).visibility, hint:getComputedStyle(document.querySelector('.maphint')).visibility}; }""")
    check('tap on 北京 after the pan still opens its sheet inside the map box', md['open'] and md['city'] == '北京' and md['rect'][0] >= 0 and md['rect'][2] <= 390 and md['rect'][1] >= md['map'][1] and md['rect'][3] <= md['map'][3], (md,))
    check('open sheet hides the layer/reset chips and the drag hint on mobile', md['chips'] == 'hidden' and md['hint'] == 'hidden', md)
    pm.screenshot(path=OUT + '/qa-390-pan-detail.png')
    swipe(cdp, 320, 455, 190, 455)
    m3 = pm.evaluate(ST)
    md3 = pm.evaluate("""() => { const r=document.querySelector('#detail').getBoundingClientRect(); return [r.left,r.top,r.right,r.bottom]; }""")
    check('touch-dragging with the sheet open pans the map and keeps the sheet anchored, in the map', near(m3['mx'], HOME_390[0] - 130, 7) and m3['open'] and md3[0] >= 0 and md3[2] <= 390 and md3[3] <= m3['map'][3], (m3['mx'], md3, m3['open']))
    pm.locator('#dClose').tap(); pm.wait_for_timeout(400)
    m4 = pm.evaluate(ST)
    check('closing the sheet reveals the reset chip (view is still panned)', m4['resetVisible'] and 'has-reset' in m4['chips'], m4['chips'])
    pm.locator('#mapReset').tap(); pm.wait_for_timeout(650)
    m5 = pm.evaluate(ST)
    check('mobile reset after closing the sheet returns home', near(m5['mx'], HOME_390[0], .9) and near(m5['my'], HOME_390[1], .9) and m5['resetHidden'], (m5['mx'], m5['my']))
    check('no page/console errors in the mobile pan session', not mer, mer)
    ctxm.close()

    # ── 10. Tablet 768×1024 home stays composed & pannable ────────────
    print('\n== 10. Tablet 768×1024 ==')
    ct = br.new_context(viewport={'width': 768, 'height': 1024}, device_scale_factor=1)
    pt = ct.new_page(); ter = []
    pt.on('pageerror', lambda e: ter.append(str(e)))
    pt.goto(BASE + '/?still', wait_until='domcontentloaded'); pt.wait_for_timeout(800)
    t0 = pt.evaluate(ST); ta = pt.evaluate(ANCHOR, '石河子')
    check('768 home world covers the 768×520 map box', covers(t0, 2.0), t0['world'])
    check('768 home keeps 石河子 at its old tablet spot (256.4, 96.7)', near(ta[0], 256.4, 2.5) and near(ta[1], 96.7, 2.5), ta)
    check('768 hint uses the touch copy and reset is hidden at home', pt.locator('.hint-m').is_visible() and not pt.locator('.hint-d').is_visible() and t0['resetHidden'], (t0['resetHidden'],))
    drag(pt, 600, 340, 520, 320, steps=10, hold=120); pt.wait_for_timeout(400)
    t1 = pt.evaluate(ST)
    check('tablet pan works with the mouse and clamps at its smaller cover bound (−106.88)', near(t1['mx'], -106.88, 1.2) and near(t1['my'], t0['my'] - 20, 1.5) and covers(t1, 2.0) and t1['resetVisible'], (t1['mx'], t1['my'], t0['mx']))
    pt.locator('#mapReset').click(); pt.wait_for_timeout(650)
    t2 = pt.evaluate(ST)
    check('tablet reset returns to the same anchored home', near(t2['mx'], t0['mx'], .9) and near(t2['my'], t0['my'], .9) and t2['resetHidden'], (t2['mx'], t2['my']))
    check('tablet session has no page errors', not ter, ter)
    pt.screenshot(path=OUT + '/qa-768-pan-home.png')
    ct.close()
    br.close()

reset_ops()
print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
if FAIL:
    for f in FAIL:
        print('  -', f)
    raise SystemExit(1)
