# -*- coding: utf-8 -*-
"""Opening-sequence and prefers-reduced-motion QA for the Lanxu dashboard."""
import json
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
        FAIL.append((name, str(extra)))
        print('  FAIL ' + name + (' — ' + str(extra) if extra != '' else ''))


SAMPLER = r"""
window.__introSamples = [];
addEventListener('DOMContentLoaded', () => {
  const start = performance.now();
  const num = (s) => { const e = document.querySelector(s); return e ? parseFloat(getComputedStyle(e).opacity).toFixed(2) : null; };
  const txt = (s) => { const e = document.querySelector(s); return e ? e.textContent : null; };
  const tick = () => {
    window.__introSamples.push({
      t: Math.round(performance.now() - start),
      intro: document.documentElement.classList.contains('intro'),
      anims: document.getAnimations().filter(a => a.playState === 'running').length,
      ov: num('#ov'), plate: num('.plate'), good: txt('#goodVal'), donut: txt('#donutTotal'), ttip: num('#ttip'),
      inert: !!(document.querySelector('#app') && document.querySelector('#app').inert)
    });
    if (document.documentElement.classList.contains('intro') || performance.now() - start < 2600) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
});
"""

ANIM_COUNTER = r"""
window.__animCalls = 0;
const __origAnimate = Element.prototype.animate;
Element.prototype.animate = function () { window.__animCalls++; return __origAnimate.apply(this, arguments); };
"""

