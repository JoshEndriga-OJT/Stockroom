from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from .models import Contact, Order, Product, Warehouse


class SetupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser('setup-admin')
        cls.sales = get_user_model().objects.create_user('sales-only')
        cls.sales.groups.add(Group.objects.create(name='Sales'))

    def test_blank_database_offers_setup_instead_of_unusable_order_form(self):
        self.client.force_login(self.admin)
        for kind, contact in [('sales','customer'),('purchase','supplier')]:
            with self.subTest(kind=kind):
                for url in (f'/orders/type/{kind}/',f'/orders/type/{kind}/new/'):
                    result=self.client.get(url)
                    self.assertContains(result,'Set up order records')
                    self.assertContains(result,'Add warehouse')
                    self.assertContains(result,'Add product')
                    self.assertContains(result,'Add '+contact)
                self.assertNotContains(result,'Save draft')
                error=self.client.post(url,{})
                self.assertContains(error,'Set up order records', status_code=422)
        self.assertFalse(Order.objects.exists())

    def test_admin_can_create_required_records_and_return_to_draft(self):
        self.client.force_login(self.admin)
        for section, data in [('warehouses',{'code':'MAIN','name':'Main','active':'on'}),('products',{'sku':'A01','name':'Part','unit':'each','price':'12','cost':'8','active':'on'}),('suppliers',{'name':'Parts Supply','active':'on'})]:
            self.assertRedirects(self.client.post(f'/catalog/{section}/new/?order_setup=purchase',data),'/orders/type/purchase/new/')
        response=self.client.get('/orders/type/purchase/new/')
        self.assertContains(response,'Save draft')
        self.assertNotContains(response,'Set up order records')
        params={'warehouse':Warehouse.objects.get().pk,'contact':Contact.objects.get().pk,'product':Product.objects.get().pk,'quantity':'100','price':'','discount':''}
        response=self.client.post('/orders/type/purchase/new/',params)
        self.assertRedirects(response,f'/orders/{Order.objects.get().pk}/')

    def test_sales_user_sees_what_needs_another_role(self):
        self.client.force_login(self.sales)
        result=self.client.get('/orders/type/sales/new/')
        self.assertContains(result,'Ask an administrator to add a warehouse')
        self.assertContains(result,'Ask purchasing or an administrator to add a product')
        self.assertContains(result,'Add customer')
        self.assertNotContains(result,'/catalog/warehouses/new/')
