# -*- coding: utf-8 -*-
"""Mobile / tablet QA for the Lanxu air-quality dashboard (390×844 primary, 768×1024, 360×800)."""
import sys
from playwright.sync_api import sync_playwright
from qa_common import reset_ops

OUT = 'logs/ui-audit'
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'
PASS = 0
FAIL = []


def check(name, cond, extra=''):
    global PASS
    if cond:
        PASS += 1
        print('  ok  ' + name)
    else:
        FAIL.append((name, extra))
        print('  FAIL ' + name + (' — ' + str(extra) if extra != '' else ''))


def bb(page, sel):
    loc = page.locator(sel).first
    try:
        if loc.count() == 0:
            return None
        return loc.bounding_box()
    except Exception:
        return None


def inside(box, outer, tol=1.5):
    return bool(box and outer and box['x'] >= outer['x'] - tol and box['y'] >= outer['y'] - tol and
                box['x'] + box['width'] <= outer['x'] + outer['width'] + tol and
                box['y'] + box['height'] <= outer['y'] + outer['height'] + tol)


def intersects(a, b, pad=0):
    if not a or not b:
        return False
    return not (a['x'] + a['width'] <= b['x'] + pad or b['x'] + b['width'] <= a['x'] + pad or
                a['y'] + a['height'] <= b['y'] + pad or b['y'] + b['height'] <= a['y'] + pad)


def hit_is_go(page, box):
    """Return True when a point inside the go button actually hit-tests to the button."""
    r = page.evaluate("""([x,y]) => { const e = document.elementFromPoint(x,y); return !!(e && e.closest && e.closest('#go')); }""",
                      [box['x'] + box['width'] / 2, box['y'] + box['height'] / 2])
    return r


def tiny_text(page):
    return page.evaluate("""() => {
      const out = [];
      for (const e of document.querySelectorAll('body *')) {
        if (e.closest('.sr-only') || e.classList.contains('rbadge')) continue;
        const hasText = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        if (!hasText) continue;
        const cs = getComputedStyle(e);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        const r = e.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) continue;
        const fs = parseFloat(cs.fontSize);
        if (fs < 10.99) out.push([e.tagName, e.id || String(e.className).slice(0, 24), fs, e.textContent.trim().slice(0, 20)]);
      }
      return out.slice(0, 10);
    }""")


def layout_overflow(page):
    return page.evaluate("""() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
        bsw: document.body.scrollWidth, sh: document.documentElement.scrollHeight, ih: innerHeight})""")


