from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase


class StockroomSupport(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        for name, role in [('customer','Customer'),('other','Customer'),('agent','Agent'),('viewer','Viewer'),('admin','Admin')]:
            user = User.objects.create_user(name)
            user.groups.add(Group.objects.get_or_create(name=role)[0])
            setattr(cls, name, user)

    def submit_ticket(self):
        self.client.force_login(self.customer)
        response = self.client.post('/support/new/', {'subject':'Delivery question','body':'Where is my shipment?'})
        self.assertEqual(response.status_code,302)
        return response.url

    def test_ticket_lifecycle_and_private_note(self):
        self.assertRedirects(self.client.get('/support/new/'),'/login/?next=/support/new/')
        path = self.submit_ticket()
        self.assertContains(self.client.get(path),'Pending')
        self.client.force_login(self.agent)
        self.assertContains(self.client.get('/support/'),'Delivery question')
        self.assertEqual(self.client.post(path+'done/').status_code,409)
        self.assertEqual(self.client.post(path+'reply/',{'body':'Private note','internal':'on'}).status_code,302)
        self.assertContains(self.client.get(path),'Pending')
        self.client.force_login(self.customer)
        self.assertNotContains(self.client.get(path),'Private note')
        self.assertEqual(self.client.post(path+'reply/',{'body':'My extra detail'}).status_code,302)
        self.assertEqual(self.client.post(path+'done/').status_code,403)
        self.assertContains(self.client.get(path),'Pending')
        self.client.force_login(self.agent)
        self.assertEqual(self.client.post(path+'reply/',{'body':'I can help.'}).status_code,302)
        self.assertContains(self.client.get(path),'Ongoing')
        self.assertEqual(self.client.post(path+'done/',{'status':'pending'}).status_code,302)
        for account in (self.customer,self.agent,self.admin):
            self.client.force_login(account)
            self.assertContains(self.client.get(path),'read-only')
            self.assertEqual(self.client.post(path+'reply/',{'body':'Late reply'}).status_code,409)
            self.assertNotContains(self.client.get(path),'Late reply')
            self.assertEqual(self.client.post(path+'reopen/').status_code,404)
        self.client.force_login(self.customer)
        self.assertContains(self.client.get('/support/?status=done'),'Delivery question')
        self.assertNotContains(self.client.get('/support/?status=pending'),'Delivery question')

    def test_ticket_roles_do_not_grant_inventory_or_other_customers_access(self):
        path=self.submit_ticket()
        self.assertRedirects(self.client.get('/'),'/support/')
        self.assertNotContains(self.client.get('/support/'),'Sales orders')
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.client.post(path+'reply/',{'body':'Not mine'}).status_code,404)
        self.assertNotContains(self.client.get('/support/'),'Delivery question')
        for account in (self.customer,self.agent):
            self.client.force_login(account)
            for route in ('/inventory/','/orders/type/sales/','/reports/','/settings/users/new/'):
                self.assertEqual(self.client.get(route).status_code,403,route)
        self.client.force_login(self.agent)
        self.assertEqual(self.client.post('/support/new/',{'subject':'Not a customer','body':'No'}).status_code,403)
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get('/support/').status_code,403)
        self.assertEqual(self.client.get('/inventory/').status_code,200)

    def test_admin_manages_customer_accounts_without_erasing_history(self):
        path=self.submit_ticket()
        password='Only-for-test-Green-Grove-76'
        self.client.force_login(self.agent)
        self.assertEqual(self.client.post('/settings/users/new/',{'username':'extra','roles':'Customer','password':password,'active':'on'}).status_code,403)
        self.client.force_login(self.admin)
        response=self.client.post('/settings/users/new/',{'username':'extra','roles':['Customer','Viewer'],'password':password,'active':'on'})
        self.assertContains(response,'Customer accounts must not have other roles')
        self.assertFalse(get_user_model().objects.filter(username='extra').exists())
        self.assertRedirects(self.client.post('/settings/users/new/',{'username':'extra','roles':'Customer','password':password,'active':'on'}),'/settings/')
        self.assertRedirects(self.client.post('/settings/users/new/',{'username':'extra-agent','roles':'Agent','password':password,'active':'on'}),'/settings/')
        customer_session=Client(); customer_session.force_login(self.customer)
        edit_url=f'/settings/users/{self.customer.pk}/'
        self.assertRedirects(self.client.post(edit_url,{'username':self.customer.username,'roles':'Customer'}),'/settings/')
        self.customer.refresh_from_db(); self.assertFalse(self.customer.is_active)
        self.assertContains(self.client.get(path),'Delivery question')
        self.assertRedirects(self.client.post(edit_url,{'username':self.customer.username,'roles':'Customer','active':'on'}),'/settings/')
        self.assertRedirects(customer_session.get('/support/'),'/login/?next=/support/')
