import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command


@unittest.skipUnless(os.environ.get('STOCKROOM_BROWSER_TEST')=='1','Opt-in Chromium browser test')
class WarehouseBrowser(StaticLiveServerTestCase):
    def test_first_orders_from_empty_database_using_sidebar(self):
        from playwright.sync_api import sync_playwright, expect
        user=get_user_model().objects.create_superuser('fresh-admin')
        self.client.force_login(user)
        host=self.live_server_url
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel=os.environ.get('STOCKROOM_BROWSER_CHANNEL','chrome'),headless=True)
            ctx=browser.new_context()
            ctx.add_cookies([{'name':settings.SESSION_COOKIE_NAME,'value':self.client.cookies[settings.SESSION_COOKIE_NAME].value,'url':host}])
            page=ctx.new_page()
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('response',lambda response:errors.append(f'{response.status} {response.url}') if response.status>=500 else None)
            page.on('dialog',lambda dialog:dialog.accept())
            page.goto(host+'/')
            nav=page.get_by_role('navigation',name='Main navigation')

            def add_record(label, values):
                page.get_by_role('link',name=label,exact=True).click()
                for name,value in values.items():
                    page.locator(f'[name={name}]').fill(value)
                page.get_by_role('button',name='Save record').click()

            def save_draft(units):
                page.locator('select[name=warehouse]').select_option(index=1)
                page.locator('select[name=contact]').select_option(index=1)
                page.locator('select[name=product]').select_option(index=1)
                page.locator('input[name=quantity]').fill(str(units))
                page.get_by_role('button',name='Save draft').click()
                expect(page.get_by_text('Available actions')).to_be_visible()
                return page.url

            def run_action(doc, label, units=None):
                page.goto(doc)
                page.get_by_role('link',name=label,exact=True).click()
                if units is not None:
                    page.locator('input[name^=a_]').fill(str(units))
                page.get_by_role('button',name=label,exact=True).click()
                expect(page.get_by_role('heading',name='Inventory movements')).to_be_visible()

            nav.get_by_role('link',name='Purchase orders').click()
            expect(page.get_by_role('heading',name='Set up order records')).to_be_visible()
            add_record('Add warehouse',{'code':'MAIN','name':'Main warehouse'})
            add_record('Add product',{'sku':'FIRST','name':'First product','cost':'8','price':'12'})
            add_record('Add supplier',{'name':'First supplier'})
            po=save_draft(100)
            for label in ('Submit for approval','Approve purchase','Mark ordered'):
                run_action(po,label)
            run_action(po,'Post receipt',60)
            nav.get_by_role('link',name='Purchase orders').click()
            expect(page.get_by_role('row').filter(has_text='First supplier')).to_contain_text('Partial')
            nav.get_by_role('link',name='Sales orders').click()
            add_record('Add customer',{'name':'First customer'})
            so=save_draft(20)
            for label in ('Confirm and reserve','Start picking'):
                run_action(so,label)
            run_action(so,'Post shipment',20)
            nav.get_by_role('link',name='Sales orders').click()
            expect(page.get_by_role('row').filter(has_text='First customer')).to_contain_text('Shipped')
            nav.get_by_role('link',name='Inventory',exact=True).click()
            expect(page.get_by_role('row').filter(has_text='FIRST')).to_contain_text('40')
            self.assertEqual(errors,[])
            browser.close()

    def test_operator_purchase_sale_return_and_transfer(self):
        from playwright.sync_api import sync_playwright
        from .models import Product, Warehouse
        from .services import balance
        user=get_user_model().objects.create_superuser('browser-operator')
        call_command('seed_demo',actor=user.username,verbosity=0)
        self.client.force_login(user)
        host=self.live_server_url
        central=Warehouse.objects.get(code='CENTRAL'); north=Warehouse.objects.get(code='NORTH'); product=Product.objects.get(sku='DEMO-100')
        with ThreadPoolExecutor(1) as worker, sync_playwright() as pw:
            def stock(warehouse):
                from django.db import connection
                def query():
                    try:
                        return balance(warehouse.pk,product.pk)
                    finally:
                        connection.close()
                return worker.submit(query).result()
            browser=pw.chromium.launch(channel=os.environ.get('STOCKROOM_BROWSER_CHANNEL','chrome'),headless=True)
            ctx=browser.new_context(viewport={'width':1000,'height':900},accept_downloads=True)
            page=ctx.new_page()
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('dialog',lambda dialog:dialog.accept())
            page.goto(host+'/')
            self.assertTrue(page.get_by_role('heading',name='Sign in').is_visible())
            ctx.add_cookies([{'name':settings.SESSION_COOKIE_NAME,'value':self.client.cookies[settings.SESSION_COOKIE_NAME].value,'url':host}])
            page.goto(host+'/')
            self.assertTrue(page.get_by_role('heading',name='Operations dashboard').is_visible())
            if screenshot:=os.environ.get('STOCKROOM_SCREENSHOT'):
                page.screenshot(path=screenshot,full_page=True)
            for url in ('/inventory/','/catalog/products/','/catalog/suppliers/','/catalog/customers/','/settings/','/settings/company/','/settings/users/new/','/catalog/warehouses/','/catalog/taxes/','/catalog/stock-rules/','/catalog/supplier-items/','/reports/?type=returns','/reports/?type=valuation'):
                response=page.goto(host+url)
                self.assertEqual(response.status,200,url)

            def new_order(kind,units):
                page.goto(host+f'/orders/type/{kind}/new/')
                page.locator('select[name=warehouse]').select_option(str(central.pk))
                page.locator('select[name=contact]').select_option(index=1)
                page.locator('[data-scan]').fill(product.barcode)
                page.locator('[data-scan]').press('Enter')
                self.assertEqual(page.locator('select[name=product]').input_value(),str(product.pk))
                page.locator('input[name=quantity]').fill(str(units))
                page.get_by_role('button',name='Save draft').click()
                return page.url
            def action(doc,label,values=None):
                page.goto(doc)
                page.get_by_role('link',name=label,exact=True).click()
                for selector,value in (values or {}).items(): page.locator(selector).first.fill(value)
                page.get_by_role('button',name=label,exact=True).click()
                self.assertIn('/records/',page.url)
            po=new_order('purchase',100)
            for label in ('Submit for approval','Approve purchase','Mark ordered'): action(po,label)
            action(po,'Post receipt',{'input[name^=a_]':'60'})
            self.assertEqual(stock(central)['sellable'],60)
            so=new_order('sales',20)
            action(so,'Confirm and reserve'); action(so,'Start picking')
            page.goto(so); page.get_by_role('link',name='Post shipment',exact=True).click()
            page.locator('[data-verify]').fill(product.barcode); page.locator('[data-verify]').press('Enter')
            self.assertIn(product.sku,page.locator('[data-scan-status]').inner_text())
            page.locator('input[name^=a_]').fill('12'); page.get_by_role('button',name='Post shipment').click()
            self.assertIn('/records/',page.url)
            action(so,'Cancel unshipped / outstanding units',{'textarea[name=reason]':'Cancelled balance'})
            action(so,'Request customer return',{'input[name^=a_]':'3','input[name^=b_]':'2','textarea[name=reason]':'Returned by customer'})
            action(so,'Accept customer return')
            self.assertEqual(stock(central)['sellable'],51)
            self.assertEqual(stock(central)['damaged'],2)
            page.goto(host+'/inventory/'); page.get_by_role('link',name='Dispatch transfer').click()
            page.locator('select[name=warehouse]').select_option(str(central.pk))
            page.locator('select[name=destination]').select_option(str(north.pk))
            page.locator('[data-scan]').fill(product.barcode); page.locator('[data-scan]').press('Enter')
            page.locator('input[name=sellable]').fill('5')
            page.locator('textarea[name=reason]').fill('Browser transfer')
            page.get_by_role('button',name='Dispatch transfer').click()
            self.assertEqual(stock(north)['transit'],5)
            page.goto(host+'/inventory/'); page.get_by_role('link',name='Receive transfer').click(); page.get_by_role('button',name='Receive transfer').click()
            self.assertEqual(stock(north)['available'],5)
            page.goto(host+'/reports/?type=movements&sku=DEMO-100')
            with page.expect_download() as download:
                page.get_by_role('link',name='Export CSV').click()
            csv=download.value.path().read_text(encoding='utf-8')
            self.assertIn('DEMO-100',csv)
            self.assertNotIn('BRKT-100',csv)
            page.set_viewport_size({'width':390,'height':844})
            page.goto(host+'/inventory/')
            self.assertTrue(page.get_by_role('heading',name='Inventory',exact=True).is_visible())
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            self.assertEqual(errors,[])
            browser.close()
