# -*- coding: utf-8 -*-
"""Final visual captures + local-only / asset-load audit for Lanxu."""
import shutil
import sys
from urllib.parse import urlparse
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


reset_ops()
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    p = ctx.new_page(); p.set_default_timeout(8000)
    reqs = []; bad = []; errs = []
    p.on('request', lambda r: reqs.append(r.url))
    p.on('response', lambda r: bad.append((r.status, r.url)) if r.status >= 400 else None)
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); p.wait_for_timeout(450)
    check('1440: no failed responses', not bad, bad)
    ext = [u for u in reqs if urlparse(u).hostname not in ('127.0.0.1', 'localhost')]
    check('1440: every request is local (fully self-contained)', not ext, ext)
    assets = p.evaluate("""() => ({
        plate: {src: document.querySelector('#plate').currentSrc, w: document.querySelector('#plate').naturalWidth, h: document.querySelector('#plate').naturalHeight},
        dplate: {src: document.querySelector('#dplate').currentSrc, w: document.querySelector('#dplate').naturalWidth},
        fonts: [...document.fonts].map(f => [f.family, f.weight, f.status]),
        inter: document.fonts.check('500 14px Inter'), noto: document.fonts.check('500 14px "Noto Sans SC"'),
        links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'))})""")
    print('  asset audit:', {k: assets[k] for k in ('plate', 'dplate', 'inter', 'noto', 'links')})
    check('map plate loaded at high resolution', assets['plate']['w'] >= 1440 and assets['plate']['h'] >= 900, assets['plate'])
    check('detail plate preloaded from local asset', assets['dplate']['w'] >= 1440)
    check('Inter + Noto Sans SC loaded', assets['inter'] and assets['noto'])
    check('no page errors', not errs, errs)
    p.screenshot(path=OUT + '/qa-1440-final.png')
    check('desktop still is exactly viewport, no page scroll', p.evaluate("document.documentElement.scrollHeight === 900 && document.documentElement.scrollWidth === 1440"))
    # detail
    p.locator('.marker[data-city="石河子"] .mpill').click(); p.wait_for_timeout(340)
    p.screenshot(path=OUT + '/qa-1440-detail-final.png')
    # review end state (still = instant)
    p.locator('#go').click(); p.wait_for_timeout(300)
    p.screenshot(path=OUT + '/qa-1440-reviewed-final.png')
    p.locator('#dClose').click(); p.wait_for_timeout(250)
    # alerts modal
    p.locator('#bell').click(); p.wait_for_timeout(300)
    p.screenshot(path=OUT + '/qa-1440-alerts-final.png')
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    # overview dialog
    p.locator('#expand').click(); p.wait_for_timeout(320)
    p.screenshot(path=OUT + '/qa-1440-overview-final.png')
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    # method dialog via profile menu
    p.locator('#profile').click(); p.wait_for_timeout(160)
    p.locator('#profileMenu [data-action="method"]').click(); p.wait_for_timeout(320)
    p.screenshot(path=OUT + '/qa-1440-method-final.png')
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    # rail hover state
    p.locator('.rail .rbtn[data-rail="1"]').hover(); p.wait_for_timeout(500)
    p.screenshot(path=OUT + '/qa-1440-rail-hover-final.png')
    # external ledger link availability
    for href in assets['links']:
        if href and not href.startswith('#'):
            u = 'http://127.0.0.1:8077/' + href.replace('../', '')
            r = p.request.get(u)
            check('link responds 200: ' + href, r.status == 200, r.status)
    ctx.close()

    # mobile full capture
    mctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    mp = mctx.new_page(); mp.set_default_timeout(8000)
    merrs = []; mbad = []
    mp.on('pageerror', lambda e: merrs.append(str(e)))
    mp.on('response', lambda r: mbad.append((r.status, r.url)) if r.status >= 400 else None)
    mp.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); mp.wait_for_timeout(350)
    mp.screenshot(path=OUT + '/qa-390-final.png')
    mp.screenshot(path=OUT + '/qa-390-final-full.png', full_page=True)
    check('390: no failed responses / page errors', not mbad and not merrs, (mbad[:2], merrs[:2]))
    mp.locator('.marker[data-city="石河子"] .mpill').click(); mp.wait_for_timeout(340)
    mp.screenshot(path=OUT + '/qa-390-detail-final.png')
    mctx.close()

    # tablet capture
    tctx = b.new_context(viewport={'width': 768, 'height': 1024}, device_scale_factor=1)
    tp = tctx.new_page(); tp.set_default_timeout(8000)
    tp.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); tp.wait_for_timeout(350)
    tp.screenshot(path=OUT + '/qa-768-final.png')
    tp.screenshot(path=OUT + '/qa-768-final-full.png', full_page=True)
    tp.locator('.marker[data-city="石河子"] .mpill').click(); tp.wait_for_timeout(340)
    tp.screenshot(path=OUT + '/qa-768-detail-final.png')
    tctx.close()
    b.close()

    # publish final images into docs/
    pairs = [
        ('qa-1440-final.png', 'docs/lanxu-desktop.png'),
        ('qa-1440-detail-final.png', 'docs/lanxu-detail.png'),
        ('qa-1440-reviewed-final.png', 'docs/lanxu-reviewed.png'),
        ('qa-1440-alerts-final.png', 'docs/lanxu-alerts.png'),
        ('qa-1440-overview-final.png', 'docs/lanxu-overview.png'),
        ('qa-1440-method-final.png', 'docs/lanxu-method.png'),
        ('qa-1440-rail-hover-final.png', 'docs/lanxu-rail-hover.png'),
        ('qa-390-final.png', 'docs/lanxu-mobile.png'),
        ('qa-390-final-full.png', 'docs/lanxu-mobile-full.png'),
        ('qa-390-detail-final.png', 'docs/lanxu-mobile-detail.png'),
    ]
    for a, d in pairs:
        shutil.copyfile(OUT + '/' + a, d)
        print('  copied', a, '->', d)

    print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
    for n, e in FAIL:
        print('  FAILED:', n, '—', e)
    sys.exit(1 if FAIL else 0)
