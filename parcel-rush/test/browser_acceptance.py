"""Live Chromium acceptance test. Start Parcel Rush first, then run this file."""
import os
import re
import subprocess
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

URL = os.getenv('PARCEL_TEST_URL', 'http://127.0.0.1:4300/')


def start_tutorial(page):
    page.goto(URL)
    expect(page.locator('#operator-name')).to_have_text('Guest Operator')
    page.locator('#learn').click()
    expect(page.locator('#scene')).to_have_attribute('data-state', 'playing')
    expect(page.locator('#coach-title')).to_have_text('Scan this parcel')
    expect(page.locator('#time')).to_have_text('∞')


def touch_drag(page, source, target):
    session = page.context.new_cdp_session(page)
    a, b = source.bounding_box(), target.bounding_box()
    assert a and b, 'a visible parcel and lane are required'
    ax, ay = a['x'] + a['width'] / 2, a['y'] + a['height'] / 2
    bx, by = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
    def touch(kind, x, y):
        session.send('Input.dispatchTouchEvent', {
            'type': kind, 'touchPoints': [] if kind == 'touchEnd' else [{'x': x, 'y': y}],
        })
    touch('touchStart', ax, ay)
    for i in range(1, 11):
        touch('touchMove', ax + (bx - ax) * i / 10, ay + (by - ay) * i / 10)
    touch('touchEnd', bx, by)
    session.detach()


def desktop(browser):
    page = browser.new_page(viewport={'width': 1440, 'height': 940})
    errors = []
    page.on('pageerror', lambda failure: errors.append(str(failure)))
    start_tutorial(page)
    first = page.locator('[data-parcel-id="1"]')
    first.click()
    tracking = page.locator('#tracking').text_content()
    page.keyboard.press('Space')
    expect(page.locator('#route')).to_have_text('Metro Manila')
    expect(page.locator('[data-lane="1"]')).to_have_class(re.compile('coach-target'))
    page.keyboard.press('2')
    expect(page.locator('#coach-text')).to_contain_text('No penalty')
    expect(page.locator('#sorted')).to_have_text('0 / 3')
    page.keyboard.press('p')
    expect(page.locator('#scene')).to_have_attribute('data-state', 'paused')
    page.keyboard.press('p')
    expect(page.locator('#scene')).to_have_attribute('data-state', 'playing')
    page.keyboard.press('1')
    expect(page.locator('#sorted')).to_have_text('1 / 3')
    expect(page.locator('#game-effects .score-pop').last).to_have_text('+100')
    second = page.locator('[data-parcel-id="2"]')
    second.click()
    page.locator('#scan').click()
    expect(page.locator('#handle')).to_be_visible()
    expect(page.locator('#coach-title')).to_have_text('The barcode won’t scan')
    page.locator('#coach-action').click()
    expect(page.locator('#handle')).to_be_hidden()
    second.drag_to(page.locator('[data-lane="8"]'))
    expect(page.locator('#sorted')).to_have_text('2 / 3')
    page.locator('[data-parcel-id="3"]').click()
    page.locator('#scan').click()
    expect(page.locator('#route')).to_have_text(re.compile('Luzon'))
    page.locator('[data-lane="2"]').click()
    expect(page.locator('#scene')).to_have_attribute('data-state', 'completed')
    expect(page.locator('#launch-title')).to_have_text('Training complete!')
    expect(page.locator('#mode')).to_have_value('career')
    expect(page.locator('#shift-report')).to_be_visible()
    page.reload()
    expect(page.locator('#sorted')).to_have_text('3 / 3')
    page.locator('[data-panel="orders"]').click()
    expect(page.locator('#drawer-content')).to_contain_text(tracking)
    order = page.locator(f'[data-tracking="{tracking}"]')
    page.locator('#orders-form [name="q"]').fill(tracking)
    page.locator('#orders-form').get_by_role('button', name='Search').click()
    expect(page.locator('[data-tracking]')).to_have_count(1)
    for name in ('Load', 'Dispatch', 'Mark delivered'):
        order.get_by_role('button', name=name, exact=True).click()
    expect(order).to_contain_text('Delivered ·')
    order.get_by_text('Tracking history', exact=True).click()
    expect(order.locator('.order-history li')).to_have_count(9)
    page.get_by_role('button', name='Close panel').click()
    page.locator('[data-panel="upgrades"]').click()
    scanner = page.locator('.panel-card').filter(has_text='Rapid scanner')
    expect(scanner).to_contain_text('Tier 0 of 3')
    scanner.get_by_role('button', name=re.compile('Buy')).click()
    expect(scanner).to_contain_text('Tier 1 of 3')
    page.get_by_role('button', name='Close panel').click()
    page.locator('.operator').click()
    name = f'QA-{uuid4().hex[:10]}'
    password = uuid4().hex
    register = page.locator('#register-form')
    register.get_by_label('Username').fill(name)
    register.get_by_label('Email').fill(f'{name}@example.test')
    register.get_by_label('Password').fill(password)
    register.get_by_role('button', name='Register', exact=True).click()
    expect(page.locator('#recovery-code')).to_be_visible()
    page.get_by_role('button', name='I saved my code').click()
    page.once('dialog', lambda prompt: prompt.accept())
    page.get_by_role('button', name='Sign out').click()
    expect(page.locator('#operator-name')).to_have_text('Guest Operator')
    page.locator('[data-account="login"]').click()
    login = page.locator('#login-form')
    login.get_by_label('Username').fill(name)
    login.get_by_label('Password').fill(password)
    login.get_by_role('button', name='Sign in', exact=True).click()
    expect(page.locator('#operator-name')).to_have_text(name)
    page.get_by_role('button', name='Close panel').click()
    expect(page.locator('#sorted')).to_have_text('3 / 3')
    page.locator('[data-panel="orders"]').click()
    expect(order).to_contain_text('Delivered ·')
    assert not errors, errors
    page.close()
    print('Desktop: tutorial, scan, pause/resume, keyboard, mouse drag, lane click, report, reload, dispatch, upgrade and guest-to-account persistence passed.')


