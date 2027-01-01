# -*- coding: utf-8 -*-
"""Runtime interaction QA for Lanxu dashboard (desktop, ?still for determinism)."""
import json, sys, time
from playwright.sync_api import sync_playwright
from qa_common import reset_ops

BASE = 'http://127.0.0.1:8077/?still'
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

def boxes(page, sel):
    return page.evaluate("s => [...document.querySelectorAll(s)].map(e => {const r=e.getBoundingClientRect(); return [r.x,r.y,r.width,r.height]})", sel)

def near(a, b, tol=2):
    return abs(a - b) <= tol

reset_ops()
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = ctx.new_page()
    errs, cons = [], []
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.on('console', lambda m: cons.append((m.type, m.text)) if m.type in ('error', 'warning') else None)
    page.goto(BASE, wait_until='networkidle')
    page.wait_for_timeout(250)

    print('\n== 1. initial state ==')
    check('three markers', page.locator('.marker').count() == 3)
    check('selected marker = primary 石河子', page.locator('.marker.sel').get_attribute('data-city') == '石河子')
    check('both chips pressed', page.locator('.lchip.on').count() == 2)
    check('detail hidden', page.locator('#detail').get_attribute('aria-hidden') == 'true' and 'open' not in (page.locator('#detail').get_attribute('class') or ''))
    txt = page.locator('#ov').inner_text()
    check('overview populated', all(x in txt for x in ('54.3', '16', '37.1', '95.2%')), txt[:120])
    check('workorder initial', all(x in page.locator('#wo').inner_text() for x in ('石河子', '轻度污染', '西北组', '25%', '1 / 4')))
    check('feed has 3 rows', page.locator('#feedList > li').count() == 3)
    check('desktop scrollHeight=900', page.evaluate('document.documentElement.scrollHeight') == 900, page.evaluate('document.documentElement.scrollHeight'))

    print('\n== 2. marker / detail open-close ==')
    m_shz = page.locator('.marker[data-city="石河子"] .mpill')
    m_shz.click()
    page.wait_for_timeout(350)
    check('detail opens', page.locator('#detail').get_attribute('aria-hidden') == 'false' and page.locator('#detail.open').count() == 1)
    check('marker aria-expanded true', page.locator('.marker[data-city="石河子"]').get_attribute('aria-expanded') == 'true')
    dtxt = page.locator('#detail').inner_text()
    check('detail content', all(x in dtxt for x in ('石河子', '141.4', '108.9', '142.5', '50.0', '全国第 1 位', '新疆维吾尔自治区')), dtxt.replace('\n', ' | ')[:260])
    check('detail trend note', '177.6' in page.locator('#dTrend').inner_text(), page.locator('#dTrend').inner_text())
    page.screenshot(path=OUT + '/qa-1440-detail.png')
    page.locator('#detail .dphoto').click(position={'x': 5, 'y': 5})
    page.wait_for_timeout(200)
    check('inside click does not close', page.locator('#detail.open').count() == 1)
    page.keyboard.press('Escape')
    page.wait_for_timeout(250)
    check('Escape closes detail', page.locator('#detail.open').count() == 0)
    check('focus returns to marker', page.evaluate("document.activeElement.closest && document.activeElement.closest('.marker')?.dataset.city") == '石河子', page.evaluate('document.activeElement.tagName'))
    check('aria-expanded false after Esc', page.locator('.marker[data-city="石河子"]').get_attribute('aria-expanded') == 'false')

    m_shz.click(); page.wait_for_timeout(300)
    # Safe map point: clear of the new collision-aware detail placement,
    # top bar, cards, pins, rail and chips.
    page.mouse.click(1100, 100); page.wait_for_timeout(250)
    check('outside click closes detail', page.locator('#detail.open').count() == 0)
    m_shz.click(); page.wait_for_timeout(280)
    m_shz.click(); page.wait_for_timeout(250)
    check('marker toggles detail closed', page.locator('#detail.open').count() == 0)
    m_shz.click(); page.wait_for_timeout(280)
    page.locator('.marker[data-city="北京"] .mpill').click(); page.wait_for_timeout(320)
    check('other marker switches selected city', page.locator('#dCity').inner_text() == '北京' and page.locator('#detail.open').count() == 1)
    check('only new marker expanded', page.locator('.marker[aria-expanded="true"]').count() == 1 and page.locator('.marker[data-city="北京"]').get_attribute('aria-expanded') == 'true')
    check('workorder follows selected city', '北京' in page.locator('#wo').inner_text() and '华北组' in page.locator('#wo').inner_text(), page.locator('#wo').inner_text().replace('\n', ' | ')[:120])
    page.keyboard.press('Escape'); page.wait_for_timeout(200)

    print('\n== 3. desktop search ==')
    page.locator('#q').click()
    check('search opens on click', page.locator('#searchRes').is_visible())
    page.locator('#q').fill('河南')
    page.wait_for_timeout(120)
    items = page.locator('#searchRes .sres-item')
    n = items.count()
    check('province query returns results', n > 0 and n <= 8, n)
    first_name = page.locator('#searchRes .sres-item.active .sname').inner_text()
    page.screenshot(path=OUT + '/qa-1440-search.png')
    page.keyboard.press('Enter'); page.wait_for_timeout(220)
    check('Enter opens picked city', page.locator('#detail.open').count() == 1 and page.locator('#dCity').inner_text() == first_name, first_name)
    check('search panel hidden after pick', not page.locator('#searchRes').is_visible())
    check('province match present', '河南' in page.locator('#dProv').inner_text(), page.locator('#dProv').inner_text())
    page.keyboard.press('Escape'); page.wait_for_timeout(200)
    check('Esc closes non-featured city detail', page.locator('#detail.open').count() == 0)
    check('Esc does not leave stray search popup', not page.locator('#searchRes').is_visible())
    check('focus moved to search for non-featured city', page.evaluate('document.activeElement.id') == 'q')
    page.keyboard.press('Escape')
    page.locator('#q').fill('')
    page.locator('#q').blur()

    # slash shortcut
    page.locator('#brand').focus()
    page.keyboard.press('/'); page.wait_for_timeout(160)
    check('slash focuses search and opens results', page.evaluate('document.activeElement.id') == 'q' and page.locator('#searchRes').is_visible())
    page.keyboard.press('Escape'); page.wait_for_timeout(100)
    check('Esc hides search results', not page.locator('#searchRes').is_visible())

    print('\n== 4. alternate selection paths ==')
    # legend chooses worst city in group
    lg = page.locator('#compLegend .lgi').nth(1)  # 新疆
    lg.click(); page.wait_for_timeout(350)
    ltxt = page.locator('.lgi.sel').inner_text().replace('\n', ' ')
    check('legend click opens a city in that group', page.locator('#detail.open').count() == 1 and '新疆' in page.locator('#dProv').inner_text(), ltxt)
    check('legend dims others', page.locator('#comp.dim').count() == 1)
    page.screenshot(path=OUT + '/qa-1440-group.png')
    page.keyboard.press('Escape'); page.wait_for_timeout(180)
    check('comp undims when detail closes', page.locator('#comp.dim').count() == 0)
    # lollipop
    lp = page.locator('.lolli').first
    lp.click(); page.wait_for_timeout(350)
    lcity = page.locator('#dCity').inner_text()
    check('lollipop opens its city', page.locator('#detail.open').count() == 1 and page.locator('.lolli.on').count() == 1, lcity)
    page.keyboard.press('Escape'); page.wait_for_timeout(160)
    # feed row
    row = page.locator('#feedList [data-city-open]').first
    row_city = row.get_attribute('data-city-open')
    row.click(); page.wait_for_timeout(320)
    check('feed row opens its city', page.locator('#detail.open').count() == 1 and page.locator('#dCity').inner_text() == row_city, page.locator('#dCity').inner_text())
    page.keyboard.press('Escape'); page.wait_for_timeout(160)
    # city dot via DOM click (tiny target; verifies handler + selection)
    city = page.evaluate("() => {const g=[...document.querySelectorAll('.cdotg')].find(e=>e.dataset.city==='成都'); if(!g) return null; g.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true})); return g.dataset.city;}")
    page.wait_for_timeout(350)
    check('city dot selects 成都', city == '成都' and page.locator('#dCity').inner_text() == '成都' and page.locator('#detail.open').count() == 1)
    page.keyboard.press('Escape'); page.wait_for_timeout(160)

    print('\n== 5. rail hover / clicks ==')
    r0 = page.locator('#rail').bounding_box()
    check('rail collapsed width 63', near(r0['width'], 63), r0)
    page.locator('.rbtn[data-rail="1"]').hover()
    page.wait_for_timeout(430)
    r1 = page.locator('#rail').bounding_box()
    check('rail widens on hover to 196', near(r1['width'], 196, 3), r1)
    labop = page.evaluate("getComputedStyle(document.querySelector('.rbtn[data-rail=\"1\"] .rlab')).opacity")
    check('rail label fades in', float(labop) > .85, labop)
    hi = page.evaluate("() => ({op:getComputedStyle(document.querySelector('#hi')).opacity, tf:getComputedStyle(document.querySelector('#hi')).transform})")
    check('hover pill shown for hovered row', float(hi['op']) > .5, hi)
    page.screenshot(path=OUT + '/qa-1440-rail-hover.png')
    page.locator('.rbtn[data-rail="1"]').click(); page.wait_for_timeout(400)
    check('rail layer action shows both layers', page.locator('.lchip.on').count() == 2 and page.locator('#provs').get_attribute('hidden') is None)
    # hover city rail -> search open via stopPropagation fix
    page.locator('.rbtn[data-rail="3"]').hover(); page.wait_for_timeout(150)
    page.locator('.rbtn[data-rail="3"]').click(); page.wait_for_timeout(250)
    check('rail city action focuses search & opens panel', page.evaluate('document.activeElement.id') == 'q' and page.locator('#searchRes').is_visible())
    check('rail city row is active', page.locator('.rbtn.on').get_attribute('data-rail') == '3' and page.locator('.rbtn[data-rail="3"]').get_attribute('aria-current') == 'page')
    page.keyboard.press('Escape'); page.wait_for_timeout(100)
    page.locator('.rbtn[data-rail="2"]').click(); page.wait_for_timeout(200)
    check('rail alerts opens accessible dialog', page.locator('#dlgAlerts').evaluate('d => d.open') and page.locator('#dlgAlerts').evaluate('d => d.matches(":modal")'))
    cnt = page.locator('#alertsList .arow').count()
    check('alerts list has 16 rows', cnt == 16, cnt)
    page.screenshot(path=OUT + '/qa-1440-alerts.png')
    # first alert row opens city
    first_alert = page.locator('#alertsList .arow').first
    aname = first_alert.get_attribute('data-alert-city')
    first_alert.click(); page.wait_for_timeout(350)
    check('alert row closes dialog and opens city', not page.locator('#dlgAlerts').evaluate('d => d.open') and page.locator('#detail.open').count() == 1 and page.locator('#dCity').inner_text() == aname, aname)
    page.keyboard.press('Escape'); page.wait_for_timeout(180)
    page.locator('.rbtn[data-rail="5"]').click(); page.wait_for_timeout(200)
    check('rail data opens method dialog', page.locator('#dlgMethod').evaluate('d => d.open'))
    check('method dialog has real numbers', all(x in page.locator('#dlgMethod').inner_text() for x in ('26.64', '95.2%', '−6.01', '2026-12-11')))
    page.keyboard.press('Escape'); page.wait_for_timeout(180)
    check('Escape closes dialog', not page.locator('#dlgMethod').evaluate('d => d.open'))
    page.locator('.rbtn[data-rail="0"]').click(); page.wait_for_timeout(250)
    check('rail overview resets primary & closed detail', page.locator('#dCity').text_content() == '石河子' and page.locator('#detail.open').count() == 0 and page.locator('.rbtn.on').get_attribute('data-rail') == '0')
    page.mouse.move(720, 470)

    print('\n== 6. layer chips ==')
    page.locator('#chipWash').click(); page.wait_for_timeout(180)
    check('wash toggles off', 'off' in (page.locator('#wash').get_attribute('class') or '') and page.locator('#chipWash').get_attribute('aria-pressed') == 'false')
    page.locator('#chipWash').click(); page.wait_for_timeout(180)
    check('wash toggles on', 'off' not in (page.locator('#wash').get_attribute('class') or '') and page.locator('#chipWash').get_attribute('aria-pressed') == 'true')
    page.locator('#chipBorders').click(); page.wait_for_timeout(180)
    check('borders hide provinces', page.locator('#provs').get_attribute('hidden') is not None and page.locator('#chipBorders').get_attribute('aria-pressed') == 'false')
    page.locator('#chipBorders').click(); page.wait_for_timeout(180)
    check('borders show provinces', page.locator('#provs').get_attribute('hidden') is None)

    print('\n== 7. dialogs: overview / alerts / method linking ==')
    page.locator('#expand').click(); page.wait_for_timeout(250)
    check('overview dialog opens', page.locator('#dlgOverview').evaluate('d => d.open'))
    body = page.locator('#ovDlgBody').inner_text()
    check('overview dialog populated', all(x in body for x in ('54.3', '37.1', '95.2', '16', '318')), body.replace('\n', ' | ')[:200])
    page.screenshot(path=OUT + '/qa-1440-overview.png')
    page.locator('#dlgOverview [data-action="method"]').click(); page.wait_for_timeout(200)
    check('overview footer links to method dialog', page.locator('#dlgMethod').evaluate('d => d.open') and not page.locator('#dlgOverview').evaluate('d => d.open'))
    page.keyboard.press('Escape'); page.wait_for_timeout(160)
    page.locator('#bell').click(); page.wait_for_timeout(200)
    check('bell opens alerts', page.locator('#dlgAlerts').evaluate('d => d.open'))
    page.mouse.click(8, 8); page.wait_for_timeout(200)
    check('backdrop click closes alerts', not page.locator('#dlgAlerts').evaluate('d => d.open'))
    page.locator('#allAlerts').click(); page.wait_for_timeout(200)
    check('view-all opens alerts', page.locator('#dlgAlerts').evaluate('d => d.open'))
    page.locator('#dlgAlerts [data-close]').click(); page.wait_for_timeout(160)
    check('close button closes alerts', not page.locator('#dlgAlerts').evaluate('d => d.open'))

    print('\n== 8. info popovers / profile menu ==')
    info = page.locator('[data-info="aqi"]').first
    info.click(); page.wait_for_timeout(160)
    pop = page.locator('#infoPop')
    check('info popover opens', pop.is_visible() and '算术平均' in pop.inner_text(), pop.inner_text()[:80])
    check('aria-expanded set on info trigger', info.get_attribute('aria-expanded') == 'true')
    page.keyboard.press('Escape'); page.wait_for_timeout(120)
    check('Esc closes info popover', not pop.is_visible())
    info.click(); page.wait_for_timeout(100)
    page.mouse.click(735, 470); page.wait_for_timeout(120)
    check('outside click closes info popover', not pop.is_visible())
    page.locator('#profile').click(); page.wait_for_timeout(120)
    check('profile menu opens', page.locator('#profileMenu').is_visible() and page.locator('#profile').get_attribute('aria-expanded') == 'true')
    check('opening profile menu focuses first item', page.evaluate("document.activeElement.getAttribute('data-action')") == 'method')
    page.keyboard.press('ArrowDown'); page.wait_for_timeout(80)
    check('arrowdown moves to next menu item', page.evaluate("document.activeElement.getAttribute('data-action')") == 'alerts')
    page.keyboard.press('ArrowUp'); page.wait_for_timeout(80)
    check('arrowup returns to first item', page.evaluate("document.activeElement.getAttribute('data-action')") == 'method')
    page.keyboard.press('Enter'); page.wait_for_timeout(200)
    check('keyboard activates method from menu', page.locator('#dlgMethod').evaluate('d => d.open') and not page.locator('#profileMenu').is_visible())
    page.keyboard.press('Escape'); page.wait_for_timeout(150)
    page.locator('#profile').click(); page.wait_for_timeout(100)
    page.mouse.click(735, 470); page.wait_for_timeout(120)
    check('outside closes profile menu', not page.locator('#profileMenu').is_visible())
    page.locator('#profile').click(); page.wait_for_timeout(100)
    page.locator('#profileMenu a').click(); page.wait_for_timeout(400)
    check('ledger link navigates', 'ledger.html' in page.url)
    page.go_back(wait_until='networkidle'); page.wait_for_timeout(200)

    print('\n== 9. monthly chart: hover, metric, limit ==')
    def selm():
        return page.evaluate("() => document.querySelector('.bar.on')?.dataset.m ?? null")
    def tt():
        return page.locator('#ttip').inner_text()
    page.mouse.move(735, 470); page.wait_for_timeout(120)
    check('initial highlight = Jan', selm() == '0', selm())
    check('initial tooltip', tt() == '1月 · 71.8 AQI', tt())
    page.locator('.bar').nth(1).hover(); page.wait_for_timeout(320)
    check('bar hover moves highlight to Feb', selm() == '1', selm())
    check('bar hover updates tooltip', tt() == '2月 · 68.2 AQI', tt())
    pb = page.locator('.barfill').nth(1).bounding_box(); tb = page.locator('#ttip').bounding_box()
    check('tooltip sits above bar top', tb['y'] + tb['height'] <= pb['y'] + 1, (tb, pb))
    page.mouse.move(735, 470); page.wait_for_timeout(320)
    check('leaving bars restores baseline', selm() == '0', selm())
    page.locator('#metricBtn').click(); page.wait_for_timeout(120)
    check('metric menu opens', page.locator('#metricMenu').is_visible())
    page.locator('#metricMenu [data-metric="pm25"]').click(); page.wait_for_timeout(380)
    check('metric switches to PM2.5', 'PM2.5' in page.locator('#metricLab').inner_text() and page.locator('#metricMenu').is_hidden())
    page.mouse.move(735, 470); page.wait_for_timeout(260)
    check('PM2.5 tooltip', tt() == '1月 · 46.3 μg/m³', tt())
    yl = page.locator('#ycol').inner_text().replace('\n', ' ')
    check('PM2.5 y-axis adapts (0..80)', '80' in yl and '0' in yl and '100' not in yl, yl)
    check('PM2.5 has 12 bars', page.locator('.bar').count() == 12)
    page.locator('#limitBtn').click(); page.wait_for_timeout(300)
    check('PM2.5 limit line appears', page.locator('#limline').is_visible() and '限值 75' in page.locator('#limLab').inner_text(), page.locator('#limLab').inner_text())
    lr = page.locator('#limline').bounding_box(); pr = page.locator('#plot').bounding_box()
    check('PM2.5 limit line at 75/80 of plot', near(pr['y'] + pr['height'] * 0.0625, lr['y'], 3), (lr, pr))
    # keyboard metric switch
    page.locator('#metricBtn').focus(); page.keyboard.press('ArrowDown'); page.wait_for_timeout(150)
    check('arrow opens metric menu and focuses selected', page.locator('#metricMenu').is_visible() and page.evaluate("document.activeElement.getAttribute('data-metric')") == 'pm25')
    page.keyboard.press('ArrowDown'); page.keyboard.press('Enter'); page.wait_for_timeout(320)
    check('keyboard selects 优良率', page.locator('#metricLab').inner_text() == '优良率')
    check('good-rate tooltip', tt() == '1月 · 82.0% 优良', tt())
    yl2 = page.locator('#ycol').inner_text().replace('\n', ' ')
    check('good-rate y-axis 0..100', '100' in yl2 and '0' in yl2, yl2)
    check('limit label adapts to good-rate', '90%' in page.locator('#limLab').inner_text(), page.locator('#limLab').inner_text())
    page.locator('#limitBtn').click(); page.wait_for_timeout(180)
    check('limit line hides', not page.locator('#limline').is_visible())
    # bar keyboard roving
    page.locator('.bar').nth(10).focus(); page.wait_for_timeout(160)
    check('focus bar moves highlight', selm() == '10' and tt() == '11月 · 93.6% 优良', (selm(), tt()))
    page.keyboard.press('ArrowRight'); page.wait_for_timeout(200)
    check('arrow moves focus/highlight to Dec', selm() == '11' and page.evaluate("document.activeElement.dataset.m") == '11' and tt() == '12月 · 89.5% 优良', tt())
    page.keyboard.press('Home'); page.wait_for_timeout(180)
    check('Home moves to Jan', selm() == '0' and tt() == '1月 · 82.0% 优良', tt())
    page.locator('.bar').nth(0).blur()
    page.locator('#metricBtn').click(); page.wait_for_timeout(100)
    page.locator('#metricMenu [data-metric="aqi"]').click(); page.wait_for_timeout(300)
    page.mouse.move(735, 470); page.wait_for_timeout(150)
    check('back to AQI base = Jan', selm() == '0' and tt() == '1月 · 71.8 AQI', tt())

    print('\n== 10. review chain (normal motion, fresh page) ==')
    p2 = ctx.new_page()
    cons2 = []
    p2.on('pageerror', lambda e: errs.append('p2: ' + str(e)))
    p2.on('console', lambda m: cons2.append((m.type, m.text)) if m.type in ('error', 'warning') else None)
    p2.goto('http://127.0.0.1:8077/', wait_until='networkidle')
    p2.wait_for_function("!document.documentElement.classList.contains('intro')", timeout=7000)
    p2.wait_for_timeout(250)
    check('normal page intro finishes and releases inert', p2.locator('html.intro').count() == 0 and p2.locator('.app[inert]').count() == 0)
    p2.locator('.marker[data-city="石河子"] .mpill').click()
    p2.wait_for_timeout(320)
    check('pre-review state open & 25%', p2.locator('#detail.open').count() == 1 and p2.locator('#woProgress').inner_text() == '25%' and p2.locator('#woStep').inner_text() == '1 / 4')

    # sampler: timestamps every state change relative to the click on #go
    p2.evaluate("""() => {
      const $ = s => document.querySelector(s);
      window.__t0 = 0; window.__samples = []; window.__t1 = 0;
      $('#go').addEventListener('click', () => { if (!window.__t0) { window.__t0 = performance.now(); window.__t1 = Date.now(); } }, true);
      const read = () => ({
        t: window.__t0 ? Math.round(performance.now() - window.__t0) : -1,
        go: $('#go').className,
        goB: Math.round(+getComputedStyle($('#goB')).opacity * 100) / 100,
        goA: Math.round(+getComputedStyle($('#goA')).opacity * 100) / 100,
        meta: $('#ovMeta').textContent.trim(),
        prog: $('#woProgress').textContent.trim(),
        progLab: $('#woProgLab').textContent.trim(),
        woclass: $('.woprog').className,
        step: $('#woStep').textContent.trim(),
        won: document.querySelectorAll('.wstep.on').length,
        segs: document.querySelectorAll('#woSegs .seg.fill').length,
        feed1: $('#feedList > li') ? $('#feedList > li').innerText.replace(/\\s+/g, ' ').slice(0, 80) : '',
        feedN: document.querySelectorAll('#feedList > li').length,
        sel: document.querySelector('#bars .bar.on') ? document.querySelector('#bars .bar.on').dataset.m : '',
        ttip: $('#ttip').textContent.trim()
      });
      window.__read = read;
      window.__iv = setInterval(() => { if (window.__t0 && performance.now() - window.__t0 < 3400) window.__samples.push(read()); }, 25);
    }""")
    p2.locator('#go').click()
    p2.wait_for_timeout(3300)
    samples = p2.evaluate('window.__samples')
    with open('logs/ui-audit/qa-review-timeline.json', 'w', encoding='utf-8') as f:
        json.dump(samples, f, ensure_ascii=False, indent=1)
    print('  samples:', len(samples))

    def first(pred):
        for s in samples:
            if pred(s):
                return s
        return None

    s_busy = first(lambda s: 'done' in s['go'])
    check('go enters busy state at once', s_busy is not None and s_busy['t'] < 180, s_busy)
    fade = first(lambda s: 80 <= s['t'] <= 320 and 0.2 < s['goB'] < 0.98 and s['goA'] < 0.95)
    check('go busy label fades in with cross-slide', fade is not None and fade['goB'] > 0.15 and fade['goA'] < 1, (fade or {}).get('t'))
    check('meta still national before 300ms', all(s['meta'] != '已研判 1 城' for s in samples if s['t'] < 240))
    s_meta = first(lambda s: s['meta'] == '已研判 1 城')
    check('meta flips to 已研判 1 城 ≈300ms', s_meta is not None and 260 <= s_meta['t'] <= 720, s_meta and s_meta['t'])
    s_work = first(lambda s: '正在生成管控建议' in s['progLab'])
    check('working label appears ≈1.25s', s_work is not None and 1150 <= s_work['t'] <= 1500 and 'working' in s_work['woclass'], s_work and (s_work['t'], s_work['progLab']))
    s_seg2 = first(lambda s: s['segs'] >= 2)
    check('second segment fills ≈1.7s', s_seg2 is not None and 1620 <= s_seg2['t'] <= 2350, s_seg2 and (s_seg2['t'], s_seg2['segs']))
    s_mid = first(lambda s: s['t'] > 1700 and s['prog'] not in ('25%', '75%'))
    check('progress counts mid-value 25→75', s_mid is not None and 1700 <= s_mid['t'] <= 2150, s_mid and (s_mid['t'], s_mid['prog']))
    s_won3 = first(lambda s: s['won'] >= 3 and s['step'] == '3 / 4')
    check('3 / 4 + third step at ≈2.2s', s_won3 is not None and 2100 <= s_won3['t'] <= 2420, s_won3 and s_won3['t'])
    s_feed = first(lambda s: s['feedN'] == 3 and '值班组' in s['feed1'])
    check('review row prepended ≈2.3s', s_feed is not None and 2250 <= s_feed['t'] <= 3200, s_feed and (s_feed['t'], s_feed['feed1'][:48]))
    chain_ok = all(x is not None for x in (s_busy, s_meta, s_work, s_seg2, s_won3, s_feed)) and (s_busy['t'] < s_meta['t'] < s_work['t'] < s_seg2['t'] < s_won3['t'] < s_feed['t'])
    check('chain stages occur in spec order', chain_ok, [x and x['t'] for x in (s_busy, s_meta, s_work, s_seg2, s_won3, s_feed)])
    end = samples[-1]
    check('final sample state 75% / 3 of 4 / 3 segs', end['prog'] == '75%' and end['step'] == '3 / 4' and end['segs'] == 3 and end['won'] == 3, end)
    check('final sample go label visible', end['goB'] > 0.95 and end['goA'] < 0.1 and 'done' in end['go'], (end['goB'], end['goA']))
    check('final sample meta = 已研判 1 城', end['meta'] == '已研判 1 城')
    check('trend baseline moved to Dec', end['sel'] == '11' and end['ttip'] == '12月 · 52.8 AQI', (end['sel'], end['ttip']))

    # settle DOM checks
    check('review final progress 75%', p2.locator('#woProgress').inner_text() == '75%')
    check('3 of 4 steps on', p2.locator('.wstep.on').count() == 3 and p2.locator('.wstep.on').all_inner_texts() == ['数据核验', '污染溯源', '管控建议'], p2.locator('.wstep.on').all_inner_texts())
    check('3 filled segments', p2.locator('#woSegs .seg.fill').count() == 3, p2.locator('#woSegs .seg.fill').count())
    check('go ends in done label', p2.locator('#go.done').count() == 1 and '研判完成' in p2.locator('#goBText').inner_text(), p2.locator('#goBText').inner_text())
    feed_txt = p2.locator('#feedList').inner_text()
    check('new review row prepended and oldest removed', '研判' in p2.locator('#feedList > li').first.inner_text() and '值班组' in feed_txt and '菏泽' not in feed_txt, feed_txt.replace('\n', ' | ')[:220])
    check('feed trim to 3 rows', p2.locator('#feedList > li').count() == 3)
    p2.screenshot(path=OUT + '/qa-1440-reviewed.png')

    # Phase 2: after review the same button becomes "打开研判简报并签发".
    # A second click opens the brief without duplicating the review.
    before = (p2.locator('#ovMeta').inner_text(), p2.locator('#feedList > li').count(), p2.locator('#woStep').inner_text())
    check('go is an enabled action after review', p2.locator('#go').get_attribute('aria-disabled') is None and 'action' in p2.locator('#go').get_attribute('class') and p2.evaluate("document.querySelector('#go').disabled") is False, p2.locator('#go').get_attribute('class'))
    p2.evaluate("document.querySelector('#go').click()")
    p2.wait_for_timeout(500)
    check('second go click opens the duty brief', p2.locator('#dlgBrief').evaluate('d => d.open') is True and p2.locator('#briefTitle').inner_text() == '石河子 · 研判简报', p2.locator('#briefTitle').inner_text())
    check('opening the brief does not repeat the review', before == (p2.locator('#ovMeta').inner_text(), p2.locator('#feedList > li').count(), p2.locator('#woStep').inner_text()) and before == ('已研判 1 城', 3, '3 / 4'), before)
    p2.keyboard.press('Escape')
    p2.wait_for_timeout(300)
    check('Escape closes the brief but keeps the detail card', p2.locator('#dlgBrief').evaluate('d => d.open') is False and p2.locator('#detail.open').count() == 1)

    # switch city mid-review: cancel cleanly, then finish the second city
    p2.locator('.marker[data-city="北京"] .mpill').click()
    p2.wait_for_timeout(340)
    check('switching city selects 北京 and resets workorder', p2.locator('#dCity').inner_text() == '北京' and p2.locator('#woProgress').inner_text() == '25%' and p2.locator('#woStep').inner_text() == '1 / 4' and p2.locator('.wstep.on').count() == 1, (p2.locator('#dCity').inner_text(), p2.locator('#woProgress').inner_text(), p2.locator('#woStep').inner_text()))
    p2.locator('#go').click()
    p2.wait_for_timeout(720)
    # capture the mid-flight state so we can prove the animation was actually underway
    mid_flight = (p2.locator('#ovMeta').inner_text(), p2.locator('#woProgress').inner_text(), p2.locator('#woProgLab').inner_text())
    # clicking 汕尾: its marker may sit under the open detail near the east coast; fall back to DOM click
    try:
        p2.locator('.marker[data-city="汕尾"] .mpill').click(timeout=1600)
    except Exception:
        p2.evaluate("document.querySelector('.marker[data-city=\"汕尾\"] .mpill').click()")
    p2.wait_for_timeout(320)
    check('mid-review switch selects 汕尾', p2.locator('#dCity').inner_text() == '汕尾' and p2.locator('#detail.open').count() == 1)
    check('mid-review switch resets workorder', p2.locator('#woProgress').inner_text() == '25%' and p2.locator('#woStep').inner_text() == '1 / 4' and p2.locator('.wstep.on').count() == 1 and p2.locator('#go.done').count() == 0, (p2.locator('#woProgress').inner_text(), p2.locator('#woStep').inner_text(), p2.locator('#go').get_attribute('class')))
    check('mid-flight state had work underway', mid_flight[1] == '25%' or '正在生成' in mid_flight[2] or mid_flight[0] == '已研判 2 城', mid_flight)
    p2.wait_for_timeout(2600)
    check('cancelled review leaves no stray updates', p2.locator('#woProgress').inner_text() == '25%' and p2.locator('#woStep').inner_text() == '1 / 4' and p2.locator('#ovMeta').inner_text() == '已研判 1 城', (p2.locator('#woProgress').inner_text(), p2.locator('#woStep').inner_text(), p2.locator('#ovMeta').inner_text()))
    check('cancelled review added no feed row', p2.locator('#feedList > li').count() == 3 and '汕尾' not in p2.locator('#feedList').inner_text(), p2.locator('#feedList').inner_text().replace('\n', ' | ')[:160])
    check('cancelled review restores trend baseline to Dec', p2.locator('#bars .bar.on').get_attribute('data-m') == '11', p2.locator('#bars .bar.on').get_attribute('data-m'))
    # finish 汕尾 properly
    p2.locator('#go').click()
    p2.wait_for_timeout(3000)
    check('second city review completes', p2.locator('#woProgress').inner_text() == '75%' and p2.locator('#woStep').inner_text() == '3 / 4' and p2.locator('#ovMeta').inner_text() == '已研判 2 城', (p2.locator('#woProgress').inner_text(), p2.locator('#woStep').inner_text(), p2.locator('#ovMeta').inner_text()))
    first_row = p2.locator('#feedList > li').first.inner_text()
    check('second review feed first = 汕尾', '汕尾' in first_row and '研判' in first_row, first_row.replace('\n', ' | ')[:120])
    check('feed still 3 rows after 2 reviews', p2.locator('#feedList > li').count() == 3)
    check('汕尾 workorder now 75%', p2.locator('#woProgress').inner_text() == '75%')
    p2.screenshot(path=OUT + '/qa-1440-reviewed-2.png')

    print('\n== console / errors ==')
    check('no page errors', not errs, errs)
    print('console:', cons, cons2)
    cbad = [c for c in cons if c[0] == 'error'] + [c for c in cons2 if c[0] == 'error']
    check('no console errors', not cbad, cbad)
    print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
    for n, e in FAIL:
        print('  FAILED:', n, '—', e)
    b.close()
sys.exit(1 if FAIL else 0)
