from django.test import TransactionTestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from concurrent.futures import ThreadPoolExecutor
from django.db import close_old_connections


class Operations(TransactionTestCase):
    def setUp(self):
        from .models import Company, Product, Warehouse, Contact
        self.company = Company.objects.create()
        self.a = Warehouse.objects.create(code='A', name='Main')
        self.b = Warehouse.objects.create(code='B', name='Annex')
        self.p = Product.objects.create(sku='W-001', name='Widget', cost='2.50', price='5.00')
        self.supplier = Contact.objects.create(kind='supplier', name='Supply')
        self.customer = Contact.objects.create(kind='customer', name='Buyer')
        self.admin = get_user_model().objects.create_superuser('operator')
        self.viewer = get_user_model().objects.create_user('viewer')

    def doc(self, kind, qty):
        from .services import create_order
        return create_order(self.admin, kind, self.a.pk, (self.supplier if kind == 'purchase' else self.customer).pk, '', '', [(self.p.pk, qty, '2.50', '0')])

    def act(self, doc, action, items=None, key=None, **kw):
        from uuid import uuid4
        from .services import order_action
        return order_action(self.admin, doc.pk, action, key or str(uuid4()), items or {}, **kw)

    def balance(self, warehouse):
        from .services import balance
        return balance(warehouse.pk, self.p.pk)

    def received(self):
        po = self.doc('purchase', 100)
        for action in ('submit','approve','order'):
            self.act(po, action)
        line = po.lines.get()
        event = self.act(po, 'receive', {line.pk:(60,0)}, 'test-receipt')
        return po, line, event

    def test_partial_receipt_and_retry(self):
        po, line, event = self.received()
        self.assertEqual(self.act(po,'receive',{line.pk:(60,0)},'test-receipt').pk,event.pk)
        po.refresh_from_db(); line.refresh_from_db()
        self.assertEqual((po.status,line.quantity-line.completed,self.balance(self.a)['sellable']),('partial',40,60))

    def test_reserve_ship_cancel_and_return(self):
        self.received()
        so = self.doc('sales',20); line = so.lines.get()
        self.act(so,'confirm')
        b = self.balance(self.a)
        self.assertEqual((b['sellable'],b['reserved'],b['available']),(60,20,40))
        self.act(so,'pick')
        ship = self.act(so,'ship',{line.pk:(12,0)},'test-shipment')
        self.assertEqual(self.act(so,'ship',{line.pk:(12,0)},'test-shipment').pk,ship.pk)
        self.act(so,'cancel',reason='Customer cancelled remaining units')
        b = self.balance(self.a)
        self.assertEqual((b['sellable'],b['reserved'],b['available']),(48,0,48))
        request = self.act(so,'request_return',{line.pk:(3,2)},source_id=ship.pk,reason='Condition check')
        self.act(so,'accept_return',{line.pk:(3,2)},source_id=request.pk)
        b = self.balance(self.a)
        self.assertEqual((b['sellable'],b['damaged']),(51,2))
        with self.assertRaises(ValidationError):
            self.act(so,'request_return',{line.pk:(8,0)},source_id=ship.pk,reason='Excess')

    def test_transfer_arrives_only_at_receipt(self):
        from .services import stock_action
        self.received()
        t = stock_action(self.admin,'dispatch','transfer-send',self.a.pk,self.p.pk,10,0,'Move',destination_id=self.b.pk)
        self.assertEqual(self.balance(self.a)['sellable'],50)
        self.assertEqual(self.balance(self.b)['available'],0)
        self.assertEqual(self.balance(self.b)['transit'],10)
        stock_action(self.admin,'transfer_receive','transfer-get',self.b.pk,self.p.pk,0,0,'',source_id=t.pk)
        self.assertEqual(self.balance(self.b)['available'],10)
        self.assertEqual(self.balance(self.b)['transit'],0)

    def test_concurrent_confirmations_cannot_double_reserve(self):
        from .services import stock_action, order_action
        stock_action(self.admin,'opening','opening',self.a.pk,self.p.pk,1,0,'Opening')
        orders = [self.doc('sales',1),self.doc('sales',1)]
        def confirm(pk):
            close_old_connections()
            try:
                order_action(self.admin,pk,'confirm',f'confirm-{pk}',{})
            finally:
                close_old_connections()
        with ThreadPoolExecutor(2) as workers:
            list(workers.map(confirm,[o.pk for o in orders]))
        self.assertEqual(sum(o.lines.get().reserved for o in orders),1)
        self.assertEqual(self.balance(self.a)['available'],0)

    def test_restricted_actions(self):
        from .services import stock_action, order_action
        po = self.doc('purchase',1); self.act(po,'submit')
        with self.assertRaises(PermissionDenied):
            order_action(self.viewer,po.pk,'approve','test-approve',{})
        with self.assertRaises(PermissionDenied):
            stock_action(self.viewer,'adjust','test-adjust',self.a.pk,self.p.pk,1,0,'Correction')
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get('/reports/?type=valuation&export=1').status_code,403)

    def test_stock_report_reconciles_and_archived_sku_remains_on_order(self):
        from .models import Movement
        po, _, _ = self.received()
        self.p.active = False; self.p.save()
        self.client.force_login(self.admin)
        report = self.client.get('/reports/?type=stock&export=1&sku=W-001')
        self.assertEqual(report.status_code,200)
        self.assertIn(',60,0,60,40,0,0',report.content.decode())
        self.assertEqual(sum(Movement.objects.values_list('sellable',flat=True)),self.balance(self.a)['sellable'])
        self.assertContains(self.client.get(f'/orders/{po.pk}/'),'W-001')

    def test_viewer_denials_and_order_cost_is_hidden_over_http(self):
        from django.contrib.auth.models import Group
        self.viewer.groups.add(Group.objects.create(name='Viewer'))
        po = self.doc('purchase',4); self.act(po,'submit')
        self.client.force_login(self.viewer)
        self.assertNotContains(self.client.get(f'/orders/{po.pk}/'),'2.50')
        for url in (f'/orders/{po.pk}/actions/approve/','/inventory/actions/adjust/','/reports/?type=stock&export=1','/reports/?type=valuation'):
            response=self.client.post(url,{'key':'unprivileged-write'})
            self.assertEqual(response.status_code,403,url)
        self.assertEqual(self.client.get('/inventory/').status_code,200)

    def test_reused_key_with_changed_quantity_cannot_post(self):
        po,line,_=self.received()
        with self.assertRaises(ValidationError):
            self.act(po,'receive',{line.pk:(20,0)},'test-receipt')
        self.assertEqual(self.balance(self.a)['sellable'],60)

    def test_cycle_count_cannot_overwrite_a_newer_movement(self):
        from .services import stock_action
        self.received()
        count=stock_action(self.admin,'count','count1',self.a.pk,self.p.pk,59,1,'Physical count')
        stock_action(self.admin,'adjust','adjust1',self.a.pk,self.p.pk,-1,0,'LOSS')
        with self.assertRaisesMessage(ValidationError,'Stock changed after this count'):
            stock_action(self.admin,'approve_count','approve1',self.a.pk,self.p.pk,0,0,'',source_id=count.pk)
        self.assertEqual(self.balance(self.a)['sellable'],59)

    def test_catalog_import_rolls_back_all_rows_if_one_is_invalid(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import Product
        self.client.force_login(self.admin)
        url='/catalog/products/import/'
        bad=SimpleUploadedFile('test.csv',b'sku,name,price\nNEW,New product,3.00\nFAIL,Bad price,-1\n')
        self.assertContains(self.client.post(url,{'file':bad}),'Row 3')
        self.assertFalse(Product.objects.filter(sku='NEW').exists())
        good=SimpleUploadedFile('test.csv',b'sku,name,price\nNEW,New product,3.00\n')
        self.assertRedirects(self.client.post(url,{'file':good}),'/catalog/products/')
        self.assertTrue(Product.objects.filter(sku='NEW').exists())

    def test_draft_edit_stays_in_order_history_without_cost_leak(self):
        from django.contrib.auth.models import Group
        from .services import create_order
        po=self.doc('purchase',2)
        create_order(self.admin,'purchase',self.a.pk,self.supplier.pk,'','changed',[(self.p.pk,4,'8.17',0)],existing_id=po.pk)
        self.assertTrue(po.events.filter(action='edit_draft').exists())
        self.viewer.groups.add(Group.objects.create(name='Viewer'))
        self.client.force_login(self.viewer)
        self.assertNotContains(self.client.get(f'/records/{po.events.get(action="edit_draft").pk}/'),'2.50')

    def test_movement_report_links_to_posted_record(self):
        _,_,receipt=self.received()
        self.client.force_login(self.admin)
        self.assertContains(self.client.get('/reports/?type=movements'),f'href="/records/{receipt.pk}/"')

    def test_supplier_return_and_close_preserve_receipt_history(self):
        po,line,receipt=self.received()
        self.act(po,'supplier_return',{line.pk:(3,0)},source_id=receipt.pk,reason='Defective')
        self.act(po,'close',reason='Supplier discontinued remainder')
        line.refresh_from_db(); po.refresh_from_db()
        self.assertEqual((line.completed,line.cancelled,self.balance(self.a)['sellable'],po.status),(60,40,57,'closed'))

    def test_historical_valuation_and_currency(self):
        self.received()
        self.client.force_login(self.admin)
        self.assertContains(self.client.get('/reports/?type=valuation&export=1'),'W-001,A,60,0,0,0,150.00')
        self.assertContains(self.client.get('/reports/?type=valuation&export=1&end=2000-01-01'),'In transit,Value')
        self.assertNotContains(self.client.get('/reports/?type=valuation&export=1&end=2000-01-01'),'W-001')

    def test_password_login_logout_and_csrf(self):
        from secrets import token_urlsafe
        from django.contrib.auth.models import Group
        from django.test import Client
        pw=token_urlsafe(24)
        self.viewer.set_password(pw); self.viewer.save(update_fields=['password'])
        self.viewer.groups.add(Group.objects.create(name='Viewer'))
        browser=Client(enforce_csrf_checks=True)
        self.assertRedirects(browser.get('/inventory/'),'/login/?next=/inventory/')
        self.assertEqual(browser.get('/login/').status_code,200)
        self.assertEqual(browser.post('/login/',{'username':self.viewer.username,'password':pw}).status_code,403)
        csrf=browser.cookies['csrftoken'].value
        self.assertRedirects(browser.post('/login/',{'username':self.viewer.username,'password':pw,'csrfmiddlewaretoken':csrf}),'/')
        self.assertEqual(browser.get('/inventory/').status_code,200)
        self.assertEqual(browser.get('/logout/').status_code,405)
        self.assertRedirects(browser.post('/logout/',{'csrfmiddlewaretoken':browser.cookies['csrftoken'].value}),'/login/')
