import os
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.staticfiles.testing import StaticLiveServerTestCase


@skipUnless(os.environ.get('STOCKROOM_BROWSER_TEST')=='1','Opt-in Chromium browser test')
class SupportBrowser(StaticLiveServerTestCase):
    def test_accounts_and_ticket_flow_from_stockroom_login(self):
        from playwright.sync_api import expect, sync_playwright
        password='Fixture-Blue-Spruce-852'
        admin = get_user_model().objects.create_user('support-admin',password=password)
        admin.groups.add(Group.objects.create(name='Admin'))
        host=self.live_server_url
        failures=[]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel=os.environ.get('STOCKROOM_BROWSER_CHANNEL','chrome'))
            def login(username):
                p=browser.new_context().new_page()
                p.on('pageerror',lambda error:failures.append(str(error)))
                p.on('response',lambda result:failures.append(result.url) if result.status>=500 else None)
                p.on('dialog',lambda dialog:dialog.accept())
                p.goto(host+'/login/')
                p.locator('[name=username]').fill(username)
                p.locator('[name=password]').fill(password)
                p.get_by_role('button',name='Sign in').click()
                return p
            operator=login('support-admin')
            operator.get_by_role('link',name='Settings').click()
            for name,role in [('support-buyer','Customer'),('support-agent','Agent')]:
                operator.get_by_role('link',name='Add user').click()
                operator.locator('[name=username]').fill(name)
                operator.locator('[name=password]').fill(password)
                operator.get_by_role('checkbox',name=role,exact=True).check()
                operator.get_by_role('button',name='Save record').click()
                expect(operator.get_by_role('row').filter(has_text=name)).to_contain_text(role)
            customer=login('support-buyer')
            expect(customer.get_by_role('heading',name='My tickets')).to_be_visible()
            expect(customer.get_by_role('link',name='Inventory',exact=True)).to_have_count(0)
            customer.get_by_role('link',name='Submit a ticket').click()
            customer.get_by_label('Subject').fill('Order arrival')
            customer.get_by_label('Describe your issue').fill('Can you check the delivery date?')
            customer.get_by_role('button',name='Submit ticket').click()
            expect(customer.locator('.badge')).to_have_text('Pending')
            ticket_url=customer.url
            agent=login('support-agent')
            expect(agent.get_by_role('heading',name='Ticket queue')).to_be_visible()
            agent.get_by_role('row').filter(has_text='Order arrival').get_by_role('link').click()
            agent.locator('textarea[name=body]').fill('Your order ships tomorrow.')
            agent.get_by_role('button',name='Send reply').click()
            expect(agent.locator('.badge')).to_have_text('Ongoing')
            agent.get_by_role('button',name='Mark Done').click()
            expect(agent.locator('.badge')).to_have_text('Done')
            customer.goto(ticket_url)
            expect(customer.get_by_text('read-only',exact=False)).to_be_visible()
            expect(customer.get_by_role('button',name='Send reply')).to_have_count(0)
            customer.get_by_role('navigation').get_by_role('link',name='My tickets').click()
            customer.get_by_label('Status').select_option('done')
            customer.get_by_role('button',name='Filter').click()
            expect(customer.get_by_text('Order arrival')).to_be_visible()
            row=operator.get_by_role('row').filter(has_text='support-buyer')
            row.get_by_role('link',name='Edit').click()
            operator.get_by_role('checkbox',name='Active').uncheck()
            operator.get_by_role('button',name='Save record').click()
            expect(row).to_contain_text('No')
            customer.reload()
            expect(customer.get_by_role('heading',name='Sign in')).to_be_visible()
            self.assertEqual(failures,[])
            browser.close()
