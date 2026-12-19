import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.db.models import Sum
from .models import Company, Contact, Event, Line, Movement, Order, Product, SupplierItem, Warehouse

READ = ('Admin','Purchasing','Sales','Warehouse','Manager','Viewer')
ROLES = (*READ,'Customer','Agent')
COST = ('Purchasing','Manager')
BUCKETS = ('sellable','reserved','damaged','quarantine','transit')
PURCHASE = ('Purchasing',)
SALES = ('Sales',)
WAREHOUSE = ('Warehouse',)
MANAGER = ('Manager',)
ORDER_ROLES = {
    'purchase': {'submit':PURCHASE,'approve':MANAGER,'order':PURCHASE,'receive':WAREHOUSE,'close':PURCHASE,'cancel':PURCHASE,'supplier_return':PURCHASE},
    'sales': {'confirm':SALES,'pick':WAREHOUSE,'allocate':('Sales','Warehouse'),'ship':WAREHOUSE,'cancel':SALES,'request_return':SALES,'accept_return':WAREHOUSE,'reject_return':WAREHOUSE},
}
STOCK_ROLES = {'opening':MANAGER,'adjust':MANAGER,'count':WAREHOUSE,'approve_count':MANAGER,'dispatch':WAREHOUSE,'transfer_receive':WAREHOUSE}


def can(user, roles=READ):
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    groups = user.groups
    return groups.filter(name__in=('Admin',*roles)).exists() and not groups.filter(name='Customer').exists()


def require(user, roles=READ):
    if not can(user,roles):
        raise PermissionDenied('Your role does not permit this action.')


def lock_writes():
    """Serialize stock and configuration mutations across serverless workers."""
    if not connection.in_atomic_block:
        raise RuntimeError('Inventory writes require a transaction.')
    if connection.vendor == 'postgresql':
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [746820245128524969])


def check(condition, message):
    if not condition:
        raise ValidationError(message)


def lookup(model, pk, **kw):
    try:
        return model.objects.get(pk=pk,**kw)
    except (model.DoesNotExist, ValueError, TypeError):
        raise ValidationError(f'{model._meta.verbose_name.title()} not found or unavailable.') from None


def company():
    obj = Company.objects.order_by('pk').first()
    return obj or Company()


def amount(value):
    try:
        result = Decimal(str(value))
        check(result.is_finite() and 0 <= result <= 99999999 and result == result.quantize(Decimal('.01')), 'Enter a non-negative amount with at most two decimals.')
        return result.quantize(Decimal('.01'))
    except InvalidOperation:
        raise ValidationError('Invalid monetary amount.') from None


def qty(value, *, signed=False):
    try:
        result = int(value)
        check(str(value).strip() == str(result) and (-1000000 if signed else 0) <= result <= 1000000, 'Enter a whole quantity within the allowed range.')
        return result
    except (ValueError, TypeError):
        raise ValidationError('Enter a whole quantity.') from None


def balance(warehouse_id, product_id):
    totals = Movement.objects.filter(warehouse_id=warehouse_id,product_id=product_id).aggregate(**{bucket+'_sum':Sum(bucket) for bucket in BUCKETS})
    result = {bucket:totals[bucket+'_sum'] or 0 for bucket in BUCKETS}
    result['available'] = result['sellable']-result['reserved']
    return result


def number(prefix, code, pk):
    return f'{prefix}-{code}{pk:06d}'


def event_for(user, action, key, payload, **attrs):
    check(isinstance(key,str) and 0 < len(key) <= 100,'Missing or invalid posting key.')
    fingerprint = hashlib.sha256(json.dumps([action,payload], sort_keys=True, default=str).encode()).hexdigest()
    event = Event.objects.filter(key=key).first()
    if event:
        check(event.actor_id == user.pk and event.fingerprint == fingerprint,'That posting key was already used for a different request.')
        return event, False
    event = Event.objects.create(key=key, fingerprint=fingerprint, action=action,actor=user,**attrs)
    event.number = number(company().event_prefix,'',event.pk)
    event.save(update_fields=['number'])
    return event, True


@transaction.atomic
def audit(user, action, model, pk, details):
    lock_writes()
    from uuid import uuid4
    return event_for(user,action,str(uuid4()),[model,pk],details={'record':model,'id':pk,**details})[0]


