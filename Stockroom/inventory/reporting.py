from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from .models import Event, Line, Movement, Order, Product, StockRule, Warehouse
from .services import BUCKETS, company

REPORTS = {'stock':'Stock on hand','movements':'Inventory movements','valuation':'Inventory valuation','purchase':'Purchase order status','sales':'Sales fulfillment','returns':'Returns'}
STOCK_HEADERS = ['SKU','Product','Category','Warehouse','On hand','Reserved','Available','Incoming PO','Damaged','Quarantine','In transit']
OPEN_PO = ('ordered','partial')
OPEN_SO = ('confirmed','picking','partial')


def stock_rows():
    fields = ('warehouse_id','product_id')
    totals = {(r['warehouse_id'],r['product_id']):r for r in Movement.objects.values(*fields).annotate(**{k+'_sum':Sum(k) for k in BUCKETS})}
    inbound = defaultdict(int)
    for l in Line.objects.filter(order__kind='purchase',order__status__in=OPEN_PO).select_related('order'):
        inbound[l.order.warehouse_id,l.product_id] += l.open_quantity
    rules = {(r.warehouse_id,r.product_id):r for r in StockRule.objects.all()}
    warehouses = list(Warehouse.objects.order_by('code'))
    for p in Product.objects.order_by('sku'):
        for w in warehouses:
            k = (w.pk,p.pk)
            if not (p.active and w.active) and not (k in totals or k in inbound or k in rules):
                continue
            result = {bucket:totals.get(k,{}).get(bucket+'_sum',0) for bucket in BUCKETS}
            rule = rules.get(k)
            available = result['sellable']-result['reserved']
            position = available+inbound[k]+result['transit']
            low = bool(rule and position<=rule.reorder and p.active and w.active)
            yield dict(p=p,w=w,available=available,incoming=inbound[k],rule=rule,low=low,suggested=max(0,rule.target-position) if low else 0,**result)


def today():
    return datetime.now(ZoneInfo(company().timezone)).date()


def date_bounds(params):
    zone = ZoneInfo(company().timezone)
    try:
        start = date.fromisoformat(params['start']) if params.get('start') else None
        end = date.fromisoformat(params['end']) if params.get('end') else None
        if start and end and start>end:
            raise ValueError
        return datetime.combine(start,time.min,zone) if start else None, datetime.combine(end+timedelta(days=1),time.min,zone) if end else None
    except (ValueError,OverflowError):
        raise ValidationError('Enter a valid date range.') from None


def filtered(qs, params, specs):
    for field, lookup in specs.items():
        if val := params.get(field):
            if lookup.endswith('_id'):
                if not val.isdecimal() or len(val)>18 or not val.isascii():
                    raise ValidationError('Invalid filter selection.')
            qs = qs.filter(**{lookup:val})
    return qs


def dated(qs, clock, start, end):
    if start: qs = qs.filter(**{clock+'__gte':start})
    if end: qs = qs.filter(**{clock+'__lt':end})
    return qs


def stock_match(r,f):
    return (not f.get('sku') or f['sku'].casefold() in r['p'].sku.casefold()) and (not f.get('warehouse') or f['warehouse']==str(r['w'].pk)) and (not f.get('category') or f['category'].casefold() in r['p'].category.casefold())


def local(instant):
    return instant.astimezone(ZoneInfo(company().timezone)).strftime('%Y-%m-%d %H:%M %Z')


