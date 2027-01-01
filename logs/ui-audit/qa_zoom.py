# -*- coding: utf-8 -*-
"""Map zoom audit: +/− control ladder, wheel focal zoom, keyboard, double-click
reset, rail reset, detail follow/collision, resize retains zoom, reduced motion,
mobile pinch/scroll isolation, tablet fit.

Run with the local server on :8077 (python scripts/11_serve.py --port 8077).
"""
import sys
import time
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


def ov(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


ST = """() => {
  const w = document.querySelector('#world'), m = document.querySelector('#map'), d = document.querySelector('#detail');
  const cs = getComputedStyle(w), wr = w.getBoundingClientRect(), mr = m.getBoundingClientRect();
  const num = s => parseFloat(cs.getPropertyValue(s)) || 0;
  const zr = document.querySelector('#zoomCtl').getBoundingClientRect();
  const zcs = getComputedStyle(document.querySelector('#zoomCtl'));
  return {
    z: +cs.getPropertyValue('--map-zoom'), mx: num('--mx'), my: num('--my'),
    pct: document.querySelector('#zoomPct').textContent,
    zoomInDis: document.querySelector('#zoomIn').disabled,
    zoomOutDis: document.querySelector('#zoomOut').disabled,
    world: [wr.left, wr.top, wr.right, wr.bottom], map: [mr.left, mr.top, mr.right, mr.bottom],
    sy: scrollY, sx: scrollX,
    resetHidden: document.querySelector('#mapReset').hidden,
    resetVis: !!document.querySelector('#mapReset').offsetParent,
    chips: document.querySelector('#chips').className,
    onChips: document.querySelectorAll('.lchip.on').length,
    ctl: [zr.left, zr.top, zr.right, zr.bottom],
    ctlVis: zcs.visibility, ctlOp: +zcs.opacity,
    ctlReset: document.querySelector('#zoomCtl').classList.contains('has-reset'),
    open: d.classList.contains('open'), city: document.querySelector('#dCity').textContent,
    mapCls: m.className, hintOp: +getComputedStyle(document.querySelector('.maphint')).opacity,
    hintVis: getComputedStyle(document.querySelector('.maphint')).visibility,
    settling: m.classList.contains('settling'), pinching: m.classList.contains('pinching'),
    active: document.activeElement ? document.activeElement.id : ''
  };
}"""

ANCHOR = """(city) => {
  const r = document.querySelector(`.marker[data-city="${city}"] .mcore`).getBoundingClientRect();
  return [r.left + r.width / 2, r.top + r.height / 2];
}"""

FOCAL = """([x, y]) => {
  const w = document.querySelector('#world').getBoundingClientRect();
  return [(x - w.left) / w.width, (y - w.top) / w.height];
}"""

DETAIL = """(city) => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const R = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const d = R(q('#detail')); const overlaps = [];
  const visible = e => { const cs = getComputedStyle(e); return cs.visibility !== 'hidden' && cs.display !== 'none' && e.offsetParent !== null && +cs.opacity > .05; };
  qa('.brandgroup,.usergroup,.search,#bell,#profile,.card,.chips,.rail,.zoomctl,.maphint').forEach(e => {
    if (!visible(e)) return;
    const r = R(e); const a = Math.max(0, Math.min(d[2], r[2]) - Math.max(d[0], r[0])) * Math.max(0, Math.min(d[3], r[3]) - Math.max(d[1], r[1]));
    if (a > 1.5) overlaps.push([e.className || e.id, Math.round(a)]);
  });
  qa('.marker').forEach(m => {
    if (m.dataset.city === city) return;
    for (const part of m.querySelectorAll('.mpill,.mcore')) {
      const r = R(part); const a = Math.max(0, Math.min(d[2], r[2]) - Math.max(d[0], r[0])) * Math.max(0, Math.min(d[3], r[3]) - Math.max(d[1], r[1]));
      if (a > 1.5) overlaps.push(['pin:' + m.dataset.city, Math.round(a)]);
    }
  });
  return {d: [Math.round(d[0]), Math.round(d[1]), Math.round(d[2]), Math.round(d[3])], overlaps,
          open: q('#detail').classList.contains('open'), city: q('#dCity').textContent};
}"""

CTL_CLEAR = """() => {
  const R = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const c = R(document.querySelector('#zoomCtl'));
  const ov = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const out = [];
  for (const s of ['#maphint', '#chips', '.rail', '.brandgroup', '.usergroup', '.search', '#bell', '#profile']) {
    const e = document.querySelector(s); if (!e) continue; const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none' || e.offsetParent === null || +cs.opacity < .05) continue;
    if (ov(c, R(e)) > 1.5) out.push(s);
  }
  for (const m of document.querySelectorAll('.marker')) for (const p of m.querySelectorAll('.mpill,.mcore')) {
    if (ov(c, R(p)) > 1.5) out.push('pin:' + m.dataset.city);
  }
  return out;
}"""


def covers(s, tol=2.0):
    w, m = s['world'], s['map']
    return w[0] <= m[0] + tol and w[1] <= m[1] + tol and w[2] >= m[2] - tol and w[3] >= m[3] - tol


def touch(cdp, typ, pts):
    cdp.send('Input.dispatchTouchEvent', {'type': typ, 'touchPoints': [
        {'x': x, 'y': y, 'id': i, 'radiusX': 4, 'radiusY': 4, 'force': 1}
        for i, (x, y) in enumerate(pts, start=1)]})


def swipe(cdp, x1, y1, x2, y2, steps=12, delay=0.016, hold=0.04):
    touch(cdp, 'touchStart', [(x1, y1)])
    time.sleep(hold)
    for i in range(1, steps + 1):
        x = x1 + (x2 - x1) * i / steps
        y = y1 + (y2 - y1) * i / steps
        touch(cdp, 'touchMove', [(x, y)])
        time.sleep(delay)
    time.sleep(hold)
    touch(cdp, 'touchEnd', [])


def pinch(cdp, cx, cy, d0, d1, steps=6):
    touch(cdp, 'touchStart', [(cx - d0, cy), (cx + d0, cy)])
    time.sleep(0.04)
    for k in range(1, steps + 1):
        d = d0 + (d1 - d0) * k / steps
        touch(cdp, 'touchMove', [(cx - d, cy), (cx + d, cy)])
        time.sleep(0.026)
    time.sleep(0.04)
    touch(cdp, 'touchEnd', [])


def h1(text):
    print('\n== ' + text + ' ==')


reset_ops()
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=CHROME, headless=True)

    # ── 1. Home state, control contract, visual clearance ─────────────
    h1('1. Desktop 1440×900: home contract, control and hint')
    ctx = br.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    p = ctx.new_page(); errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto(BASE + '/?still', wait_until='domcontentloaded'); p.wait_for_timeout(700)
    s0 = p.evaluate(ST)
    print('  home', {k: s0[k] for k in ('z', 'mx', 'my', 'pct', 'ctl', 'zoomInDis', 'zoomOutDis')})
    check('1440 home: 100%, z=1.18, home pan 24.21 / 50.86, reset hidden',
          near(s0['z'], 1.18, .002) and s0['pct'] == '100%' and near(s0['mx'], HOME_1440[0]) and near(s0['my'], HOME_1440[1]) and s0['resetHidden'] and 'has-reset' not in s0['chips'], s0)
    check('home anchor for 石河子 is unchanged at 585.5, 167.4',
          all(near(a, b, 1.5) for a, b in zip(p.evaluate(ANCHOR, '石河子'), (585.5, 167.4))), p.evaluate(ANCHOR, '石河子'))
    check('both zoom buttons are enabled at home; the group is visible and inside the map',
          not s0['zoomInDis'] and not s0['zoomOutDis'] and s0['ctlVis'] == 'visible' and s0['ctlOp'] > .9 and s0['ctl'][0] >= 0 and s0['ctl'][2] <= 1440 and s0['ctl'][1] >= 0 and s0['ctl'][3] <= 900, s0['ctl'])
    check('the zoom group does not overlap chrome, chips, rail, hint or a pin',
          p.evaluate(CTL_CLEAR) == [], p.evaluate(CTL_CLEAR))
    hint = p.evaluate("""() => ({d:getComputedStyle(document.querySelector('.hint-d')).display, m:getComputedStyle(document.querySelector('.hint-m')).display, txt:document.querySelector('.hint-d').textContent, aria:document.querySelector('#map').getAttribute('aria-label'), role:document.querySelector('#zoomCtl').getAttribute('role'), lab:document.querySelector('#zoomCtl').getAttribute('aria-label'), out:document.querySelector('#zoomPct').getAttribute('aria-label')})""")
    check('desktop hint copy now names wheel zoom and double-click reset',
          hint['d'] != 'none' and hint['m'] == 'none' and '滚轮缩放' in hint['txt'] and '双击复位' in hint['txt'], hint)
    check('the map label/group exposes zoom for assistive tech',
          '缩放' in (hint['aria'] or '') and hint['role'] == 'group' and hint['lab'] == '地图缩放' and hint['out'] == '地图缩放比例', hint)
    p.screenshot(path=OUT + '/qa-1440-zoom-home.png')

    # ── 2. Button ladder, clamp, reset, rail ──────────────────────────
    h1('2. +/− ladder: 100 → 120 → 144 → 173 → 200; min 85; clamps; reset')
    for want in ('120%', '144%', '173%', '200%'):
        p.locator('#zoomIn').click(); p.wait_for_timeout(80)
        s = p.evaluate(ST)
        check(f'zoomIn → {want} with reset chip and has-reset on both chips and control',
              s['pct'] == want and s['resetVis'] and not s['resetHidden'] and 'has-reset' in s['chips'] and s['ctlReset'] and 'panned' in s['mapCls'], (s['pct'], s['chips'], s['pct']))
    s200 = p.evaluate(ST)
    check('at 200% zoomIn is disabled and the view still covers the viewport', s200['zoomInDis'] and covers(s200), s200)
    p.screenshot(path=OUT + '/qa-1440-zoom-200.png')
    p.locator('#zoomIn').evaluate('e => e.click()'); p.wait_for_timeout(60)
    check('clicking the disabled zoomIn cannot exceed 200%', p.evaluate(ST)['pct'] == '200%')
    p.locator('#mapReset').click(); p.wait_for_timeout(120)
    s = p.evaluate(ST)
    check('reset from 200% lands at 100%, home pan and hides reset', s['pct'] == '100%' and near(s['mx'], HOME_1440[0]) and near(s['my'], HOME_1440[1]) and s['resetHidden'] and 'has-reset' not in s['chips'], s)
    for _ in range(8):
        if p.locator('#zoomOut').is_disabled(): break
        p.locator('#zoomOut').click(); p.wait_for_timeout(50)
    s = p.evaluate(ST)
    w = s['world']; m = s['map']
    print('  min', round(s['z'], 4), s['pct'], [round(v, 1) for v in w])
    check('zooming out stops at 85%: z=1.0, zoomOut disabled, world exactly 1440×900',
          near(s['z'], 1.0, .001) and s['pct'] == '85%' and s['zoomOutDis'] and all(near(a, b, .6) for a, b in zip(w, [0, 0, 1440, 900])), (s['z'], s['pct'], w))
    check('the 85% frame is still flagged away from home (reset visible)', s['resetVis'] and not s['resetHidden'], s['chips'])
    p.screenshot(path=OUT + '/qa-1440-zoom-85.png')
    p.locator('#mapReset').click(); p.wait_for_timeout(120)
    check('reset from 85% returns to the anchored 100% frame', p.evaluate(ST)['pct'] == '100%' and p.evaluate(CTL_CLEAR) == [])
    p.locator('#zoomIn').click(); p.wait_for_timeout(80)
    check('zoomIn before rail reset is 120%', p.evaluate(ST)['pct'] == '120%')
    p.locator('.rail .rbtn[data-rail="0"]').click(); p.wait_for_timeout(720)
    s = p.evaluate(ST)
    check('rail 总览 resets zoom + pan to the anchored home and hides reset',
          s['pct'] == '100%' and near(s['mx'], HOME_1440[0]) and near(s['my'], HOME_1440[1]) and s['resetHidden'] and s['ctl'][1] > 400, (s['pct'], s['mx'], s['my']))
    check('rail hover hides the zoom stepper while the expanded rail is open', s['ctlVis'] == 'hidden', s.get('ctlVis'))
    p.mouse.move(900, 450); p.wait_for_timeout(430)
    sc2 = p.evaluate(ST)
    check('desktop control returns and overlaps nothing once the rail collapses',
          sc2['ctlVis'] == 'visible' and p.evaluate(CTL_CLEAR) == [], (sc2.get('ctlVis'), p.evaluate(CTL_CLEAR)))
    check('desktop zoom control session has no page errors', not errs, errs)

    # ── 3. Wheel: focal anchor, blocked zones, ctrl, clamp ─────────────
    h1('3. Wheel zoom: focal anchor, ignored zones, Ctrl+wheel, clamp')
    p.locator('#map').focus(); p.keyboard.press('0'); p.wait_for_timeout(80)
    p.evaluate('window.scrollTo(0,0)'); p.wait_for_timeout(60)
    f0 = p.evaluate(FOCAL, [900, 450]); a0 = p.evaluate(ANCHOR, '石河子')
    p.mouse.move(900, 450); p.mouse.wheel(0, -300); p.wait_for_timeout(80)
    s = p.evaluate(ST); f1 = p.evaluate(FOCAL, [900, 450]); a1 = p.evaluate(ANCHOR, '石河子')
    print('  wheel −300 →', s['pct'], 'z', round(s['z'], 4), 'focal', [round(v, 4) for v in f1])
    check('wheel −300 at (900,450) steps to 122% (factor cap 1.22)', s['pct'] == '122%' and near(s['z'], 1.4396, .002), (s['pct'], s['z']))
    check('the map point under the cursor stays fixed through the wheel zoom',
          near(f0[0], f1[0], .002) and near(f0[1], f1[1], .002), (f0, f1))
    check('the pin moved with the zoomed map (focal point, not the page centre)',
          abs(a1[0] - a0[0]) > 3 or abs(a1[1] - a0[1]) > 3, (a0, a1))
    check('wheel zoom shows reset and marks the map panned', s['resetVis'] and 'panned' in s['mapCls'], s['mapCls'])
    zWheel = s['z']
    for label, pt in [('overview card', (250, 250)), ('rail', (1392, 350)), ('chips', (1300, 430)), ('brand/topbar', (450, 40))]:
        p.mouse.move(*pt); p.mouse.wheel(0, -240); p.wait_for_timeout(50)
        check(f'wheel over {label} does not zoom the map', near(p.evaluate(ST)['z'], zWheel, .0005), p.evaluate(ST)['z'])
    # detail open: wheel inside the card must not zoom
    p.locator('.marker[data-city="石河子"] .mpill').click(); p.wait_for_timeout(250)
    dd = p.evaluate(DETAIL, '石河子')
    check('detail opens after the wheel zoom and is clear', dd['open'] and len(dd['overlaps']) == 0, dd)
    zOpen = p.evaluate(ST)['z']
    p.mouse.move((dd['d'][0] + dd['d'][2]) / 2, dd['d'][1] + 34); p.mouse.wheel(0, -300); p.wait_for_timeout(60)
    check('wheel inside the open detail card does not zoom', near(p.evaluate(ST)['z'], zOpen, .0005) and p.evaluate(ST)['open'])
    p.keyboard.press('Escape'); p.wait_for_timeout(220)
    # ctrl+wheel on blank map at another point
    f2 = p.evaluate(FOCAL, [1000, 560]); z2 = p.evaluate(ST)['z']
    p.mouse.move(1000, 560); p.keyboard.down('Control'); p.mouse.wheel(0, -120); p.keyboard.up('Control'); p.wait_for_timeout(80)
    s = p.evaluate(ST); f3 = p.evaluate(FOCAL, [1000, 560])
    print('  ctrl+wheel →', s['pct'], 'z', round(s['z'], 4))
    check('Ctrl+wheel zooms further and keeps its own focal point', s['z'] > z2 * 1.15 and near(f2[0], f3[0], .003) and near(f2[1], f3[1], .003), (s['z'], f2, f3))
    p.locator('#mapReset').click(); p.wait_for_timeout(120)
    p.mouse.move(900, 450)
    for _ in range(6):
        p.mouse.wheel(0, -1000); p.wait_for_timeout(45)
    s = p.evaluate(ST)
    check('repeated large wheel deltas clamp at 200% and disable zoomIn', s['pct'] == '200%' and near(s['z'], 2.36, .002) and s['zoomInDis'], (s['pct'], s['z']))
    p.locator('#mapReset').click(); p.wait_for_timeout(120)
    check('reset after the huge wheel returns to 100%', p.evaluate(ST)['pct'] == '100%')

    # ── 4. Keyboard +/− and focus scoping ─────────────────────────────
    h1('4. Keyboard +/− / 0 / Home and focus scoping')
    p.locator('#map').focus()
    p.keyboard.press('='); p.wait_for_timeout(70)
    check('map-focused "=" zooms in to 120%', p.evaluate(ST)['pct'] == '120%')
    p.keyboard.press('-'); p.wait_for_timeout(70)
    check('map-focused "-" zooms back to 100%', p.evaluate(ST)['pct'] == '100%')
    p.keyboard.press('+'); p.wait_for_timeout(70)
    check('"+" also zooms in to 120%', p.evaluate(ST)['pct'] == '120%')
    p.keyboard.press('0'); p.wait_for_timeout(90)
    s = p.evaluate(ST)
    check('"0" resets zoom and pan to home', s['pct'] == '100%' and s['resetHidden'] and near(s['mx'], HOME_1440[0]) and s['active'] == 'map', (s['pct'], s['active']))
    p.keyboard.press('-'); p.wait_for_timeout(70)
    s = p.evaluate(ST)
    check('from home "-" reaches the 85% minimum', s['pct'] == '85%' and s['zoomOutDis'], s['pct'])
    p.keyboard.press('Home'); p.wait_for_timeout(80)
    check('Home from 85% restores 100% + home anchor', p.evaluate(ST)['pct'] == '100%' and p.evaluate(CTL_CLEAR) == [])
    p.locator('#q').click(); p.keyboard.press('='); p.wait_for_timeout(60)
    check('typing "=" in the search field does not zoom the map', p.evaluate(ST)['pct'] == '100%', p.evaluate(ST)['pct'])
    p.keyboard.press('Escape'); p.wait_for_timeout(120)
    p.locator('#zoomIn').focus(); p.keyboard.press('='); p.wait_for_timeout(70)
    check('"+" while focus is on the zoom control also zooms in once (120%)', p.evaluate(ST)['pct'] == '120%')
    p.locator('#mapReset').click(); p.wait_for_timeout(120)

    # ── 5. Detail follow, collision, resize, rail, dblclick ───────────
    h1('5. Detail follow/collision through zoom, resize, reset, dblclick')
    p.locator('.marker[data-city="石河子"] .mpill').click(); p.wait_for_timeout(230)
    d0 = p.evaluate(DETAIL, '石河子'); a0 = p.evaluate(ANCHOR, '石河子')
    check('detail at home is open, in view and clear of chrome, controls, hint and other pins',
          d0['open'] and len(d0['overlaps']) == 0 and d0['d'][0] >= 10 and d0['d'][2] <= 1430 and d0['d'][1] >= 10 and d0['d'][3] <= 890, d0)
    p.locator('#zoomIn').click(); p.wait_for_timeout(100)
    d1 = p.evaluate(DETAIL, '石河子'); a1 = p.evaluate(ANCHOR, '石河子'); s1 = p.evaluate(ST)
    check('zoomIn with the detail open keeps it open at 120% and still collision-free',
          d1['open'] and s1['pct'] == '120%' and len(d1['overlaps']) == 0 and d1['d'][0] >= 10 and d1['d'][2] <= 1430 and d1['d'][3] <= 890, (s1['pct'], d1))
    check('the open detail moved with its pin when zooming', abs(d1['d'][0] - d0['d'][0]) > 3 or abs(d1['d'][1] - d0['d'][1]) > 3, (d0['d'], d1['d']))
    check('石河子 pin stays visible after the zoom', 0 <= a1[0] <= 1440 and 0 <= a1[1] <= 900, a1)
    p.locator('#zoomIn').click(); p.wait_for_timeout(120)
    d2 = p.evaluate(DETAIL, '石河子')
    check('second zoomIn (144%) keeps the card collision-free', d2['open'] and len(d2['overlaps']) == 0 and d2['d'][3] <= 890, d2)
    p.locator('#mapReset').click(); p.wait_for_timeout(130)
    d3 = p.evaluate(DETAIL, '石河子'); s3 = p.evaluate(ST)
    check('reset while zoomed+open lands at home with a clear, still-open detail',
          d3['open'] and len(d3['overlaps']) == 0 and s3['pct'] == '100%' and near(s3['mx'], HOME_1440[0]) and all(near(a, b, 1.5) for a, b in zip(p.evaluate(ANCHOR, '石河子'), (585.5, 167.4))), (d3, s3['pct']))
    p.mouse.move(1000, 560); p.mouse.wheel(0, -300); p.wait_for_timeout(90)
    d4 = p.evaluate(DETAIL, '石河子'); s4 = p.evaluate(ST)
    check('wheel zoom with the detail open keeps it open, in view and collision-free',
          d4['open'] and s4['pct'] == '122%' and len(d4['overlaps']) == 0 and d4['d'][0] >= 10 and d4['d'][2] <= 1430 and d4['d'][3] <= 890, (s4['pct'], d4))
    p.locator('#mapReset').click(); p.wait_for_timeout(120); p.keyboard.press('Escape'); p.wait_for_timeout(200)
    # double click blank map while zoomed + detail open
    p.locator('.marker[data-city="北京"] .mpill').click(); p.wait_for_timeout(230)
    p.locator('#zoomIn').click(); p.wait_for_timeout(90)
    check('北京 detail open and zoomed to 120% before double-click', p.evaluate(ST)['pct'] == '120%' and p.evaluate(ST)['open'])
    p.mouse.dblclick(1200, 580); p.wait_for_timeout(700)
    sd = p.evaluate(ST)
    check('double-clicking blank map resets zoom to 100% and hides reset',
          sd['pct'] == '100%' and near(sd['z'], 1.18, .002) and sd['resetHidden'] and not sd['settling'], (sd['pct'], sd['resetHidden']))
    check('the blank-map click also follows the existing outside-click rule (detail closes)',
          sd['open'] is False)
    # zoom then change city via pin: zoom must persist
    p.locator('#zoomIn').click(); p.wait_for_timeout(80)
    p.locator('.marker[data-city="北京"] .mpill').click(); p.wait_for_timeout(260)
    sc = p.evaluate(ST)
    check('opening another pin while zoomed keeps the 120% frame (no implicit reset)',
          sc['pct'] == '120%' and sc['open'] and sc['city'] == '北京', (sc['pct'], sc['open'], sc['city']))
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    # resize retains zoom, recomputes placement & bounds, reset works
    p.locator('#mapReset').click(); p.wait_for_timeout(120)
    p.locator('.marker[data-city="石河子"] .mpill').click(); p.wait_for_timeout(220)
    p.locator('#zoomIn').click(); p.wait_for_timeout(70); p.locator('#zoomIn').click(); p.wait_for_timeout(90)
    p.set_viewport_size({'width': 1100, 'height': 760}); p.wait_for_timeout(450)
    sv = p.evaluate(ST); dv = p.evaluate(DETAIL, '石河子')
    check('resize 1100×760 keeps the 144% zoom and reset state', sv['pct'] == '144%' and near(sv['z'], 1.6992, .002) and sv['resetVis'], (sv['pct'], sv['z']))
    check('after resize the open detail is in view and collision-free at 144%',
          dv['open'] and len(dv['overlaps']) == 0 and dv['d'][0] >= 10 and dv['d'][2] <= 1090 and dv['d'][1] >= 10 and dv['d'][3] <= 750, dv)
    p.screenshot(path=OUT + '/qa-1100-zoom-resize.png')
    p.locator('#mapReset').click(); p.wait_for_timeout(700)
    sv2 = p.evaluate(ST); dv2 = p.evaluate(DETAIL, '石河子')
    check('reset at 1100×760 returns to 100% and keeps the detail clear',
          sv2['pct'] == '100%' and sv2['resetHidden'] and dv2['open'] and len(dv2['overlaps']) == 0, (sv2['pct'], dv2['overlaps']))
    p.set_viewport_size({'width': 1440, 'height': 900}); p.wait_for_timeout(450)
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    check('back at 1440×900 the home frame is restored', p.evaluate(ST)['pct'] == '100%' and p.evaluate(CTL_CLEAR) == [])
    check('desktop follow/resize session has no page errors', not errs, errs)
    ctx.close()

    # ── 6. Normal motion: animated button step, reset, wheel ──────────
    h1('6. Normal motion: animated +/−, reset animation, wheel and dblclick')
    ctxn = br.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    pn = ctxn.new_page(); ner = []
    pn.on('pageerror', lambda e: ner.append(str(e)))
    pn.goto(BASE + '/', wait_until='domcontentloaded')
    pn.wait_for_function("!document.documentElement.classList.contains('intro')", timeout=15000)
    pn.wait_for_timeout(250)
    pn.locator('#zoomIn').click(); pn.wait_for_timeout(60)
    zmid = pn.evaluate(ST)['z']
    pn.wait_for_timeout(330); sfin = pn.evaluate(ST)
    print('  animated zoom: 60ms z=', round(zmid, 4), '→ final', sfin['pct'], round(sfin['z'], 4))
    check('a normal-motion zoomIn animates (mid state 1.20–1.41) then settles at exactly 120%',
          1.20 < zmid < 1.41 and sfin['pct'] == '120%' and near(sfin['z'], 1.416, .002), (zmid, sfin['z'], sfin['pct']))
    pn.locator('#mapReset').click(); pn.wait_for_timeout(90)
    smid = pn.evaluate(ST); pn.wait_for_timeout(650); sfin = pn.evaluate(ST)
    check('a normal-motion reset is an animated settle: mid state is not yet home, final is home with no settling',
          smid['settling'] and (abs(smid['world'][0] - sfin['world'][0]) > .6 or abs(smid['world'][1] - sfin['world'][1]) > .6) and sfin['pct'] == '100%' and near(sfin['mx'], HOME_1440[0]) and not sfin['settling'], (smid['settling'], smid['world'], sfin['pct'], sfin['settling']))
    pn.mouse.move(900, 450); pn.mouse.wheel(0, -180); pn.wait_for_timeout(80)
    swheel = pn.evaluate(ST)
    check('normal-motion wheel (factor capped at 1.22/event) zooms to 122% and shows reset', swheel['pct'] == '122%' and near(swheel['z'], 1.4396, .003) and swheel['resetVis'], (swheel['pct'], swheel['z']))
    pn.wait_for_timeout(260); sw2 = pn.evaluate(ST)
    check('wheel zoom settles without a sticky settling class', not sw2['settling'] and sw2['pct'] == '122%', (sw2['pct'], sw2['settling']))
    pn.mouse.dblclick(1200, 580); pn.wait_for_timeout(700); sd = pn.evaluate(ST)
    check('double-click resets the normal-motion map to 100% + home', sd['pct'] == '100%' and sd['resetHidden'] and not sd['settling'], (sd['pct'], sd['resetHidden']))
    pn.screenshot(path=OUT + '/qa-1440-zoom-normal-home.png')
    check('normal-motion zoom session has no page errors', not ner, ner)
    ctxn.close()

    # ── 7. Reduced motion: instant zoom, no animations ────────────────
    h1('7. Reduced motion: zoom and reset apply instantly')
    ctxr = br.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    pr = ctxr.new_page(); rer = []
    pr.on('pageerror', lambda e: rer.append(str(e)))
    pr.goto(BASE + '/', wait_until='domcontentloaded'); pr.wait_for_timeout(320)
    check('reduced motion: intro skipped before zoom test', pr.evaluate("!document.documentElement.classList.contains('intro')"))
    pr.locator('#zoomIn').click(); pr.wait_for_timeout(20); sr = pr.evaluate(ST)
    check('reduced motion: button zoom lands at 120% within 20 ms', sr['pct'] == '120%' and near(sr['z'], 1.416, .002), (sr['pct'], sr['z']))
    pr.mouse.move(900, 450); pr.mouse.wheel(0, -180); pr.wait_for_timeout(20); sr = pr.evaluate(ST)
    check('reduced motion: wheel zoom lands at 146% within 20 ms', sr['pct'] == '146%' and near(sr['z'], 1.7275, .003), (sr['pct'], sr['z']))
    pr.locator('#mapReset').click(); pr.wait_for_timeout(20); sr = pr.evaluate(ST)
    check('reduced motion: reset is instant (100%, home, reset hidden)', sr['pct'] == '100%' and sr['resetHidden'] and near(sr['mx'], HOME_1440[0]) and near(sr['my'], HOME_1440[1]), (sr['pct'], sr['mx']))
    check('reduced-motion zoom session has no page errors', not rer, rer)
    ctxr.close()

    # ── 8. Mobile 390: controls, pinch, vertical scroll, detail ────────
    h1('8. Mobile 390×844: zoom control, pinch, scroll isolation, detail')
    ctxm = br.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    pm = ctxm.new_page(); mer = []
    pm.on('pageerror', lambda e: mer.append(str(e)))
    pm.on('console', lambda m: mer.append('console:' + m.text) if m.type == 'error' else None)
    pm.goto(BASE + '/?still', wait_until='domcontentloaded'); pm.wait_for_timeout(800)
    cdp = ctxm.new_cdp_session(pm)
    m0 = pm.evaluate(ST)
    check('390 home: 100%, reset hidden, control visible inside the map, clear of all pins/chips/hint',
          m0['pct'] == '100%' and m0['resetHidden'] and m0['ctlVis'] == 'visible' and m0['ctl'][0] >= 0 and m0['ctl'][2] <= 390 and m0['ctl'][1] >= m0['map'][1] and m0['ctl'][3] <= m0['map'][3] and pm.evaluate(CTL_CLEAR) == [], (m0['ctl'], pm.evaluate(CTL_CLEAR)))
    mh = pm.evaluate("""() => ({d:getComputedStyle(document.querySelector('.hint-d')).display, m:getComputedStyle(document.querySelector('.hint-m')).display, txt:document.querySelector('.hint-m').textContent})""")
    check('mobile hint mentions dual-finger zoom and uses the touch copy', mh['d'] == 'none' and mh['m'] != 'none' and '双指缩放' in mh['txt'] and '左右' in mh['txt'], mh)
    pm.locator('#zoomIn').tap(); pm.wait_for_timeout(330)
    m1 = pm.evaluate(ST)
    check('tapping + on mobile steps to 120%, reveals reset and fades the hint',
          m1['pct'] == '120%' and m1['resetVis'] and 'has-reset' in m1['chips'] and m1['hintOp'] < .05, (m1['pct'], m1['chips'], m1['hintOp']))
    check('mobile zoomed control stays clear of the three-chip row', pm.evaluate(CTL_CLEAR) == [], pm.evaluate(CTL_CLEAR))
    pm.screenshot(path=OUT + '/qa-390-zoom-in.png')
    m0x = m1['ctl']
    check('mobile control is still inside the 390 map after zoom', m0x[0] >= 0 and m0x[2] <= 390 and m0x[3] <= m1['map'][3])

    # Pinch out: two fingers on the map, symmetric around the map centre
    pm.reload(wait_until='domcontentloaded'); pm.wait_for_timeout(750); cdp = ctxm.new_cdp_session(pm)
    f0 = pm.evaluate(FOCAL, [195, 245])
    pinch(cdp, 195, 245, 14, 22)
    pm.wait_for_timeout(350)
    mp = pm.evaluate(ST); f1 = pm.evaluate(FOCAL, [195, 245])
    print('  pinch: →', mp['pct'], 'z', round(mp['z'], 3), 'scrollY', mp['sy'], 'focal', [round(v, 3) for v in f1])
    check('two-finger pinch-out zooms the map to ~157% (z≈1.854)', near(mp['z'], 1.18 * (44 / 28), .04) and 155 <= float(mp['pct'][:-1]) <= 159, (mp['z'], mp['pct']))
    check('pinch shows reset, clears pinching and does not scroll the page', mp['resetVis'] and not mp['pinching'] and mp['sy'] == 0, (mp['resetVis'], mp['pinching'], mp['sy']))
    check('pinch keeps the centre focal point steady', near(f0[0], f1[0], .02) and near(f0[1], f1[1], .02), (f0, f1))
    pm.screenshot(path=OUT + '/qa-390-zoom-pinch.png')

    # Pinch over a control must not zoom
    pm.evaluate("document.querySelector('#mapReset').click()"); pm.wait_for_timeout(520)
    pb = pm.evaluate("""() => { const a=[...document.querySelectorAll('#chips .lchip:not([hidden])')].map(e=>e.getBoundingClientRect()); if(!a.length) return null; return [(a[0].left+a[1].right)/2, a[0].top+a[0].height/2, a[1].left, a[1].right]; }""")
    print('  chips pinch point', [round(v, 1) for v in pb])
    if pb:
        pinch(cdp, pb[0], pb[1], 20, 46)
        pm.wait_for_timeout(250)
        check('pinching over the layer chips does not zoom the map', near(pm.evaluate(ST)['z'], 1.18, .002), pm.evaluate(ST)['z'])

    # Vertical swipe scrolls, does not zoom or pan
    pm.reload(wait_until='domcontentloaded'); pm.wait_for_timeout(750); cdp = ctxm.new_cdp_session(pm)
    swipe(cdp, 195, 300, 195, 150)
    pm.wait_for_timeout(500)
    mv = pm.evaluate(ST)
    print('  vertical swipe: scrollY', round(mv['sy']), 'z', round(mv['z'], 3))
    check('a one-finger vertical swipe still scrolls the page and leaves zoom at 100%',
          mv['sy'] > 80 and near(mv['z'], 1.18, .002) and mv['pct'] == '100%', (mv['sy'], mv['z']))
    pm.evaluate('window.scrollTo(0, 0)'); pm.wait_for_timeout(250)

    # Detail: pinch inside card ignored, pinch on map while open zooms & keeps sheet
    pm.locator('.marker[data-city="北京"] .mpill').tap(); pm.wait_for_timeout(600)
    d0 = pm.evaluate(ST)
    check('390: tapping 北京 opens the sheet, hides the zoom control and layer chips',
          d0['open'] and d0['city'] == '北京' and d0['ctlVis'] == 'hidden' and d0['ctlOp'] < .05, (d0['open'], d0['ctlVis'], d0['ctlOp']))
    zopen = d0['z']
    pinch(cdp, 195, 250, 20, 44)
    pm.wait_for_timeout(300)
    check('pinching inside the open detail sheet does not zoom the map', near(pm.evaluate(ST)['z'], zopen, .002), pm.evaluate(ST)['z'])
    pinch(cdp, 195, 455, 14, 24)
    pm.wait_for_timeout(350)
    md = pm.evaluate(ST)
    print('  pinch below the sheet with detail open →', md['pct'], md['z'], 'open', md['open'])
    check('pinching the map area outside the open sheet zooms (~170%) and keeps the sheet open',
          md['open'] and 165 <= float(md['pct'][:-1]) <= 175 and md['ctlVis'] == 'hidden', (md['pct'], md['open']))
    pm.screenshot(path=OUT + '/qa-390-zoom-detail.png')
    pm.locator('#dClose').tap(); pm.wait_for_timeout(300)
    mc = pm.evaluate(ST)
    check('closing the sheet reveals the zoom control and reset; the zoomed view is kept',
          mc['ctlVis'] == 'visible' and mc['resetVis'] and mc['pct'] == md['pct'], (mc['ctlVis'], mc['pct'], md['pct']))
    pm.locator('#mapReset').tap(); pm.wait_for_timeout(150); mr = pm.evaluate(ST)
    check('tapping 复位视图 after the pinch returns to 100% home', mr['pct'] == '100%' and mr['resetHidden'] and near(mr['mx'], HOME_390[0], 1.0) and near(mr['my'], HOME_390[1], 1.0), (mr['pct'], mr['mx'], mr['my']))
    # mobile dock 总览 resets zoom too
    pm.locator('#zoomOut').tap(); pm.wait_for_timeout(120)
    check('mobile "−" from home reaches 85%', pm.evaluate(ST)['pct'] == '85%', pm.evaluate(ST)['pct'])
    pm.locator('.rail .rbtn[data-rail="0"]').tap(); pm.wait_for_timeout(700)
    check('mobile dock 总览 resets zoom to the anchored home', pm.evaluate(ST)['pct'] == '100%' and pm.evaluate(ST)['resetHidden'])
    check('mobile zoom session has no page/console errors', not mer, mer)
    ctxm.close()

    # ── 9. Tablet 768 ─────────────────────────────────────────────────
    h1('9. Tablet 768×1024: control fits, buttons and reset')
    ct = br.new_context(viewport={'width': 768, 'height': 1024}, device_scale_factor=1)
    pt = ct.new_page(); ter = []
    pt.on('pageerror', lambda e: ter.append(str(e)))
    pt.goto(BASE + '/?still', wait_until='domcontentloaded'); pt.wait_for_timeout(750)
    t0 = pt.evaluate(ST)
    check('768: control visible, in the map and clear of mark pills/chips/hint',
          t0['pct'] == '100%' and t0['ctlVis'] == 'visible' and t0['ctl'][0] >= 0 and t0['ctl'][2] <= 768 and t0['ctl'][3] <= t0['map'][3] and pt.evaluate(CTL_CLEAR) == [], (t0['ctl'], pt.evaluate(CTL_CLEAR)))
    pt.locator('#zoomIn').click(); pt.wait_for_timeout(100)
    t1 = pt.evaluate(ST)
    check('768: + steps to 120%, reveals reset and stays clear', t1['pct'] == '120%' and t1['resetVis'] and pt.evaluate(CTL_CLEAR) == [], t1['pct'])
    pt.screenshot(path=OUT + '/qa-768-zoom.png')
    pt.locator('#mapReset').click(); pt.wait_for_timeout(120)
    check('768: reset returns home', pt.evaluate(ST)['pct'] == '100%' and pt.evaluate(ST)['resetHidden'])
    pt.locator('#zoomOut').click(); pt.wait_for_timeout(100)
    check('768: − from home reaches 85% and covers the 768×520 map box', pt.evaluate(ST)['pct'] == '85%' and covers(pt.evaluate(ST)), pt.evaluate(ST)['world'])
    pt.locator('#mapReset').click(); pt.wait_for_timeout(100)
    check('768: reset from 85% returns home', pt.evaluate(ST)['pct'] == '100%' and pt.evaluate(ST)['resetHidden'])
    check('tablet zoom session has no page errors', not ter, ter)
    ct.close()
    br.close()

reset_ops()
print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
if FAIL:
    for f in FAIL:
        print('  -', f)
    raise SystemExit(1)