def post(event, warehouse_id, product_id, cost, **changes):
    if not any(changes.values()):
        return
    before = balance(warehouse_id,product_id)
    after = {b:before[b]+changes.get(b,0) for b in BUCKETS}
    check(min(after.values()) >= 0 and after['sellable'] >= after['reserved'],'Insufficient unreserved or non-sellable stock for this posting.')
    Movement.objects.create(event=event,warehouse_id=warehouse_id,product_id=product_id,cost=cost,**changes)


@transaction.atomic
def create_order(user, kind, warehouse_id, contact_id, due, notes, rows, *, existing_id=None):
    lock_writes()
    check(kind in ORDER_ROLES,'Invalid order type.')
    require(user,PURCHASE if kind=='purchase' else SALES)
    warehouse = lookup(Warehouse,warehouse_id,active=True)
    contact = lookup(Contact,contact_id,kind='supplier' if kind=='purchase' else 'customer',active=True)
    check(0 < len(rows) <= 100 and len(notes) <= 4000,'Enter 1–100 lines and at most 4,000 notes characters.')
    try:
        due = date.fromisoformat(str(due)) if due else None
    except ValueError:
        raise ValidationError('Enter a valid requested date.') from None
    settings = company()
    attrs = dict(warehouse=warehouse,contact=contact,contact_snapshot=contact.name,address_snapshot=contact.shipping_address or contact.billing_address,due=due,notes=notes)
    if existing_id:
        order = lookup(Order,existing_id,kind=kind)
        check(order.status=='draft','Only draft orders can be edited.')
        previous = {'header':{'warehouse':order.warehouse_id,'contact':order.contact_id,'due':str(order.due or ''),'notes':order.notes},'lines':[[l.sku,l.quantity,str(l.price),str(l.discount),str(l.tax_amount)] for l in order.lines.all()]}
        order.lines.all().delete()
        for field,value in attrs.items():
            setattr(order,field,value)
        order.save()
    else:
        previous = None
        order = Order.objects.create(kind=kind,currency=settings.currency,approval_required=settings.require_purchase_approval,**attrs)
        order.number = number(settings.purchase_prefix if kind=='purchase' else settings.sales_prefix,'P' if kind=='purchase' else 'S',order.pk)
        order.save(update_fields=['number'])
    seen = set()
    for product_id, count, price, discount in rows:
        product = lookup(Product,product_id,active=True)
        count = qty(count)
        check(count > 0 and product.pk not in seen,'Each product can appear once and must have a positive quantity.')
        seen.add(product.pk)
        if price in ('',None):
            item = SupplierItem.objects.filter(supplier=contact,product=product).first() if kind=='purchase' else None
            price = (item.price if item else product.cost) if kind=='purchase' else product.price
        price, discount = amount(price), amount(discount or 0)
        net = count*price-discount
        check(0 <= net <= Decimal('9999999999.99'),'Line net amount is outside the supported range or the discount exceeds the subtotal.')
        rate = product.tax.rate if product.tax_id else Decimal(0)
        Line.objects.create(order=order,product=product,sku=product.sku,name=product.name,category=product.category,unit=product.unit,quantity=count,price=price,discount=discount,tax_rate=rate,tax_amount=(net*rate/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),standard_cost=product.cost)
    from uuid import uuid4
    after = {'header':{'warehouse':order.warehouse_id,'contact':order.contact_id,'due':str(order.due or ''),'notes':order.notes},'lines':[[l.sku,l.quantity,str(l.price),str(l.discount),str(l.tax_amount)] for l in order.lines.all()]}
    event_for(user,'edit_draft' if previous else 'create',str(uuid4()),[kind,order.pk],order=order,warehouse=warehouse,details={'to':'draft','draft_changes':{'before':previous,'after':after}})
    return order


def order_items(order, items):
    result = {}
    for key, pair in items.items():
        line = lookup(Line,key,order=order)
        a,b = map(qty,pair)
        if a or b:
            result[line] = (a,b)
    check(result,'Enter a quantity on at least one line.')
    return result


def source_items(event, line):
    return event.details.get('items',{}).get(str(line.pk),[0,0,0])


