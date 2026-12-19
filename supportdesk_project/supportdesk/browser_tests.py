import os
import unittest
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from .models import Profile, TicketCategory, TicketPriority


@unittest.skipUnless(os.environ.get('SUPPORTDESK_BROWSER_TEST') == '1', 'Optional Chromium test')
class SupportDeskBrowser(StaticLiveServerTestCase):
    def test_customer_agent_admin_workflow(self):
        from playwright.sync_api import expect, sync_playwright
        User = get_user_model()
        password = 'Example-Browser-Only-72'
        for role in ('customer','agent','admin'):
            user = User.objects.create_user(role, password=password)
            Profile.objects.filter(user=user).update(role=role)
        TicketCategory.objects.create(name='Technical')
        TicketPriority.objects.create(name='Normal', slug='normal')
        errors = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.environ.get('SUPPORTDESK_BROWSER_CHANNEL','chrome'))
            def login(role, url):
                context = browser.new_context()
                page = context.new_page()
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('response', lambda response: errors.append(response.url) if response.status >= 500 else None)
                page.on('dialog',lambda dialog:dialog.accept())
                page.goto(self.live_server_url + '/supportdesk/' + url)
                page.get_by_label('Email or username').fill(role)
                page.locator('[name=password]').fill(password)
                page.get_by_role('button',name='Sign in').click()
                return page
            customer = login('customer','submit/')
            customer.get_by_label('Subject').fill('Browser issue')
            customer.get_by_label('Description').fill('Need help with my account.')
            customer.get_by_label('Category').select_option(label='Technical')
            customer.get_by_label('Priority').select_option(label='Normal')
            customer.locator('main form button[type=submit], main form button:not([type])').click()
            expect(customer.locator('.pill')).to_have_text('Pending')
            ticket_url = customer.url
            agent = login('agent','tickets/')
            agent.get_by_role('link',name='Ticket queue',exact=True).click()
            expect(agent.get_by_text('Browser issue')).to_be_visible()
            agent.goto(ticket_url)
            agent.locator('[name=body]').fill('I can help with that.')
            agent.get_by_role('button',name='Send reply').click()
            expect(agent.locator('.pill')).to_have_text('Ongoing')
            agent.get_by_role('button',name='Mark Done').click()
            expect(agent.locator('.pill')).to_have_text('Done')
            customer.reload()
            expect(customer.get_by_text('The conversation is read-only.',exact=False)).to_be_visible()
            expect(customer.get_by_role('button',name='Send reply')).to_have_count(0)
            customer.get_by_role('navigation').get_by_role('link',name='My tickets').click()
            customer.locator('[name=status]').select_option('done')
            customer.get_by_role('button',name='Filter').click()
            expect(customer.get_by_text('Browser issue')).to_be_visible()
            admin = login('admin','admin-area/accounts/')
            expect(admin.get_by_role('heading',name='Accounts',exact=True)).to_be_visible()
            admin.locator('[name=username]').fill('browser-new-agent')
            admin.locator('[name=email]').fill('new@example.com')
            admin.get_by_label('Role').select_option('agent')
            admin.locator('[name=password1]').fill(password)
            admin.locator('[name=password2]').fill(password)
            admin.get_by_role('button',name='Create account').click()
            row = admin.locator('.list-row').filter(has_text='browser-new-agent')
            expect(row).to_contain_text('Active')
            row.get_by_role('button',name='Deactivate').click()
            expect(row).to_contain_text('Inactive')
            self.assertEqual(errors, [])
            browser.close()
