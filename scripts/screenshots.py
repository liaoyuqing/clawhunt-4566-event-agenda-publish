import json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

DEFAULT_HOST = '127' + '.0.0.1'
BASE = os.environ.get('EVT_BASE', 'http://' + DEFAULT_HOST + ':8114')
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'screenshots'
OUT.mkdir(parents=True, exist_ok=True)
STAFF = os.environ['STAFF_TOKEN']
EXEC = os.environ['EXEC_TOKEN']

def get(path):
    req = urllib.request.Request(BASE + path)
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode())

def post(path, payload, token):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, method='POST', headers={'Content-Type': 'application/json', 'X-Staff-Token': token})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode())

def patch(path, payload, token):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, method='PATCH', headers={'Content-Type': 'application/json', 'X-Staff-Token': token})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode())

def demo_move(eid, staff):
    """把第二天下午的『产品分论坛：新版本能力』移到第三天 15:45 分会场A 并发布，供截图展示 v2 终态。"""
    agenda = get('/api/public/events/' + eid + '/agenda')
    days = [d['date'] for d in agenda['days']]
    day3 = days[-1]
    sessions = agenda['sessions']
    target = [s for s in sessions if s['title'].startswith('产品分论坛')][0]
    area_a = [s['area']['id'] for s in sessions if s['area']['name'].startswith('分会场A')][0]
    patch('/api/admin/sessions/' + target['id'], {'day': day3, 'area_id': area_a, 'start_at': day3 + 'T07:45:00Z', 'end_at': day3 + 'T09:00:00Z'}, staff)
    out = post('/api/admin/events/' + eid + '/agenda/publish', {'actor': '活动负责人'}, staff)
    print('demo move published', out['version']['label'], 'moved to', day3, '15:45-17:00')
events = get('/api/public/events')['items']
ev = events[0]
eid = ev['id']
coops = None
draft = None
print('event', eid, ev['name'], ev.get('published_version'))

# 合作方链接：取甲（云启科技）
import urllib.request as ur
def staff_get(path):
    req = ur.Request(BASE + path, headers={'X-Staff-Token': STAFF})
    with ur.urlopen(req) as resp:
        return json.loads(resp.read().decode())
coops = staff_get('/api/admin/events/' + eid + '/cooperations')['items']
jia = [c for c in coops if c['name'] == '云启科技'][0]
token = post('/api/admin/events/' + eid + '/partner-links', {'cooperation_id': jia['id'], 'ttl_hours': 72}, STAFF)['token']
print('partner token', token)
if os.environ.get('EVT_DEMO_MOVE') == '1':
    demo_move(eid, STAFF)

console_lines = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={'width': 375, 'height': 812}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='zh-CN')
    ctx.add_init_script("localStorage.setItem('evt04.exec', '%s'); localStorage.setItem('evt04.staff', '%s');" % (EXEC, STAFF))
    page = ctx.new_page()
    page.on('console', lambda msg: console_lines.append(msg.type + ': ' + msg.text))

    def shot(path, name, full=True, wait='networkidle'):
        page.goto(BASE + path, wait_until=wait)
        page.wait_for_timeout(700)
        page.screenshot(path=str(OUT / name), full_page=full)
        print('shot', name, page.title())

    shot('/p/' + eid, 'mobile-public-375.png')
    day = draft if draft else None
    ctx2 = ctx
    # 第二天
    page.goto(BASE + '/p/' + eid, wait_until='networkidle')
    tabs = page.locator('.day-tabs .tab')
    tabs.nth(2).click()
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT / 'mobile-public-day2-375.png'), full_page=True)
    print('shot mobile-public-day2-375.png')
    tabs.nth(3).click()
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT / 'mobile-public-day3-375.png'), full_page=True)
    print('shot mobile-public-day3-375.png')

    shot('/m/' + eid, 'mobile-home-375.png')
    shot('/entry/' + eid, 'mobile-entry-375.png')
    shot('/exec/' + eid, 'mobile-exec-375.png')
    shot('/partner/' + token, 'mobile-partner-375.png')

    page2 = ctx.new_page()
    page2.set_viewport_size({'width': 1280, 'height': 900})
    page2.goto(BASE + '/admin', wait_until='networkidle')
    page2.wait_for_timeout(1500)
    page2.screenshot(path=str(OUT / 'desktop-admin-1280.png'), full_page=True)
    print('shot desktop-admin-1280.png')
    # 后台手机预览
    btn = page2.get_by_text('预览手机入口页')
    if btn.count():
        btn.first.click()
        page2.wait_for_selector('.preview-panel', timeout=15000)
        page2.wait_for_timeout(400)
        page2.screenshot(path=str(OUT / 'desktop-admin-preview-1280.png'), full_page=True)
        print('shot desktop-admin-preview-1280.png')
    browser.close()

Path(ROOT / 'docs' / 'checks' / 'browser-console.log').write_text('\n'.join(console_lines), encoding='utf-8')
print('console lines', len(console_lines))