@transaction.atomic
def order_action(user, order_id, action, key, items, *, source_id=None, reason='', carrier='', tracking=''):
    lock_writes()
    order = lookup(Order,order_id)
    roles = ORDER_ROLES[order.kind]
    check(action in roles,'Unknown order action.')
    require(user,roles[action])
    source = lookup(Event,source_id,order=order) if source_id else None
    check(len(reason)<=4000 and len(carrier)<=120 and len(tracking)<=120,'Notes, carrier or tracking text is too long.')
    event, fresh = event_for(user,action,key,[order_id,items,source_id,reason,carrier,tracking],order=order,warehouse=order.warehouse,source=source,reason=reason)
    if not fresh:
        return event
    state = order.status
    details = {'from':state,'items':{}}
    if action in ('close','cancel','supplier_return','request_return','reject_return'):
        check(reason.strip(),'Enter a reason for this action.')
    if action in ('confirm','order'):
        check(order.warehouse.active and order.contact.active and not order.lines.filter(product__active=False).exists(),'Reactivate the warehouse, contact and products before committing this order.')
    def record(line,a,b,c=0):
        details['items'][str(line.pk)] = [a,b,c,line.sku,line.name]
    def movement(line,**changes):
        post(event,order.warehouse_id,line.product_id,line.product.cost,**changes)
    if action in ('submit','approve','order','pick'):
        transitions = {'submit':(('draft',),'pending'), 'approve':(('pending',),'approved'), 'order':(('approved',) if order.approval_required else ('approved','draft'),'ordered'), 'pick':(('confirmed',),'picking')}
        allowed, next_state = transitions[action]
        check(state in allowed,'This action is not allowed in the current status.')
        order.status = next_state
    elif action in ('confirm','allocate'):
        check(state in (('draft',) if action=='confirm' else ('confirmed','picking','partial')),'This order cannot be allocated.')
        for line in order.lines.select_related('product').order_by('pk'):
            allocated = min(line.unallocated,balance(order.warehouse_id,line.product_id)['available'])
            movement(line,reserved=allocated)
            line.reserved += allocated
            line.save(update_fields=['reserved'])
            record(line,allocated,0)
        if action=='confirm': order.status = 'confirmed'
    elif action in ('close','cancel'):
        allowed = ('ordered','partial') if action=='close' else (('draft','pending','approved','ordered') if order.kind=='purchase' else ('draft','confirmed','picking','partial'))
        check(state in allowed,'This order cannot be closed or cancelled in its current status.')
        for line in order.lines.select_related('product'):
            record(line,line.open_quantity,0)
            movement(line,reserved=-line.reserved)
            line.cancelled += line.open_quantity
            line.reserved = 0
            line.save(update_fields=['cancelled','reserved'])
        order.status = 'closed' if action=='close' else 'cancelled'
    elif action in ('receive','ship'):
        check(state in (('ordered','partial') if action=='receive' else ('picking','partial')),'This order is not ready for posting.')
        check(not source,'A receipt or shipment does not use a source event.')
        for line,(a,b) in order_items(order,items).items():
            check(a+b <= line.open_quantity,'Posting exceeds the outstanding quantity.')
            if action=='ship':
                check(b==0 and a<=line.reserved,'Ship only allocated units.')
                movement(line,sellable=-a,reserved=-a)
                line.reserved -= a
            else:
                movement(line,sellable=a,damaged=b)
            line.completed += a+b
            line.save(update_fields=['completed','reserved'])
            record(line,a,b)
        order.status = ('received' if action=='receive' else 'shipped') if all(not l.open_quantity for l in order.lines.all()) else 'partial'
        if action=='ship': details.update(carrier=carrier,tracking=tracking)
    elif action in ('request_return','supplier_return'):
        check(source and source.action==('ship' if action=='request_return' else 'receive'),'Select the original shipment or receipt.')
        for line,(a,b) in order_items(order,items).items():
            prior = list(source.followups.filter(action=action).exclude(pk=event.pk))
            if action=='request_return':
                prior = [p for p in prior if not p.followups.filter(action='reject_return').exists()]
            received = source_items(source,line)
            used = [source_items(p,line) for p in prior]
            if action=='supplier_return':
                check(a+sum(r[0] for r in used)<=received[0] and b+sum(r[1] for r in used)<=received[1],'Supplier return exceeds the original receipt by condition.')
                movement(line,sellable=-a,damaged=-b)
            else:
                check(a+b+sum(sum(r[:2]) for r in used)<=received[0],'Return exceeds the quantity shipped, after earlier returns and requests.')
            record(line,a,b)
    elif action in ('accept_return','reject_return'):
        check(source and source.action=='request_return' and not source.followups.exclude(pk=event.pk).filter(action__in=('accept_return','reject_return')).exists(),'Select a pending return request.')
        if action=='accept_return':
            accepted = order_items(order,items)
            for line,(a,b) in accepted.items():
                check(a+b <= sum(source_items(source,line)[:2]),'Acceptance exceeds the requested quantity.')
                movement(line,sellable=a,damaged=b)
                record(line,a,b)
            check({str(l.pk) for l in accepted}==set(source.details['items']) and all(sum(pair)==sum(source_items(source,l)[:2]) for l,pair in accepted.items()),'Accept every requested unit (sellable or damaged), or reject the request.')
    if order.status != state:
        order.save(update_fields=['status','updated'])
    details['to'] = order.status
    event.details = details
    event.save(update_fields=['details'])
    return event


