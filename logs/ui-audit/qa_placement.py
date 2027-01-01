# -*- coding: utf-8 -*-
"""Collision-aware detail placement audit (desktop): no overlap with chrome,
cards, chips, rail or the other pins; stays inside the viewport."""
import sys
from playwright.sync_api import sync_playwright
from qa_common import reset_ops

OUT = 'logs/ui-audit'
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'
PASS = 0; FAIL = []


def check(name, cond, extra=''):
    global PASS
    if cond:
        PASS += 1; print('  ok  ' + name)
    else:
        FAIL.append(name); print('  FAIL ' + name + (' — ' + str(extra) if extra != '' else ''))


MEASURE = """(city) => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const R = e => { const r = e.getBoundingClientRect(); return {l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height}; };
  const d = R(q('#detail'));
  const overlaps = [];
  qa('.brandgroup,.usergroup,.search,#bell,#profile,.card,.chips,.rail,.zoomctl').forEach(e => {
    const r = R(e); const ox = Math.max(0, Math.min(d.r, r.r) - Math.max(d.l, r.l));
    const oy = Math.max(0, Math.min(d.b, r.b) - Math.max(d.t, r.t));
    if (ox * oy > 1) overlaps.push([e.className || e.id, Math.round(ox * oy), [Math.round(r.l), Math.round(r.t), Math.round(r.w), Math.round(r.h)]]);
  });
  qa('.marker').forEach(m => {
    if (m.dataset.city === city) return;
    for (const part of m.querySelectorAll('.mpill,.mcore')) {
      const r = R(part); const ox = Math.max(0, Math.min(d.r, r.r) - Math.max(d.l, r.l));
      const oy = Math.max(0, Math.min(d.b, r.b) - Math.max(d.t, r.t));
      if (ox * oy > 1) overlaps.push(['other-pin:' + m.dataset.city, Math.round(ox * oy), [Math.round(r.l), Math.round(r.t), Math.round(r.w), Math.round(r.h)]]);
    }
  });
  const text = q('#detail').innerText.replace(/\\s+/g, ' ');
  return {city, detail: [Math.round(d.l), Math.round(d.t), Math.round(d.w), Math.round(d.h)], overlaps, text: text.slice(0, 80), open: q('#detail').classList.contains('open')};
}"""

reset_ops()
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=CHROME, headless=True)
    p = b.new_page(viewport={'width': 1440, 'height': 900})
    p.goto('http://127.0.0.1:8077/?still', wait_until='networkidle'); p.wait_for_timeout(350)
    for i, city in enumerate(['石河子', '北京', '汕尾']):
        p.locator(f'.marker[data-city="{city}"] .mpill').click(); p.wait_for_timeout(330)
        m = p.evaluate(MEASURE, city)
        print(' ', city, '->', m['detail'], 'overlaps:', m['overlaps'])
        check(f'{city}: detail open for the clicked pin', m['open'] and city in m['text'])
        check(f'{city}: detail inside the 1440×900 viewport', m['detail'][0] >= 11 and m['detail'][1] >= 11 and m['detail'][0] + m['detail'][2] <= 1429 and m['detail'][1] + m['detail'][3] <= 889, m['detail'])
        check(f'{city}: detail covers no chrome, card, chip, rail or other pin', len(m['overlaps']) == 0, m['overlaps'])
        if i == 0:
            check('石河子: detail leaves the search field clear', m['detail'][1] >= 76, m['detail'])
            check('石河子: detail no longer covers the other-city pins', len(m['overlaps']) == 0, m['overlaps'])
        p.screenshot(path=OUT + f'/qa-1440-detail-{ {"石河子":"shihezi","北京":"beijing","汕尾":"shanwei"}[city] }-placement.png')
    # resize: placement is recomputed
    p.set_viewport_size({'width': 1280, 'height': 800}); p.wait_for_timeout(300)
    m = p.evaluate(MEASURE, '汕尾')
    check('1280×800: resized detail still clear and inside viewport', m['open'] and len(m['overlaps']) == 0 and m['detail'][0] >= 11 and m['detail'][1] >= 11 and m['detail'][0] + m['detail'][2] <= 1269 and m['detail'][1] + m['detail'][3] <= 789, m['detail'])
    p.screenshot(path=OUT + '/qa-1280-detail-placement.png')
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    check('Escape still closes after resize', p.locator('#detail.open').count() == 0)
    b.close()

print('\nRESULT: %d passed, %d failed' % (PASS, len(FAIL)))
sys.exit(1 if FAIL else 0)