def mobile(browser):
    page = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2, reduced_motion='reduce')
    errors = []
    page.on('pageerror', lambda failure: errors.append(str(failure)))
    start_tutorial(page)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    first = page.locator('[data-parcel-id="1"]')
    first.tap()
    page.locator('#coach-action').tap()
    expect(page.locator('#route')).to_have_text('Metro Manila')
    page.locator('#tracks').scroll_into_view_if_needed()
    home_lane = page.locator('[data-lane="1"]')
    touch_drag(page, first, home_lane)
    expect(page.locator('#sorted')).to_have_text('1 / 3')
    expect(page.locator('.parcel-flight')).to_have_count(0)
    page.locator('[data-parcel-id="2"]').tap()
    page.locator('#scan').tap()
    expect(page.locator('#handle')).to_be_visible()
    page.locator('#handle').tap()
    page.locator('[data-lane="8"]').tap()
    expect(page.locator('#sorted')).to_have_text('2 / 3')
    assert not errors, errors
    page.close()
    print('390px simulated touch: no overflow, tap, scan, touch drag, manual inspection and lane tap passed.')


def admin(browser, db):
    page = browser.new_page(viewport={'width': 1440, 'height': 960})
    page.set_default_timeout(5000)
    page.goto(URL)
    page.locator('.operator').click()
    name = f'AdminQA-{uuid4().hex[:10]}'
    register = page.locator('#register-form')
    register.get_by_label('Username').fill(name)
    register.get_by_label('Email').fill(f'{name}@example.test')
    register.get_by_label('Password').fill(uuid4().hex)
    register.get_by_role('button', name='Register', exact=True).click()
    expect(page.locator('#recovery-code')).to_be_visible()
    subprocess.run(['node', 'scripts/db.mjs', 'promote', name], check=True, env={**os.environ, 'PARCEL_DB': db}, capture_output=True)
    page.reload()
    page.locator('[data-panel="admin"]').click()
    levels = page.locator('#admin-level-form')
    levels.locator('[name="objective"]').fill('QA first dispatch')
    levels.get_by_role('button', name='Save level').click()
    expect(page.locator('#drawer-content')).to_contain_text('level 1')
    goals = page.locator('#admin-goal-form')
    goals.locator('[name="target"]').fill('99')
    goals.get_by_role('button', name='Save goal').click()
    expect(page.locator('#drawer-content')).to_contain_text('goal daily-sort')
    event = page.locator('#admin-event-form')
    event.locator('[name="name"]').select_option('Flash Sale')
    event.get_by_role('button', name='Save event').click()
    expect(page.locator('#drawer-content')).to_contain_text('event')
    page.reload()
    page.locator('[data-panel="admin"]').click()
    expect(levels.locator('[name="objective"]')).to_have_value('QA first dispatch')
    expect(goals.locator('[name="target"]')).to_have_value('99')
    expect(event.locator('[name="name"]')).to_have_value('Flash Sale')
    page.close()
    print('Admin: level, goal, and event controls saved and persisted after reload.')


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    desktop(browser)
    mobile(browser)
    if os.getenv('PARCEL_TEST_ADMIN_DB'):
        admin(browser, os.environ['PARCEL_TEST_ADMIN_DB'])
    browser.close()