reset_ops()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    errs = []
    cons = []

    # ───────────────────────── 390 × 844 ─────────────────────────
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    page = ctx.new_page()
    page.set_default_timeout(9000)
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.on('console', lambda m: cons.append((m.type, m.text)) if m.type in ('error', 'warning') else None)
    page.goto('http://127.0.0.1:8077/?still', wait_until='networkidle')
    page.wait_for_timeout(350)

    print('\n== M1. 390×844 first paint & layout ==')
    ovf = layout_overflow(page)
    check('390: no horizontal overflow', ovf['sw'] == 390 and ovf['bsw'] <= 390 and ovf['cw'] == 390, ovf)
    check('390: page scrolls vertically', ovf['sh'] > 1500, ovf['sh'])
    mp = bb(page, '#map')
    check('390: map is 390 wide, ~490 tall, top-anchored', mp and abs(mp['width'] - 390) < 1 and 470 <= mp['height'] <= 500 and mp['y'] == 0, mp)
    cards = {k: bb(page, '#' + k) for k in ('ov', 'wo', 'comp', 'trend', 'feed')}
    check('390: card order overview→wo→comp→trend→feed', cards['ov']['y'] < cards['wo']['y'] < cards['comp']['y'] < cards['trend']['y'] < cards['feed']['y'], {k: round(v['y']) for k, v in cards.items()})
    check('390: cards full column width (366) at x=12', all(abs(cards[k]['x'] - 12) < 1 and abs(cards[k]['width'] - 366) < 1 for k in cards), {k: (round(v['x']), round(v['width'])) for k, v in cards.items()})
    check('390: no card overlap & gap ≥10px', all(cards[b]['y'] - (cards[a]['y'] + cards[a]['height']) >= 9 for a, b in zip(('ov', 'wo', 'comp', 'trend'), ('wo', 'comp', 'trend', 'feed'))), [(a, round(cards[b]['y'] - (cards[a]['y'] + cards[a]['height']))) for a, b in zip(('ov', 'wo', 'comp', 'trend'), ('wo', 'comp', 'trend', 'feed'))])
    check('390: overview starts just below map', cards['ov']['y'] >= mp['y'] + mp['height'] - 1 and cards['ov']['y'] < mp['y'] + mp['height'] + 30, (round(cards['ov']['y']), round(mp['y'] + mp['height'])))
    rail = bb(page, '.rail')
    check('390: dock is a centred fixed bar inside the viewport', rail and rail['x'] >= 0 and rail['x'] + rail['width'] <= 390 and rail['y'] + rail['height'] <= 844 and rail['y'] > 740, rail)
    rbs = page.locator('.rbtn').all()
    rb_boxes = [r.bounding_box() for r in rbs]
    check('390: 6 dock buttons, each 46×46, all inside rail', len(rbs) == 6 and all(b and abs(b['width'] - 46) < 1 and abs(b['height'] - 46) < 1 for b in rb_boxes) and all(inside(b, rail, 2) for b in rb_boxes), [(round(b['x']), round(b['y'])) for b in rb_boxes if b])
    chips = bb(page, '.chips')
    check('390: layer chips sit 74px above the map bottom', chips and abs((chips['y'] + chips['height']) - (mp['y'] + mp['height'] - 74)) < 2 and chips['x'] >= 8, chips)
    markers = page.locator('.marker').all()
    mboxes = [m.bounding_box() for m in markers]
    check('390: 3 block pins, pills inside map & not clipped', len(markers) == 3 and all(b and b['x'] >= 0 and b['x'] + b['width'] <= 390 and b['y'] >= 0 and b['y'] + b['height'] <= mp['height'] for b in mboxes), [(round(b['x']), round(b['y']), round(b['y'] + b['height'])) for b in mboxes if b])
    feed_abs = page.evaluate("() => { const r = document.querySelector('#feed').getBoundingClientRect(); return {bottom: r.bottom + scrollY}; }")
    check('390: last feed card clears dock area (bottom padding)', feed_abs['bottom'] + 84 <= ovf['sh'], (round(feed_abs['bottom']), ovf['sh']))
    tiny = tiny_text(page)
    check('390: no visible text under 11px', len(tiny) == 0, tiny[:6])
    check('390: desktop search pill & wordmark suffix hidden', page.locator('.search').is_hidden() and page.locator('.wm-latin').is_hidden())
    page.screenshot(path=OUT + '/qa-390-still.png')
    page.screenshot(path=OUT + '/qa-390-full.png', full_page=True)

    print('\n== M2. 390: detail sheet, hidden chips, review chain ==')
    page.locator('.marker[data-city="石河子"] .mpill').click()
    page.wait_for_timeout(360)
    check('390: detail opens inside the map', page.locator('#detail.open').count() == 1 and page.evaluate("!!document.querySelector('#map #detail.open')"))
    db = bb(page, '#detail')
    gob = bb(page, '#go')
    check('390: detail sheet stays inside map with 300px max width', db and db['x'] >= 0 and db['x'] + db['width'] <= 390 and db['y'] >= 0 and db['y'] + db['height'] <= mp['y'] + mp['height'] + 1 and db['width'] <= 300.5, db)
    check('390: detail sheet is not taller than the map (no hidden content)', db and db['height'] <= mp['height'] - 70, db and round(db['height']))
    check('390: go button 42px tall, fully inside detail', gob and abs(gob['height'] - 42) < 1 and inside(gob, db, 1), gob)
    hit = page.evaluate("""() => { const g = document.querySelector('#go').getBoundingClientRect(); const ys = g.top + g.height/2; const out=[]; for (const fx of [0.03,0.1,0.5,0.9,0.97]) { const el=document.elementFromPoint(g.left+g.width*fx, ys); out.push(!!(el && el.closest('#go'))); } return out; }""")
    check('390: all points across #go hit the button (chips do not cover it)', all(hit), hit)
    cvis = page.evaluate("getComputedStyle(document.querySelector('.chips')).visibility")
    check('390: layer chips are hidden while the city sheet is open', cvis == 'hidden' and page.evaluate("document.body.classList.contains('detail-open')"), cvis)
    chip_hit = page.evaluate("""() => { const g=document.querySelector('#go').getBoundingClientRect(); const el=document.elementFromPoint(g.left+3, g.top+g.height/2); return el ? (el.closest('#go') ? 'go' : el.closest('.detail') ? 'detail' : el.className) : null; }""")
    check('390: previously covered left edge now hit-tests to the go button, not chips', chip_hit == 'go', chip_hit)
    dt = page.locator('#detail').inner_text()
    check('390: detail shows city grade, AQI, sub-indexes & action', all(x in dt for x in ('石河子', '141.4', '108.9', '142.5', '50.0', '开始研判')), dt.replace('\n', ' | ')[:200])
    page.screenshot(path=OUT + '/qa-390-detail.png')
    # outside tap closes; chips come back
    page.mouse.click(200, 455)
    page.wait_for_timeout(300)
    check('390: tapping empty map closes detail & restores chips', page.locator('#detail.open').count() == 0 and cvis == 'hidden' and page.evaluate("getComputedStyle(document.querySelector('.chips')).visibility") == 'visible' and not page.evaluate("document.body.classList.contains('detail-open')"))
    # Esc closes too
    page.locator('.marker[data-city="汕尾"] .mpill').click(); page.wait_for_timeout(300)
    check('390: 汕尾 pin opens its own sheet', page.locator('#detail.open').count() == 1 and page.locator('#dCity').inner_text() == '汕尾')
    page.keyboard.press('Escape'); page.wait_for_timeout(250)
    check('390: Escape closes the mobile sheet', page.locator('#detail.open').count() == 0 and page.evaluate("getComputedStyle(document.querySelector('.chips')).visibility") == 'visible')
    # review on mobile (still state = instant end state)
    page.locator('.marker[data-city="石河子"] .mpill').click(); page.wait_for_timeout(320)
    page.locator('#go').click(); page.wait_for_timeout(250)
    check('390: review completes to end state', page.locator('#woProgress').inner_text() == '75%' and page.locator('#woStep').inner_text() == '3 / 4' and page.locator('#ovMeta').inner_text() == '已研判 1 城' and page.locator('#go.done').count() == 1, (page.locator('#woProgress').inner_text(), page.locator('#ovMeta').inner_text()))
    check('390: review button becomes the enabled brief action', '研判完成' in page.locator('#goBText').inner_text() and 'action' in (page.locator('#go').get_attribute('class') or '') and page.locator('#go').get_attribute('aria-disabled') is None, (page.locator('#goBText').inner_text(), page.locator('#go').get_attribute('class')))
    check('390: mobile feed prepends Crew row, trims to 3', page.locator('#feedList > li').count() == 3 and '值班组' in page.locator('#feedList > li').first.inner_text() and '研判' in page.locator('#feedList > li').first.inner_text())
    page.screenshot(path=OUT + '/qa-390-reviewed.png')
    page.locator('#dClose').click(); page.wait_for_timeout(250)
    check('390: close button closes sheet', page.locator('#detail.open').count() == 0)
    page.evaluate("document.querySelector('#feed').scrollIntoView({block:'center'})"); page.wait_for_timeout(200)
    page.screenshot(path=OUT + '/qa-390-revised-feed.png')
    page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(200)

    print('\n== M3. 390: mobile search dialog ==')
    check('390: mobile search icon visible', page.locator('#msearch').is_visible())
    page.locator('#msearch').click(); page.wait_for_timeout(300)
    dlg = bb(page, '#dlgSearch')
    check('390: search dialog opens and fits viewport', page.locator('#dlgSearch').evaluate('d => d.open') and dlg and inside(dlg, {'x': 0, 'y': 0, 'width': 390, 'height': 844}, 1), dlg)
    check('390: search input is focused', page.evaluate("document.activeElement && document.activeElement.id") == 'q2')
    page.screenshot(path=OUT + '/qa-390-search-empty.png')
    page.locator('#q2').fill('河南'); page.wait_for_timeout(320)
    nres = page.locator('#searchRes2 .sres-item').count()
    check('390: typing 河南 yields results', nres >= 1, nres)
    srb = bb(page, '#searchRes2')
    check('390: search result panel fits inside dialog width', srb and srb['x'] >= 0 and srb['x'] + srb['width'] <= 391, srb)
    page.screenshot(path=OUT + '/qa-390-search.png')
    page.locator('#searchRes2 .sres-item').first.click(); page.wait_for_timeout(350)
    check('390: picking a result closes dialog, scrolls to map, opens detail', page.locator('#dlgSearch').evaluate('d => !d.open') and page.locator('#detail.open').count() == 1 and page.evaluate('scrollY') < 10 and page.evaluate("document.querySelector('#dProv').textContent") == '河南省', (page.locator('#dProv').inner_text(), page.evaluate('scrollY')))
    check('390: after search-open the layer chips hide again', page.evaluate("getComputedStyle(document.querySelector('.chips')).visibility") == 'hidden')
    page.keyboard.press('Escape'); page.wait_for_timeout(250)
    check('390: Escape closes searched city sheet', page.locator('#detail.open').count() == 0)
    page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(150)

    print('\n== M4. 390: bell, alerts dialog, dock ==')
    page.locator('#bell').click(); page.wait_for_timeout(320)
    dab = bb(page, '#dlgAlerts')
    check('390: alerts dialog opens & fits viewport', page.locator('#dlgAlerts').evaluate('d => d.open') and dab and inside(dab, {'x': 0, 'y': 0, 'width': 390, 'height': 844}, 1), dab)
    check('390: alerts list has 16 rows and the scrollable list lives inside dialog', page.locator('#dlgAlerts .arow').count() == 16 and page.locator('#dlgAlerts .alist').evaluate('e => e.scrollHeight > e.clientHeight'), (page.locator('#dlgAlerts .arow').count(), page.locator('#dlgAlerts .alist').evaluate('e => [e.scrollHeight, e.clientHeight]')))
    check('390: alerts row does not overflow dialog', all(x <= dab['x'] + dab['width'] + 1 for x in [bb(page, '#dlgAlerts .arow')['x'] + bb(page, '#dlgAlerts .arow')['width']]))
    page.screenshot(path=OUT + '/qa-390-alerts.png')
    page.locator('#dlgAlerts .arow').first.click(); page.wait_for_timeout(400)
    check('390: alert row jumps to top, opens 石河子 sheet & closes dialog', page.locator('#dlgAlerts').evaluate('d => !d.open') and page.locator('#detail.open').count() == 1 and page.locator('#dCity').inner_text() == '石河子' and page.evaluate('scrollY') < 10, (page.locator('#dCity').inner_text(), page.evaluate('scrollY')))
    page.locator('#dClose').click(); page.wait_for_timeout(200)
    # dock opens alerts from anywhere on the page
    page.evaluate("document.querySelector('#trend').scrollIntoView({block:'center'})"); page.wait_for_timeout(200)
    page.locator('.rbtn[data-rail="2"]').click(); page.wait_for_timeout(300)
    check('390: dock bell opens alerts from scrolled position', page.locator('#dlgAlerts').evaluate('d => d.open') and page.locator('.rbtn[data-rail="2"]').get_attribute('class').find('on') >= 0)
    page.keyboard.press('Escape'); page.wait_for_timeout(200)
    check('390: Escape closes alerts', page.locator('#dlgAlerts').evaluate('d => !d.open'))

    print('\n== M5. 390: chart read & hover ==')
    page.evaluate("document.querySelector('#trend').scrollIntoView({block:'center'})"); page.wait_for_timeout(250)
    page.mouse.move(4, 4); page.wait_for_timeout(250)
    sel = page.evaluate("() => document.querySelector('.bar.on') ? document.querySelector('.bar.on').dataset.m : null")
    tt = page.locator('#ttip').inner_text()
    # After finishing the review in M2, the baseline highlight deliberately moves to the latest month (Dec).
    check('390: baseline after review = Dec (latest month)', sel == '11' and tt == '12月 · 52.8 AQI', (sel, tt))
    tb = bb(page, '#ttip'); tools = bb(page, '.trendtools'); tr = bb(page, '#trend')
    check('390: tooltip fits inside the trend card', tb and inside(tb, tr, 1), (tb, tr))
    check('390: tooltip does not overlap the metric controls', not intersects(tb, tools), (tb, tools))
    page.screenshot(path=OUT + '/qa-390-chart.png')
    xinfo = page.evaluate("""() => ({labels: [...document.querySelectorAll('#xaxis .xmon')].map(e => ({t:e.getAttribute('aria-label'), x:e.getBoundingClientRect().x, w:e.getBoundingClientRect().width, fs:getComputedStyle(e).fontSize, hidden:getComputedStyle(e.querySelector('.xmu')).display === 'none', visible: e.offsetWidth > 0})), frame: (()=>{const r=document.querySelector('#xaxis').getBoundingClientRect(); return {x:r.x,w:r.width}})(), sw: document.documentElement.scrollWidth})""")
    labs = xinfo['labels']
    check('390: 12 month labels are rendered, short & non-overlapping', len(labs) == 12 and all(l['visible'] and l['t'] for l in labs) and all(l['x'] + l['w'] <= labs[i + 1]['x'] + 1 for i, l in enumerate(labs[:-1])), [(l['t'], round(l['x']), round(l['w'])) for l in labs])
    check('390: month suffix is hidden, labels stay inside the frame (350px grid)', all(l['hidden'] for l in labs) and all(l['x'] >= xinfo['frame']['x'] - 1 and l['x'] + l['w'] <= xinfo['frame']['x'] + xinfo['frame']['w'] + 1 for l in labs), xinfo['frame'])
    check('390: labels are exactly 11px', all(l['fs'] == '11px' for l in labs), set(l['fs'] for l in labs))
    # hover second bar
    bar = page.locator('.bar').nth(1)
    bar.hover(); page.wait_for_timeout(320)
    check('390: bar hover moves highlight + tooltip to Feb', page.evaluate("document.querySelector('.bar.on').dataset.m") == '1' and page.locator('#ttip').inner_text() == '2月 · 68.2 AQI', page.locator('#ttip').inner_text())
    page.mouse.move(4, 4); page.wait_for_timeout(320)
    check('390: leaving chart restores Dec baseline', page.evaluate("document.querySelector('.bar.on').dataset.m") == '11' and page.locator('#ttip').inner_text() == '12月 · 52.8 AQI', (page.evaluate("document.querySelector('.bar.on').dataset.m"), page.locator('#ttip').inner_text()))
    # metric menu
    page.locator('#metricBtn').click(); page.wait_for_timeout(180)
    menu = bb(page, '#metricMenu')
    check('390: metric menu fits viewport', page.locator('#metricMenu').is_visible() and menu and menu['x'] >= 0 and menu['x'] + menu['width'] <= 390 and menu['y'] >= 0 and menu['y'] + menu['height'] <= 844, menu)
    page.locator('#metricMenu [data-metric="pm25"]').click(); page.wait_for_timeout(300)
    page.mouse.move(4, 4); page.wait_for_timeout(300)
    check('390: metric switches to PM2.5 and tooltip resets to baseline (Dec)', page.locator('#metricLab').inner_text() == 'PM2.5 月均' and page.locator('#ttip').inner_text() == '12月 · 34.1 μg/m³', (page.locator('#metricLab').inner_text(), page.locator('#ttip').inner_text()))
    page.locator('#metricBtn').click(); page.wait_for_timeout(150)
    page.locator('#metricMenu [data-metric="good"]').click(); page.wait_for_timeout(300)
    page.mouse.move(4, 4); page.wait_for_timeout(300)
    check('390: metric switches to good rate', page.locator('#metricLab').inner_text() == '优良率' and page.locator('#ttip').inner_text() == '12月 · 89.5% 优良', (page.locator('#metricLab').inner_text(), page.locator('#ttip').inner_text()))
    page.locator('#metricBtn').click(); page.wait_for_timeout(150)
    page.locator('#metricMenu [data-metric="aqi"]').click(); page.wait_for_timeout(280)
    page.mouse.move(4, 4); page.wait_for_timeout(280)
    check('390: back to AQI / Dec baseline', page.locator('#ttip').inner_text() == '12月 · 52.8 AQI', page.locator('#ttip').inner_text())

    print('\n== M6. 390: legend jump scrolls back to the map sheet ==')
    page.locator('#comp').scroll_into_view_if_needed(); page.wait_for_timeout(200)
    page.locator('#compLegend .lgi').first.click(); page.wait_for_timeout(500)
    check('390: legend pick opens detail & scrolls to map', page.locator('#detail.open').count() == 1 and page.evaluate('scrollY') < 12, (page.locator('#dCity').inner_text(), page.evaluate('scrollY')))
    page.screenshot(path=OUT + '/qa-390-detail-legend.png')
    page.locator('#dClose').click(); page.wait_for_timeout(200)

    print('\n== M7. 390: overview & method dialogs fit ==')
    page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(150)
    page.locator('#expand').click(); page.wait_for_timeout(300)
    odb = bb(page, '#dlgOverview')
    check('390: overview dialog opens & stays in viewport', page.locator('#dlgOverview').evaluate('d => d.open') and odb and inside(odb, {'x': 0, 'y': 0, 'width': 390, 'height': 844}, 1), odb)
    check('390: overview dialog body not clipped horizontally', page.locator('#dlgOverview').evaluate("d => d.scrollWidth <= d.clientWidth + 1"))
    gr_h = page.evaluate("() => Math.max(...[...document.querySelectorAll('#dlgOverview .odgraderow .gn')].map(e => e.getBoundingClientRect().height))")
    check('390: grade legend labels stay on one line', gr_h <= 22, gr_h)
    page.screenshot(path=OUT + '/qa-390-overview.png')
    page.keyboard.press('Escape'); page.wait_for_timeout(200)
    page.locator('#profile').click(); page.wait_for_timeout(180)
    pm = bb(page, '#profileMenu')
    check('390: profile menu fits viewport', page.locator('#profileMenu').is_visible() and pm and pm['x'] >= 0 and pm['x'] + pm['width'] <= 390, pm)
    page.locator('#profileMenu [data-action="method"]').click(); page.wait_for_timeout(300)
    mdb = bb(page, '#dlgMethod')
    check('390: method dialog opens & fits viewport', page.locator('#dlgMethod').evaluate('d => d.open') and mdb and inside(mdb, {'x': 0, 'y': 0, 'width': 390, 'height': 844}, 1), mdb)
    page.screenshot(path=OUT + '/qa-390-method.png')
    page.keyboard.press('Escape'); page.wait_for_timeout(200)

    check('390: no page errors', not errs, errs)
    cbad = [c for c in cons if c[0] == 'error']
    check('390: no console errors', not cbad, cbad[:3])
    ctx.close()

    # ───────────────────────── 768 × 1024 ─────────────────────────
    print('\n== T1. 768×1024 tablet ==')
    tctx = browser.new_context(viewport={'width': 768, 'height': 1024}, device_scale_factor=1)
    tp = tctx.new_page(); tp.set_default_timeout(9000)
    ter = []; tp.on('pageerror', lambda e: ter.append(str(e)))
    tp.on('console', lambda m: cons.append(('t', m.type, m.text)) if m.type == 'error' else None)
    tp.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); tp.wait_for_timeout(350)
    ov = layout_overflow(tp)
    check('768: no horizontal overflow', ov['sw'] == 768 and ov['bsw'] <= 768 and ov['cw'] == 768, ov)
    mv = bb(tp, '#map')
    check('768: map 768×520 with cards centred in 600px column', mv and abs(mv['width'] - 768) < 1 and abs(mv['height'] - 520) < 1, mv)
    tcards = {k: bb(tp, '#' + k) for k in ('ov', 'wo', 'comp', 'trend', 'feed')}
    check('768: cards centred at x=84, width 600', all(abs(tcards[k]['x'] - 84) < 1 and abs(tcards[k]['width'] - 600) < 1 for k in tcards), {k: (round(v['x']), round(v['width'])) for k, v in tcards.items()})
    check('768: tablet card order intact', tcards['ov']['y'] < tcards['wo']['y'] < tcards['comp']['y'] < tcards['trend']['y'] < tcards['feed']['y'])
    trl = bb(tp, '.rail')
    check('768: dock centred & inside viewport', trl and abs((trl['x'] + trl['width'] / 2) - 384) < 2 and trl['y'] + trl['height'] <= 1024 and trl['x'] >= 0, trl)
    ttiny = tiny_text(tp)
    check('768: no visible text under 11px', len(ttiny) == 0, ttiny[:5])
    tp.screenshot(path=OUT + '/qa-768-still.png')
    tp.screenshot(path=OUT + '/qa-768-full.png', full_page=True)
    tp.locator('.marker[data-city="石河子"] .mpill').click(); tp.wait_for_timeout(340)
    tdb = bb(tp, '#detail'); tgo = bb(tp, '#go')
    check('768: detail sheet 300px wide, centred, inside map', tdb and abs(tdb['width'] - 300) < 1 and abs((tdb['x'] + tdb['width'] / 2) - 384) < 2 and tdb['y'] >= 0 and tdb['y'] + tdb['height'] <= 521, tdb)
    dtrend = bb(tp, '#dTrend')
    check('768: detail trend line wraps fully (no ellipsis / clipped data)', dtrend and tp.locator('#dTrend').evaluate("e => e.scrollWidth <= e.clientWidth + 1 && getComputedStyle(e).whiteSpace === 'normal'") and '峰值 12-09' in tp.locator('#dTrend').inner_text(), (dtrend, tp.locator('#dTrend').inner_text()))
    check('768: chips hidden & #go is clickable across its width', tp.evaluate("getComputedStyle(document.querySelector('.chips')).visibility") == 'hidden' and tp.evaluate("""() => { const g=document.querySelector('#go').getBoundingClientRect(); return [0.05,0.5,0.95].every(f => {const e=document.elementFromPoint(g.left+g.width*f, g.top+g.height/2); return e && e.closest('#go');}); }"""), tgo)
    tp.screenshot(path=OUT + '/qa-768-detail.png')
    check('768: no page errors', not ter, ter)
    tctx.close()

    # ───────────────────────── 360 × 800 narrow ─────────────────────────
    print('\n== N1. 360×800 narrow ==')
    nctx = browser.new_context(viewport={'width': 360, 'height': 800}, device_scale_factor=1)
    np_ = nctx.new_page(); np_.set_default_timeout(9000)
    np_.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); np_.wait_for_timeout(300)
    no = layout_overflow(np_)
    check('360: no horizontal overflow', no['sw'] == 360 and no['bsw'] <= 360 and no['cw'] == 360, no)
    nrl = bb(np_, '.rail'); nmap = bb(np_, '#map')
    check('360: map, dock and chips fit', nmap and nmap['width'] == 360 and nrl and nrl['x'] >= 0 and nrl['x'] + nrl['width'] <= 360 and bb(np_, '.chips')['x'] >= 0, (nmap, nrl))
    ntiny = tiny_text(np_)
    check('360: no visible text under 11px', len(ntiny) == 0, ntiny[:5])
    np_.screenshot(path=OUT + '/qa-360-still.png')
    np_.locator('.marker[data-city="北京"] .mpill').click(); np_.wait_for_timeout(320)
    ndb = bb(np_, '#detail'); ngo = bb(np_, '#go')
    check('360: detail sheet fits map & go button accessible', ndb and ndb['x'] >= 0 and ndb['x'] + ndb['width'] <= 360 and ndb['y'] >= 0 and ndb['y'] + ndb['height'] <= nmap['height'] + 1 and ngo and np_.evaluate("""() => { const g=document.querySelector('#go').getBoundingClientRect(); return [0.05,0.5,0.95].every(f => {const e=document.elementFromPoint(g.left+g.width*f, g.top+g.height/2); return e && e.closest('#go');}); }"""), (ndb, ngo))
    np_.screenshot(path=OUT + '/qa-360-detail.png')
    nctx.close()

    browser.close()

    print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
    for n, e in FAIL:
        print('  FAILED:', n, '—', e)
    sys.exit(1 if FAIL else 0)
