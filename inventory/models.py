from django.conf import settings
from django.db import models as m
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.core.exceptions import ValidationError
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def validate_zone(value):
    try:
        ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValidationError('Enter an IANA time zone, e.g. Asia/Manila.')


def money(default=0):
    return m.DecimalField(max_digits=13, decimal_places=2, default=default, validators=[MinValueValidator(0)])


class Company(m.Model):
    name = m.CharField(max_length=120, default='Endriga Supply Co.')
    currency = m.CharField(max_length=3, default='USD', validators=[RegexValidator(r'^[A-Z]{3}$')])
    timezone = m.CharField(max_length=64, default='UTC', validators=[validate_zone])
    purchase_prefix = m.CharField(max_length=10, default='PO', validators=[RegexValidator(r'^[A-Z0-9]+$')])
    sales_prefix = m.CharField(max_length=10, default='SO', validators=[RegexValidator(r'^[A-Z0-9]+$')])
    event_prefix = m.CharField(max_length=10, default='TX', validators=[RegexValidator(r'^[A-Z0-9]+$')])
    require_purchase_approval = m.BooleanField(default=True)


class Warehouse(m.Model):
    code = m.CharField(max_length=20, unique=True)
    name = m.CharField(max_length=120)
    address = m.TextField(blank=True)
    active = m.BooleanField(default=True)

    def __str__(self): return f'{self.code} · {self.name}'


class Tax(m.Model):
    name = m.CharField(max_length=60, unique=True)
    rate = m.DecimalField(max_digits=6, decimal_places=3, validators=[MinValueValidator(0),MaxValueValidator(100)])

    def __str__(self): return f'{self.name} ({self.rate.normalize()}%)'


class Product(m.Model):
    sku = m.CharField(max_length=40, unique=True)
    barcode = m.CharField(max_length=64, unique=True, null=True, blank=True)
    name = m.CharField(max_length=140)
    description = m.TextField(blank=True)
    category = m.CharField(max_length=80, blank=True)
    unit = m.CharField(max_length=30, default='each')
    cost = money()
    price = money()
    tax = m.ForeignKey(Tax, null=True, blank=True, on_delete=m.PROTECT)
    active = m.BooleanField(default=True)

    def __str__(self): return f'{self.sku} · {self.name}'


class Contact(m.Model):
    kind = m.CharField(max_length=10, choices=[('supplier','Supplier'),('customer','Customer')])
    name = m.CharField(max_length=140)
    contact_name = m.CharField(max_length=120, blank=True)
    email = m.EmailField(blank=True)
    phone = m.CharField(max_length=40, blank=True)
    billing_address = m.TextField(blank=True)
    shipping_address = m.TextField(blank=True)
    active = m.BooleanField(default=True)

    def __str__(self): return self.name


class SupplierItem(m.Model):
    supplier = m.ForeignKey(Contact, on_delete=m.PROTECT, limit_choices_to={'kind':'supplier'})
    product = m.ForeignKey(Product, on_delete=m.PROTECT)
    supplier_code = m.CharField(max_length=60)
    price = money()
    lead_days = m.PositiveIntegerField(default=0)

    class Meta:
        constraints = [m.UniqueConstraint(fields=['supplier','product'], name='unique_supplier_product')]


class StockRule(m.Model):
    warehouse = m.ForeignKey(Warehouse, on_delete=m.PROTECT)
    product = m.ForeignKey(Product, on_delete=m.PROTECT)
    reorder = m.PositiveIntegerField(default=0)
    target = m.PositiveIntegerField(default=0)

    class Meta:
        constraints = [m.UniqueConstraint(fields=['warehouse','product'], name='unique_stock_rule'),m.CheckConstraint(condition=m.Q(target__gte=m.F('reorder')), name='target_gte_reorder')]


class Order(m.Model):
    kind = m.CharField(max_length=10, choices=[('purchase','Purchase'),('sales','Sales')])
    status = m.CharField(max_length=20, default='draft', db_index=True)
    number = m.CharField(max_length=32, unique=True)
    warehouse = m.ForeignKey(Warehouse, on_delete=m.PROTECT)
    contact = m.ForeignKey(Contact, on_delete=m.PROTECT)
    contact_snapshot = m.CharField(max_length=140)
    address_snapshot = m.TextField(blank=True)
    due = m.DateField(null=True, blank=True)
    notes = m.TextField(blank=True)
    currency = m.CharField(max_length=3)
    approval_required = m.BooleanField(default=True)
    created = m.DateTimeField(auto_now_add=True)
    updated = m.DateTimeField(auto_now=True)


class Line(m.Model):
    order = m.ForeignKey(Order, on_delete=m.PROTECT, related_name='lines')
    product = m.ForeignKey(Product, on_delete=m.PROTECT)
    sku = m.CharField(max_length=40)
    name = m.CharField(max_length=140)
    category = m.CharField(max_length=80, blank=True)
    unit = m.CharField(max_length=30, default='each')
    quantity = m.PositiveIntegerField()
    completed = m.PositiveIntegerField(default=0)
    reserved = m.PositiveIntegerField(default=0)
    cancelled = m.PositiveIntegerField(default=0)
    price = money()
    discount = money()
    tax_rate = m.DecimalField(max_digits=6, decimal_places=3, default=0)
    tax_amount = money()
    standard_cost = money()

    @property
    def open_quantity(self): return self.quantity-self.completed-self.cancelled

    @property
    def unallocated(self): return self.open_quantity-self.reserved

    @property
    def total(self): return self.quantity*self.price-self.discount+self.tax_amount

    class Meta:
        constraints = [m.UniqueConstraint(fields=['order','product'],name='unique_order_product'),m.CheckConstraint(condition=m.Q(quantity__gte=m.F('completed')+m.F('reserved')+m.F('cancelled')),name='line_quantities_bounded')]


class Event(m.Model):
    number = m.CharField(max_length=32, unique=True)
    key = m.CharField(max_length=100, unique=True)
    fingerprint = m.CharField(max_length=64)
    action = m.CharField(max_length=30, db_index=True)
    actor = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    order = m.ForeignKey(Order, null=True, blank=True, on_delete=m.PROTECT, related_name='events')
    source = m.ForeignKey('self', null=True, blank=True, on_delete=m.PROTECT, related_name='followups')
    warehouse = m.ForeignKey(Warehouse, null=True, on_delete=m.PROTECT, related_name='+')
    destination = m.ForeignKey(Warehouse, null=True, on_delete=m.PROTECT, related_name='+')
    details = m.JSONField(default=dict, blank=True)
    reason = m.TextField(blank=True)
    created = m.DateTimeField(auto_now_add=True, db_index=True)


class Movement(m.Model):
    event = m.ForeignKey(Event, on_delete=m.PROTECT, related_name='movements')
    warehouse = m.ForeignKey(Warehouse, on_delete=m.PROTECT)
    product = m.ForeignKey(Product, on_delete=m.PROTECT)
    sellable = m.IntegerField(default=0)
    reserved = m.IntegerField(default=0)
    damaged = m.IntegerField(default=0)
    quarantine = m.IntegerField(default=0)
    transit = m.IntegerField(default=0)
    cost = money()

    class Meta:
        indexes = [m.Index(fields=['warehouse','product'])]