@transaction.atomic
def stock_action(user, action, key, warehouse_id, product_id, sellable, damaged, reason, *, destination_id=None, source_id=None, quarantine=0):
    lock_writes()
    check(action in STOCK_ROLES,'Unknown stock action.')
    require(user,STOCK_ROLES[action])
    warehouse = lookup(Warehouse,warehouse_id)
    product = lookup(Product,product_id)
    source = lookup(Event,source_id) if source_id else None
    signed = action=='adjust'
    a,b,q = [qty(v,signed=signed) for v in (sellable,damaged,quarantine)]
    check(len(reason)<=4000,'Reason must not exceed 4,000 characters.')
    event, fresh = event_for(user,action,key,[warehouse_id,product_id,a,b,q,reason,destination_id,source_id],warehouse=warehouse,destination=lookup(Warehouse,destination_id,active=True) if destination_id else None,source=source,reason=reason)
    if not fresh:
        return event
    current = balance(warehouse.pk,product.pk)
    details = {'product':product.pk,'sku':product.sku,'sellable':a,'damaged':b,'quarantine':q}
    if action in ('opening','adjust','count','dispatch'):
        check(reason.strip(),'Enter a reason or reference for this posting.')
        check(not source,'This action does not use a source record.')
    if action=='opening':
        check(product.active and warehouse.active and not Movement.objects.filter(warehouse=warehouse,product=product).exists(),'Opening stock is only allowed before the first inventory movement for an active product and warehouse.')
    if action in ('adjust','opening'):
        check(a or b or q,'Enter at least one non-zero stock change.')
        post(event,warehouse.pk,product.pk,product.cost,sellable=a,damaged=b,quarantine=q)
    elif action=='count':
        details['snapshot'] = current
    elif action=='approve_count':
        check(source and source.action=='count' and source.warehouse_id==warehouse.pk and source.details['product']==product.pk,'Select a matching count.')
        check(not source.followups.exclude(pk=event.pk).filter(action=action).exists(),'This count was already approved.')
        check(source.details['snapshot']==current,'Stock changed after this count. Record a fresh count.')
        post(event,warehouse.pk,product.pk,product.cost,**{bucket:source.details[bucket]-current[bucket] for bucket in ('sellable','damaged','quarantine')})
        details.update({k:source.details[k] for k in ('sellable','damaged','quarantine')})
    elif action=='dispatch':
        check(product.active and warehouse.active and event.destination_id and event.destination_id!=warehouse.pk and a>0 and b==q==0,'Enter a positive sellable quantity and a different active destination.')
        post(event,warehouse.pk,product.pk,product.cost,sellable=-a)
        post(event,event.destination_id,product.pk,product.cost,transit=a)
    elif action=='transfer_receive':
        check(source and source.action=='dispatch' and source.destination_id==warehouse.pk and source.details['product']==product.pk,'Select a matching dispatch.')
        check(not source.followups.exclude(pk=event.pk).filter(action=action).exists(),'This transfer was already received.')
        a=source.details['sellable']
        post(event,warehouse.pk,product.pk,product.cost,sellable=a,transit=-a)
        details['sellable']=a
    event.details=details
    event.save(update_fields=['details'])
    return event
