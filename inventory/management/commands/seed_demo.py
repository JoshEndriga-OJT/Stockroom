from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from inventory.models import Company, Contact, Event, Order, Product, StockRule, SupplierItem, Tax, Warehouse
from inventory.services import ROLES, create_order, lock_writes, order_action, stock_action


class Command(BaseCommand):
    help='Load a small demonstration dataset once, attributed to an existing superuser.'

    def add_arguments(self, parser):
        parser.add_argument('--actor',required=True,help='Username of an existing active superuser.')

    @transaction.atomic
    def handle(self,*args,**options):
        lock_writes()
        user=get_user_model().objects.filter(username=options['actor'],is_superuser=True,is_active=True).first()
        if not user: raise CommandError('Create the indicated active superuser first.')
        if Event.objects.filter(key='demo-opening-1').exists():
            self.stdout.write('Demo data already loaded.'); return
        if Order.objects.exists() or Product.objects.exists() or Warehouse.objects.exists():
            raise CommandError('Demo seed requires an empty operations database.')
        for role in ROLES: Group.objects.get_or_create(name=role)
        if not Company.objects.exists(): Company.objects.create()
        tax=Tax.objects.create(name='Standard',rate='8.50')
        a=Warehouse.objects.create(name='Central warehouse',code='CENTRAL')
        b=Warehouse.objects.create(name='North annex',code='NORTH')
        supplier=Contact.objects.create(kind='supplier',name='Maple Industrial',email='purchasing@example.invalid')
        customer=Contact.objects.create(kind='customer',name='Camber Workshop',email='orders@example.invalid',shipping_address='12 Workshop Lane')
        widget=Product.objects.create(sku='BRKT-100',barcode='012345670001',name='Steel mounting bracket',category='Hardware',cost='4.50',price='9.75',tax=tax)
        bin=Product.objects.create(sku='BIN-024',barcode='012345670002',name='Stackable parts bin',category='Storage',cost='6.25',price='13.50',tax=tax)
        Product.objects.create(sku='DEMO-100',barcode='012345670003',name='Practice stock — starts empty',category='Training',cost='2.50',price='5.00',tax=tax)
        StockRule.objects.create(warehouse=a,product=widget,reorder=15,target=40)
        StockRule.objects.create(warehouse=b,product=bin,reorder=12,target=30)
        SupplierItem.objects.create(supplier=supplier,product=widget,supplier_code='MPL-B100',price='4.25',lead_days=4)
        stock_action(user,'opening','demo-opening-1',a.pk,widget.pk,60,0,'Demonstration opening stock')
        stock_action(user,'opening','demo-opening-2',b.pk,bin.pk,6,1,'Demonstration opening stock')
        po=create_order(user,'purchase',a.pk,supplier.pk,'2025-01-08','Training purchase order.',[(bin.pk,100,'','0')])
        for action in ('submit','approve','order'):
            order_action(user,po.pk,action,'demo-po-'+action,{})
        order_action(user,po.pk,'receive','demo-po-receive',{po.lines.get().pk:(60,0)})
        so=create_order(user,'sales',a.pk,customer.pk,'','Training sales order.',[(widget.pk,70,'','0')])
        order_action(user,so.pk,'confirm','demo-so-confirm',{})
        self.stdout.write(self.style.SUCCESS('Loaded two warehouses, three products, one supplier/customer, a partial PO, and a backordered sales order.'))
