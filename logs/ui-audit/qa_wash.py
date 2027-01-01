# -*- coding: utf-8 -*-
"""Verifies that 浓度场 is a real, visible AQI concentration field (not a dead toggle)."""
import io
from PIL import Image, ImageChops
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
        FAIL.append((name, str(extra)))
        print('  FAIL ' + name + (' — ' + str(extra) if extra != '' else ''))


def shot_diff(a, b):
    ia = Image.open(io.BytesIO(a)).convert('RGB')
    ib = Image.open(io.BytesIO(b)).convert('RGB')
    d = ImageChops.difference(ia, ib)
    # count pixels where any channel moved meaningfully
    px = d.getdata()
    changed = sum(1 for r, g, bl in px if max(r, g, bl) > 8)
    total = ia.width * ia.height
    return changed, total


reset_ops()
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = br.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    p = ctx.new_page()
    errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('http://127.0.0.1:8077/?still', wait_until='networkidle')
    p.wait_for_timeout(450)

    info = p.evaluate("""() => {
        const c = document.querySelector('#wash');
        const cs = getComputedStyle(c);
        const ctx = c.getContext('2d');
        const d = ctx.getImageData(0, 0, c.width, c.height).data;
        let painted = 0, maxA = 0, sumA = 0;
        for (let i = 3; i < d.length; i += 4) { if (d[i] > 0) painted++; if (d[i] > maxA) maxA = d[i]; sumA += d[i]; }
        return {w: c.width, h: c.height, opacity: cs.opacity, cls: c.className,
                painted, maxA, coverage: painted / (c.width * c.height),
                washOn: document.querySelector('#chipWash').classList.contains('on'),
                pressed: document.querySelector('#chipWash').getAttribute('aria-pressed')};
    }""")
    print('  wash:', info)
    check('浓度场 canvas is real raster data (960×600)', info['w'] == 960 and info['h'] == 600, info)
    check('浓度场 covers a meaningful part of China, not a few specks', info['coverage'] > 0.08, round(info['coverage'], 3))
    check('浓度场 has soft alpha haze (max alpha < 255, no hard solid fill)', 20 < info['maxA'] < 255, info['maxA'])
    check('浓度场 is ON and aria-pressed at first load', info['washOn'] and info['pressed'] == 'true', info)
    check('canvas is visible (opacity 1)', abs(float(info['opacity']) - 1) < 0.01, info['opacity'])
    check('no page errors before toggle', not errs, errs)

    clip = {'x': 500, 'y': 80, 'width': 790, 'height': 470}
    on_shot = p.screenshot(clip=clip)
    on_shot_path = OUT + '/qa-1440-wash-on.png'
    p.screenshot(path=OUT + '/qa-1440-wash-on-full.png')

    # toggle 浓度场 OFF
    p.locator('#chipWash').click()
    p.wait_for_timeout(720)
    off = p.evaluate("""() => { const c=document.querySelector('#wash'); return {cls:c.className, op:getComputedStyle(c).opacity,
        on:document.querySelector('#chipWash').classList.contains('on'), pressed:document.querySelector('#chipWash').getAttribute('aria-pressed')}; }""")
    print('  after toggle:', off)
    check('clicking 浓度场 turns it OFF (class, opacity, aria)', 'off' in off['cls'] and float(off['op']) < 0.01 and not off['on'] and off['pressed'] == 'false', off)
    off_shot = p.screenshot(clip=clip)
    p.screenshot(path=OUT + '/qa-1440-wash-off.png', clip=clip)
    changed, total = shot_diff(on_shot, off_shot)
    print('  map pixels changed when wash toggled: %d / %d (%.1f%%)' % (changed, total, changed / total * 100))
    check('浓度场 toggle changes the map visibly (>8% of map crop)', changed > total * 0.08, '%d / %d' % (changed, total))

    # switch the field back on before checking layer independence
    p.locator('#chipWash').click(); p.wait_for_timeout(700)
    # Province layer off must NOT hide the wash (independent layers)
    p.locator('#chipBorders').click()
    p.wait_for_timeout(620)
    indep = p.evaluate("""() => ({washOn: !document.querySelector('#wash').classList.contains('off'),
        provOff: document.querySelector('#provs').hasAttribute('hidden'),
        washOpacity: getComputedStyle(document.querySelector('#wash')).opacity})""")
    check('turning 省界 OFF does not remove 浓度场', indep['washOn'] and indep['provOff'] and float(indep['washOpacity']) > 0.99, indep)
    p.screenshot(path=OUT + '/qa-1440-wash-only.png', clip=clip)

    # restore 省界; 浓度场 was already turned back ON after the off-shot
    p.locator('#chipBorders').click(); p.wait_for_timeout(720)
    rep = p.evaluate("""() => ({on:document.querySelector('#chipWash').classList.contains('on'), op:getComputedStyle(document.querySelector('#wash')).opacity,
        bordersOn:document.querySelector('#chipBorders').classList.contains('on'), bordersOff:document.querySelector('#provs').hasAttribute('hidden')})""")
    check('浓度场 can be turned back ON and both layers restore', rep['on'] and float(rep['op']) > 0.99 and rep['bordersOn'] and not rep['bordersOff'], rep)
    rep_shot = p.screenshot(clip=clip)
    changed2, total2 = shot_diff(on_shot, rep_shot)
    check('re-enabled field matches the first render (same deterministic field)', changed2 < total2 * 0.01, '%d / %d' % (changed2, total2))
    p.screenshot(path=OUT + '/qa-1440-wash-restored.png', clip=clip)

    # mobile: same field, scaled, and real toggle
    ctx2 = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    m = ctx2.new_page(); merrs = []
    m.on('pageerror', lambda e: merrs.append(str(e)))
    m.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); m.wait_for_timeout(350)
    mw = m.evaluate("""() => { const c=document.querySelector('#wash'), d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
        let n=0; for (let i=3;i<d.length;i+=4) if (d[i]>0) n++; return {w:c.width,h:c.height,cov:n/(c.width*c.height), on:document.querySelector('#chipWash').classList.contains('on')}; }""")
    check('390: wash canvas renders the same field', mw['w'] == 960 and mw['cov'] > 0.08 and mw['on'], mw)
    mc = {'x': 0, 'y': 75, 'width': 390, 'height': 330}
    m_on = m.screenshot(clip=mc)
    m.locator('#chipWash').click(); m.wait_for_timeout(700)
    m_off = m.screenshot(clip=mc)
    mch, mtot = shot_diff(m_on, m_off)
    print('  390 map pixels changed: %d / %d (%.1f%%)' % (mch, mtot, mch / mtot * 100))
    check('390: 浓度场 toggle visibly changes the map', mch > mtot * 0.08, '%d / %d' % (mch, mtot))
    check('390: no page errors with wash', not merrs, merrs)
    m.screenshot(path=OUT + '/qa-390-wash-off.png')
    m.locator('#chipWash').click(); m.wait_for_timeout(700)
    ctx2.close()

    # reduced motion: field must still be present and instant
    ctx3 = br.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1, reduced_motion='reduce')
    r = ctx3.new_page(); r.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); r.wait_for_timeout(100)
    rm = r.evaluate("""() => { const c=document.querySelector('#wash'); return {cov:(()=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>0)n++;return n/(c.width*c.height)})(), intro:document.documentElement.classList.contains('intro')}; }""")
    check('reduced motion: wash still rendered, intro skipped', rm['cov'] > 0.08 and rm['intro'] is False, rm)
    ctx3.close()
    ctx.close(); br.close()

print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
if FAIL:
    for f in FAIL:
        print('  -', f)
    raise SystemExit(1)