reset_ops()
with sync_playwright() as pw:
    # Headless software rasterisation can skip most rAF frames while the 116
    # opening animations composite (long gaps → counts appear to jump).
    # Uncapping the software frame loop makes the sampled timeline faithful.
    browser = pw.chromium.launch(
        executable_path=CHROME, headless=True,
        args=['--disable-frame-rate-limit', '--disable-gpu-vsync', '--disable-gpu']
    )

    # ─────────────── A. normal-motion opening sequence (1440) ───────────────
    print('\n== A. 1440×900 normal-motion opening sequence ==')
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = ctx.new_page(); page.set_default_timeout(8000)
    errs = []; cons = []
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.on('console', lambda m: cons.append((m.type, m.text)) if m.type in ('error', 'warning') else None)
    page.add_init_script(SAMPLER)
    page.goto('http://127.0.0.1:8077/', wait_until='domcontentloaded')
    state0 = page.evaluate("""() => ({
        intro: document.documentElement.classList.contains('intro'),
        inert: !!document.querySelector('#app').inert,
        ov: getComputedStyle(document.querySelector('#ov')).opacity,
        plate: getComputedStyle(document.querySelector('.plate')).opacity,
        animations: document.getAnimations().length,
        good: (document.querySelector('#goodVal') || {}).textContent,
        scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight]
    })""")
    print('  first frame:', state0)
    check('intro class present on first frame', state0['intro'] is True, state0)
    check('app is inert while intro is pending', state0['inert'] is True, state0)
    check('pre-state hides cards & plate', float(state0['ov']) == 0 and float(state0['plate']) == 0, (state0['ov'], state0['plate']))
    # Wait a fixed beat after first paint so the capture catches the reveal in progress.
    page.wait_for_timeout(550)
    started = page.evaluate("document.documentElement.classList.contains('intro') && document.getAnimations().some(a => a.playState === 'running')")
    check('intro animations actually start (fonts + plate ready)', started)
    if started:
        mid1 = page.evaluate("""() => ({intro: document.documentElement.classList.contains('intro'), inert: !!document.querySelector('#app').inert,
            anims: document.getAnimations().filter(a => a.playState === 'running').length, good: document.querySelector('#goodVal').textContent,
            ov: getComputedStyle(document.querySelector('#ov')).opacity, ttip: getComputedStyle(document.querySelector('#ttip')).opacity})""")
        print('  intro running:', mid1)
        page.screenshot(path=OUT + '/qa-1440-intro-early.png')
        page.wait_for_timeout(420)
        page.screenshot(path=OUT + '/qa-1440-intro-mid.png')
        mid2 = page.evaluate("""() => ({intro: document.documentElement.classList.contains('intro'), good: document.querySelector('#goodVal').textContent,
            donut: document.querySelector('#donutTotal').textContent, ttip: getComputedStyle(document.querySelector('#ttip')).opacity,
            animations: document.getAnimations().filter(a => a.playState === 'running').length})""")
        print('  intro mid:', mid2)
    # wait for the intro to settle
    page.wait_for_function("!document.documentElement.classList.contains('intro')", timeout=6000)
    page.wait_for_timeout(120)
    final = page.evaluate("""() => ({intro: document.documentElement.classList.contains('intro'), inert: !!document.querySelector('#app').inert,
        good: document.querySelector('#goodVal').textContent, donut: document.querySelector('#donutTotal').textContent,
        ttipText: document.querySelector('#ttip').textContent, ttipVis: getComputedStyle(document.querySelector('#ttip')).visibility, ttipOp: getComputedStyle(document.querySelector('#ttip')).opacity,
        ov: getComputedStyle(document.querySelector('#ov')).opacity, plate: getComputedStyle(document.querySelector('.plate')).opacity,
        introAnims: document.getAnimations().filter(a => a.effect && a.effect.target && ['ov','goodVal','donutTotal','ttip','plate'].includes(a.effect.target.id || a.effect.target.className)).length,
        running: document.getAnimations().filter(a => a.playState === 'running').length,
        barsOn: !!document.querySelector('#bars .bar.on'), sel: document.querySelector('#bars .bar.on').dataset.m,
        center: document.activeElement && document.activeElement.tagName})""")
    print('  intro settled:', final)
    samples = page.evaluate('window.__introSamples')
    with open(OUT + '/qa-intro-samples.json', 'w', encoding='utf-8') as f:
        json.dump(samples, f, ensure_ascii=False)
    first_intro = next((s for s in samples if s['intro']), None)
    first_anim = next((s for s in samples if s['anims'] > 0), None)
    first_done = next((s for s in samples if not s['intro']), None)
    first_final = next((s for s in samples if not s['intro'] and s['ttip'] == '1.00' and s['good'] == '95.2%'), None)
    check('samples captured the intro start → run → settle arc', bool(first_intro and first_anim and first_done and first_final), (bool(first_intro), bool(first_anim), bool(first_done), bool(first_final)))
    peak_anims = max((s['anims'] for s in samples if s['intro']), default=0)
    check('many intro animations were running at once (≥20)', peak_anims >= 20, peak_anims)
    check('app stayed inert throughout every intro sample', all(s['inert'] for s in samples if s['intro']) and any(s['inert'] for s in samples if s['intro']))
    check('intro mid-state was captured while counts were still climbing', any(s['intro'] and (s['good'] not in ('0.0%', '95.2%') or s['donut'] not in ('0', '16')) for s in samples))
    if first_intro and first_done:
        # sample time is relative to DOMContentLoaded, so the first non-intro sample is
        # the wall-clock time at which the opening sequence has fully settled.
        intro_ms = first_done['t']
        print('  first sample t=%s ms; settled at t=%s ms (sampled delta=%s ms)' % (first_intro['t'], first_done['t'], first_done['t'] - first_intro['t']))
        check('opening sequence settles ~1.6–2.6 s after first paint', 1400 <= intro_ms <= 3000, intro_ms)
    if first_anim and first_done:
        check('animations were running before the class was removed', first_anim['t'] < first_done['t'], (first_anim['t'], first_done['t']))
    # count-up really counted through intermediate values
    inter_good = sorted({s['good'] for s in samples if s['good'] and s['good'] not in ('0.0%', '95.2%')})
    inter_donut = sorted({s['donut'] for s in samples if s['donut'] and s['donut'] not in ('0', '16')})
    check('good-rate count animates through intermediate values', len(inter_good) >= 2, inter_good[:6])
    check('donut total counts through intermediate values', len(inter_donut) >= 2, inter_donut[:6])
    check('intro class removed & app no longer inert', final['intro'] is False and final['inert'] is False, final)
    check('settled final counts: 95.2% and 16', final['good'] == '95.2%' and final['donut'] == '16', (final['good'], final['donut']))
    check('settled tooltip is visible and reads Jan', final['ttipVis'] == 'visible' and final['ttipOp'] == '1' and final['ttipText'] == '1月 · 71.8 AQI', (final['ttipVis'], final['ttipOp'], final['ttipText']))
    check('settled cards & plate are fully opaque', float(final['ov']) == 1 and float(final['plate']) == 1, (final['ov'], final['plate']))
    check('intro animations do not linger after settling', final['introAnims'] == 0, final['introAnims'])
    check('final baseline bar exists, Jan on', final['barsOn'] and final['sel'] == '0', final['sel'])
    check('no page errors during intro', not errs, errs)
    check('no console errors during intro', not [c for c in cons if c[0] == 'error'], cons[:2])
    page.screenshot(path=OUT + '/qa-1440-intro-final.png')
    # second load: verify intro runs again and settles with no residual stuck state
    page.goto('http://127.0.0.1:8077/', wait_until='domcontentloaded')
    page.wait_for_function("!document.documentElement.classList.contains('intro')", timeout=7000)
    page.wait_for_timeout(100)
    again = page.evaluate("""() => ({op: getComputedStyle(document.querySelector('#ov')).opacity, inert: !!document.querySelector('#app').inert,
       good: document.querySelector('#goodVal').textContent, sel: document.querySelector('#bars .bar.on').dataset.m, intro: document.documentElement.classList.contains('intro')})""")
    check('a second load replays the intro and settles identically', again['intro'] is False and again['inert'] is False and again['good'] == '95.2%' and again['sel'] == '0' and float(again['op']) == 1, again)
    ctx.close()

    # ─────────────── B. prefers-reduced-motion at 1440 ───────────────
    print('\n== B. 1440×900 prefers-reduced-motion: reduce ==')
    rctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    rp = rctx.new_page(); rp.set_default_timeout(7000)
    rerr = []; rp.on('pageerror', lambda e: rerr.append(str(e)))
    rp.add_init_script(ANIM_COUNTER)
    rp.goto('http://127.0.0.1:8077/', wait_until='networkidle'); rp.wait_for_timeout(350)
    red = rp.evaluate("""() => ({reduce: matchMedia('(prefers-reduced-motion: reduce)').matches, intro: document.documentElement.classList.contains('intro'),
        inert: !!document.querySelector('#app').inert, anims: document.getAnimations().length, animCalls: window.__animCalls,
        good: document.querySelector('#goodVal').textContent, donut: document.querySelector('#donutTotal').textContent,
        ttip: document.querySelector('#ttip').textContent, ttipOp: getComputedStyle(document.querySelector('#ttip')).opacity,
        barsFilled: [...document.querySelectorAll('#bars .barfill')].filter(e => getComputedStyle(e).transform === 'none').length,
        ov: getComputedStyle(document.querySelector('#ov')).opacity, plate: getComputedStyle(document.querySelector('.plate')).opacity,
        ovMeta: document.querySelector('#ovMeta').textContent, goDone: document.querySelector('#go').classList.contains('done'),
        sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight})""")
    print('  reduced first paint:', red)
    check('reduced-motion media query is active', red['reduce'] is True)
    check('reduced motion: intro skipped, app usable immediately', red['intro'] is False and red['inert'] is False)
    check('reduced motion: zero WAAPI calls / zero running animations', red['animCalls'] == 0 and red['anims'] == 0, (red['animCalls'], red['anims']))
    check('reduced motion: final counts, tooltip, cards, plate already set', red['good'] == '95.2%' and red['donut'] == '16' and red['ttip'] == '1月 · 71.8 AQI' and float(red['ttipOp']) == 1 and float(red['ov']) == 1 and float(red['plate']) == 1, red)
    check('reduced motion: bars are at full height (no scaleY(0))', red['barsFilled'] == 12, red['barsFilled'])
    rp.screenshot(path=OUT + '/qa-1440-reduced.png')
    rp.locator('.marker[data-city="石河子"] .mpill').click(); rp.wait_for_timeout(60)
    rib = rp.evaluate("""() => ({open: document.querySelector('#detail').classList.contains('open'), op: getComputedStyle(document.querySelector('#detail')).opacity,
        vis: getComputedStyle(document.querySelector('#detail')).visibility, animCalls: window.__animCalls})""")
    check('reduced motion: detail opens at once (no fade)', rib['open'] and float(rib['op']) == 1 and rib['vis'] == 'visible', rib)
    rp.locator('#go').click(); rp.wait_for_timeout(60)
    rdone = rp.evaluate("""() => ({prog: document.querySelector('#woProgress').textContent, step: document.querySelector('#woStep').textContent,
        segs: document.querySelectorAll('#woSegs .seg.fill').length, meta: document.querySelector('#ovMeta').textContent,
        feed: [...document.querySelectorAll('#feedList > li')].map(e => e.textContent.trim()), done: document.querySelector('#go').classList.contains('done'),
        goB: document.querySelector('#goBText').textContent, animCalls: window.__animCalls, anims: document.getAnimations().length})""")
    print('  reduced review immediate:', {k: rdone[k] for k in ('prog', 'step', 'segs', 'meta', 'done', 'goB', 'animCalls', 'anims')})
    check('reduced motion: Start-picking chain applies end values immediately', rdone['prog'] == '75%' and rdone['step'] == '3 / 4' and rdone['segs'] == 3 and rdone['meta'] == '已研判 1 城' and rdone['done'] and '研判完成' in rdone['goB'], rdone)
    check('reduced motion: new 值班组 message replaces last row with no animation', len(rdone['feed']) == 3 and '值班组' in rdone['feed'][0] and '石河子' in rdone['feed'][0], rdone['feed'][0][:80])
    check('reduced motion: review creates zero animations', rdone['animCalls'] == 0 and rdone['anims'] == 0, (rdone['animCalls'], rdone['anims']))
    check('reduced motion: no page errors', not rerr, rerr)
    rp.screenshot(path=OUT + '/qa-1440-reduced-reviewed.png')
    rctx.close()

    # ─────────────── C. reduced-motion at 390 ───────────────
    print('\n== C. 390×844 prefers-reduced-motion ==')
    mctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, reduced_motion='reduce')
    mp = mctx.new_page(); mp.set_default_timeout(7000)
    merr = []; mp.on('pageerror', lambda e: merr.append(str(e)))
    mp.add_init_script(ANIM_COUNTER)
    mp.goto('http://127.0.0.1:8077/', wait_until='networkidle'); mp.wait_for_timeout(300)
    mred = mp.evaluate("""() => ({intro: document.documentElement.classList.contains('intro'), animCalls: window.__animCalls,
        anims: document.getAnimations().length, good: document.querySelector('#goodVal').textContent, ttip: document.querySelector('#ttip').textContent,
        sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, sh: document.documentElement.scrollHeight})""")
    check('390 reduced: intro skipped, zero animations', mred['intro'] is False and mred['animCalls'] == 0 and mred['anims'] == 0, mred)
    check('390 reduced: final state set, no horizontal overflow', mred['good'] == '95.2%' and mred['sw'] == 390 and mred['sh'] > 1500, mred)
    mp.screenshot(path=OUT + '/qa-390-reduced.png')
    mctx.close()

    # ─────────────── D. normal-motion mobile opening settles ───────────────
    print('\n== D. 390×844 normal-motion opening sequence ==')
    nctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1)
    npg = nctx.new_page(); npg.set_default_timeout(8000)
    nerr = []; npg.on('pageerror', lambda e: nerr.append(str(e)))
    npg.goto('http://127.0.0.1:8077/', wait_until='domcontentloaded')
    n0 = npg.evaluate("""() => ({intro: document.documentElement.classList.contains('intro'), inert: !!document.querySelector('#app').inert})""")
    check('390 normal: intro starts with app inert', n0['intro'] is True and n0['inert'] is True, n0)
    npg.wait_for_function("document.documentElement.classList.contains('intro') && document.getAnimations().some(a => a.playState === 'running')", timeout=4000)
    npg.screenshot(path=OUT + '/qa-390-intro-mid.png')
    npg.wait_for_function("!document.documentElement.classList.contains('intro')", timeout=6500)
    npg.wait_for_timeout(100)
    nfin = npg.evaluate("""() => ({intro: document.documentElement.classList.contains('intro'), inert: !!document.querySelector('#app').inert,
        good: document.querySelector('#goodVal').textContent, ttip: document.querySelector('#ttip').textContent, sw: document.documentElement.scrollWidth,
        ov: getComputedStyle(document.querySelector('#ov')).opacity})""")
    check('390 normal: intro settles to the same final state, no overflow', nfin['intro'] is False and nfin['inert'] is False and nfin['good'] == '95.2%' and nfin['ttip'] == '1月 · 71.8 AQI' and nfin['sw'] == 390 and float(nfin['ov']) == 1, nfin)
    check('390 normal: no page errors', not nerr, nerr)
    npg.screenshot(path=OUT + '/qa-390-intro-final.png')
    nctx.close()

    browser.close()
    print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
    for n, e in FAIL:
        print('  FAILED:', n, '—', e)
    sys.exit(1 if FAIL else 0)