def data(kind, params, show_cost=False):
    if kind=='stock':
        return STOCK_HEADERS, [(r['p'].sku,r['p'].name,r['p'].category,r['w'].code,r['sellable'],r['reserved'],r['available'],r['incoming'],r['damaged'],r['quarantine'],r['transit']) for r in stock_rows() if stock_match(r,params)]
    start,end = date_bounds(params)
    zone = ZoneInfo(company().timezone)
    stamp = lambda dt: dt.astimezone(zone).strftime('%Y-%m-%d %H:%M %Z')
    if kind in ('movements','valuation'):
        moves = Movement.objects.select_related('warehouse','product','event__actor','event__order')
        moves = filtered(moves,params,{'warehouse':'warehouse_id','sku':'product__sku__icontains','category':'product__category__icontains','supplier':'event__order__contact_id','customer':'event__order__contact_id','status':'event__action'})
        moves = dated(moves,'event__created',start if kind=='movements' else None,end)
        if kind=='movements':
            heads = ['Time','SKU','Warehouse','Type','Source document','Operator','Sellable Δ','Reserved Δ','Damaged Δ','Quarantine Δ','Transit Δ']
            rows = [(stamp(m.event.created),m.product.sku,m.warehouse.code,m.event.action,m.event.number,m.event.actor.username,*(getattr(m,b) for b in BUCKETS)) for m in moves.order_by('-event__created','-pk')]
            return heads,rows
        balances = defaultdict(lambda: [0,0,0,0,Decimal('0.00')])
        for m in moves:
            bucket = balances[m.product.sku,m.warehouse.code]
            changes = (m.sellable,m.damaged,m.quarantine,m.transit)
            for i, v in enumerate(changes): bucket[i]+=v
            bucket[4]+=sum(changes)*m.cost
        return ['SKU','Warehouse','Sellable','Damaged','Quarantine','In transit','Value'], [(*k,*v) for k,v in sorted(balances.items())]
    if kind in ('purchase','sales'):
        lines = Line.objects.select_related('order__warehouse','order__contact').filter(order__kind=kind)
        lines = filtered(lines,params,{'warehouse':'order__warehouse_id','sku':'sku__icontains','category':'category__icontains','supplier':'order__contact_id','customer':'order__contact_id','status':'order__status'})
        lines = dated(lines,'order__created',start,end).order_by('-order_id','sku')
        heads = ['Order','Party','Warehouse','Status','Created','Requested','SKU','Ordered','Received' if kind=='purchase' else 'Shipped','Open','Cancelled']
        if kind=='sales': heads += ['Reserved','Backordered']
        if kind=='sales' or show_cost: heads += ['Currency','Line total']
        rows = []
        for l in lines:
            o=l.order
            row=[o.number,o.contact_snapshot,o.warehouse.code,o.status,stamp(o.created),o.due or '',l.sku,l.quantity,l.completed,l.open_quantity,l.cancelled]
            if kind=='sales': row += [l.reserved,l.unallocated if o.status in OPEN_SO else 0]
            if kind=='sales' or show_cost: row += [o.currency,l.total]
            rows.append(row)
        return heads,rows
    if kind=='returns':
        events = Event.objects.select_related('source','order','warehouse').filter(action__in=('request_return','accept_return','reject_return','supplier_return')).order_by('-pk')
        if params.get('supplier') and params.get('customer'): events=events.none()
        elif params.get('supplier'): events=events.filter(order__kind='purchase')
        elif params.get('customer'): events=events.filter(order__kind='sales')
        events=filtered(events,params,{'warehouse':'warehouse_id','supplier':'order__contact_id','customer':'order__contact_id','status':'action'})
        rows=[]
        for e in dated(events,'created',start,end):
            source = e.source.source if e.action in ('accept_return','reject_return') and e.source else e.source
            items = e.source.details['items'] if e.action=='reject_return' else e.details['items']
            categories = {str(l.pk):l.category for l in e.order.lines.all()}
            for line_id,(a,b,_,sku,name) in items.items():
                if params.get('sku','').casefold() not in sku.casefold() or params.get('category','').casefold() not in categories.get(line_id,'').casefold(): continue
                rows.append((e.number,e.action,stamp(e.created),e.order.number,source.number if source else '',e.order.contact_snapshot,e.warehouse.code,sku,a,b))
        return ['Record','Type','Time','Order','Original delivery','Party','Warehouse','SKU','Sellable','Damaged'],rows
    raise ValidationError('Unknown report.')
