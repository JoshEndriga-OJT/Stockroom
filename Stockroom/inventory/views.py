import csv
import io
from uuid import uuid4
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from . import forms, reporting as r, services as svc
from .models import Company, Contact, Event, Line, Movement, Order, Product, Warehouse

ACTIONS = {'submit':'Submit for approval','approve':'Approve purchase','order':'Mark ordered','receive':'Post receipt','close':'Close outstanding balance','cancel':'Cancel unshipped / outstanding units','supplier_return':'Post supplier return','confirm':'Confirm and reserve','pick':'Start picking','allocate':'Allocate backorders','ship':'Post shipment','request_return':'Request customer return','accept_return':'Accept customer return','reject_return':'Reject customer return','opening':'Post opening balance','adjust':'Post adjustment','count':'Record cycle count','approve_count':'Approve cycle count','dispatch':'Dispatch transfer','transfer_receive':'Receive transfer'}


def context(request, **values):
    return {'company':svc.company(),'cost':svc.can(request.user,svc.COST),'is_admin':svc.can(request.user,()),'can_purchase':svc.can(request.user,svc.PURCHASE),**values}


def page(request, template, **values):
    return render(request,template,context(request,**values))


def paginate(request, rows):
    pager=Paginator(rows,25).get_page(request.GET.get('page',1))
    params=request.GET.copy(); params.pop('page',None)
    return pager,params.urlencode()


def csv_response(name, heads, rows):
    response=HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition']=f'attachment; filename="{name}.csv"'
    def cell(value):
        if isinstance(value,str) and (value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n'))):
            return "'"+value
        return value
    writer=csv.writer(response)
    writer.writerow(heads)
    writer.writerows([cell(v) for v in row] for row in rows)
    return response


def report_filters(request):
    return {'warehouses':Warehouse.objects.order_by('code'),'suppliers':Contact.objects.filter(kind='supplier').order_by('name'),'customers':Contact.objects.filter(kind='customer').order_by('name')}


@login_required
def dashboard(request):
    from support.access import customer, staff
    if not svc.can(request.user) and (customer(request.user) or staff(request.user)):
        return redirect('support:queue')
    svc.require(request.user)
    low=[i for i in r.stock_rows() if i['low']]
    inbound=Order.objects.filter(kind='purchase',status__in=r.OPEN_PO)
    sales=Order.objects.filter(kind='sales',status__in=r.OPEN_SO)
    backorders=Line.objects.filter(order__in=sales).select_related('order','order__warehouse')
    backorders=[l for l in backorders if l.unallocated>0]
    overdue=inbound.filter(due__lt=r.today()).order_by('due')
    recent=Movement.objects.select_related('event','warehouse','product').order_by('-pk')[:12]
    return page(request,'dashboard.html',title='Operations dashboard',active='dashboard',low=low[:12],inbound=inbound.select_related('contact','warehouse').order_by('due')[:8],sales=sales.select_related('contact','warehouse').order_by('-pk')[:8],backorders=backorders[:8],overdue=overdue[:8],recent=recent,counts=[('Low stock',len(low),'#low'),('Incoming orders',inbound.count(),'#incoming'),('Overdue POs',overdue.count(),'#overdue'),('Unfulfilled orders',sales.count(),'#sales'),('Backordered units',sum(l.unallocated for l in backorders),'#backorders')])


@login_required
def inventory(request):
    svc.require(request.user)
    rows=[x for x in r.stock_rows() if r.stock_match(x,request.GET)]
    if request.GET.get('low')=='1': rows=[x for x in rows if x['low']]
    pager,qs=paginate(request,rows)
    actions=[(a,ACTIONS[a]) for a in ('opening','adjust','count','dispatch') if svc.can(request.user,svc.STOCK_ROLES[a])]
    pending=[]
    for e in Event.objects.filter(action__in=('dispatch','count')).select_related('warehouse','destination').order_by('-pk'):
        done='transfer_receive' if e.action=='dispatch' else 'approve_count'
        if not e.followups.filter(action=done).exists(): pending.append((e,done if svc.can(request.user,svc.STOCK_ROLES[done]) else ''))
    return page(request,'inventory.html',title='Inventory',active='inventory',pager=pager,query=qs,actions=actions,pending=pending,**report_filters(request))


@login_required
@require_http_methods(['GET','POST'])
def stock_form(request, action, source_id=None):
    if action not in svc.STOCK_ROLES: raise Http404
    svc.require(request.user,svc.STOCK_ROLES[action])
    source=get_object_or_404(Event,pk=source_id) if source_id else None
    if action in ('approve_count','transfer_receive') and (not source or source.action!=('count' if action=='approve_count' else 'dispatch')): raise Http404
    if action not in ('approve_count','transfer_receive') and source: raise Http404
    error=None; values=request.POST if request.method=='POST' else request.GET
    if request.method=='POST':
        try:
            warehouse=(source.destination_id if action=='transfer_receive' else source.warehouse_id) if source else request.POST.get('warehouse')
            product=source.details['product'] if source else request.POST.get('product')
            reason=' · '.join(v.strip() for v in (request.POST.get('code',''),request.POST.get('reason','')) if v.strip())
            event=svc.stock_action(request.user,action,request.POST.get('key'),warehouse,product,request.POST.get('sellable') or 0,request.POST.get('damaged') or 0,reason,destination_id=request.POST.get('destination') or None,source_id=source_id,quarantine=request.POST.get('quarantine') or 0)
            return redirect('event',pk=event.pk)
        except ValidationError as e: error=' '.join(e.messages)
    return page(request,'stock_form.html',title=ACTIONS[action],active='inventory',action=action,source=source,products=Product.objects.order_by('sku'),warehouses=Warehouse.objects.order_by('code'),values=values,error=error,key=request.POST.get('key') or str(uuid4()))


def order_setup(user, kind, has_warehouse, has_contact, has_product):
    contact = 'supplier' if kind == 'purchase' else 'customer'
    requirements = [
        (has_warehouse,'warehouses','warehouse','an administrator'),
        (has_product,'products','product','purchasing or an administrator'),
        (has_contact,contact+'s',contact,'an administrator'),
    ]
    return [(label, reverse('catalog_new',kwargs={'section':section})+'?order_setup='+kind if svc.can(user,forms.CATALOG[section][3]) else None, owner)
            for present,section,label,owner in requirements if not present]


@login_required
def orders(request,kind):
    if kind not in svc.ORDER_ROLES: raise Http404
    svc.require(request.user)
    rows=Order.objects.filter(kind=kind).select_related('warehouse','contact').order_by('-pk')
    if term:=request.GET.get('q'):
        rows=rows.filter(Q(number__icontains=term)|Q(contact_snapshot__icontains=term)|Q(lines__sku__icontains=term)).distinct()
    if status:=request.GET.get('status'): rows=rows.filter(status=status)
    warehouse = request.GET.get('warehouse','')
    if warehouse.isascii() and warehouse.isdecimal() and len(warehouse)<=18:
        rows=rows.filter(warehouse_id=int(warehouse))
    pager,qs=paginate(request,rows)
    can_create=svc.can(request.user,svc.PURCHASE if kind=='purchase' else svc.SALES)
    setup=order_setup(request.user,kind,Warehouse.objects.filter(active=True).exists(),Contact.objects.filter(active=True,kind='supplier' if kind=='purchase' else 'customer').exists(),Product.objects.filter(active=True).exists()) if can_create else []
    return page(request,'orders.html',title='Purchase orders' if kind=='purchase' else 'Sales orders',active=kind,kind=kind,pager=pager,query=qs,can_create=can_create,setup=setup,warehouses=Warehouse.objects.order_by('code'),statuses=Order.objects.filter(kind=kind).order_by('status').values_list('status',flat=True).distinct())


@login_required
@require_http_methods(['GET','POST'])
def order_form(request,kind=None,pk=None):
    order=get_object_or_404(Order,pk=pk) if pk else None
    kind=order.kind if order else kind
    if kind not in svc.ORDER_ROLES: raise Http404
    svc.require(request.user,svc.PURCHASE if kind=='purchase' else svc.SALES)
    if order and order.status!='draft': raise PermissionDenied('Only drafts can be edited.')
    err=None
    warehouses=Warehouse.objects.filter(active=True).order_by('code')
    contacts=Contact.objects.filter(active=True,kind='supplier' if kind=='purchase' else 'customer').order_by('name')
    products=list(Product.objects.filter(active=True).order_by('sku'))
    setup=order_setup(request.user,kind,warehouses.exists(),contacts.exists(),bool(products))
    if setup and not order:
        return render(request,'order_setup.html',context(request,title='New '+kind+' order',active=kind,kind=kind,setup=setup),status=422 if request.method=='POST' else 200)
    known={p.pk:p for p in products}
    if request.method=='POST':
        arrays=[request.POST.getlist(k) for k in ('product','quantity','price','discount')]
        rows=[v for v in zip(*arrays) if any(v)]
        values=request.POST
        try:
            svc.check(len({len(a) for a in arrays})==1 and len(arrays[0])<=100,'Invalid order lines.')
            saved=svc.create_order(request.user,kind,values.get('warehouse'),values.get('contact'),values.get('due',''),values.get('notes',''),rows,existing_id=pk)
            return redirect('order',pk=saved.pk)
        except ValidationError as e: err=' '.join(e.messages)
    elif order:
        values={'warehouse':order.warehouse_id,'contact':order.contact_id,'due':order.due,'notes':order.notes}
        rows=[(l.product_id,l.quantity,l.price,l.discount) for l in order.lines.all()]
    else:
        values=request.GET.copy()
        rows=[]
        pid=request.GET.get('product','')
        if pid.isascii() and pid.isdecimal() and len(pid)<19 and int(pid) in known and kind=='purchase':
            suggestions=[s for s in r.stock_rows() if s['p'].pk==int(pid) and str(s['w'].pk)==request.GET.get('warehouse') and s['suggested']]
            if suggestions: rows=[(pid,suggestions[0]['suggested'],'','')]
    lines=[dict(product=str(p),quantity=q,price=price,discount=d) for p,q,price,d in (rows or [('', '', '', '')])]
    choices=[{'id':p.pk,'sku':p.sku,'name':p.name,'barcode':p.barcode or ''} for p in products]
    return page(request,'order_form.html',title=('Edit draft' if order else 'New '+kind+' order'),active=kind,kind=kind,order=order,values=values,lines=lines,warehouses=warehouses,contacts=contacts,products=products,choices=choices,error=err)


def order_actions(user, order):
    state=order.status
    allowed={
        'purchase':{'draft':['submit','cancel']+(['order'] if not order.approval_required else []),'pending':['approve','cancel'],'approved':['order','cancel'],'ordered':['receive','close','cancel'],'partial':['receive','close']},
        'sales':{'draft':['confirm','cancel'],'confirmed':['pick','allocate','cancel'],'picking':['ship','allocate','cancel'],'partial':['ship','allocate','cancel']},
    }[order.kind].get(state,[])
    return [(a,ACTIONS[a]) for a in allowed if svc.can(user,svc.ORDER_ROLES[order.kind][a])]


@login_required
def order(request,pk):
    svc.require(request.user)
    doc=get_object_or_404(Order.objects.select_related('warehouse','contact'),pk=pk)
    printable=request.GET.get('print','')
    if printable not in ('','order','pick'): raise Http404
    events=[]
    for e in doc.events.select_related('actor','source').order_by('-pk'):
        extras=[]
        if e.action=='receive': extras=['supplier_return']
        if e.action=='ship': extras=['request_return']
        if e.action=='request_return' and not e.followups.filter(action__in=('accept_return','reject_return')).exists(): extras=['accept_return','reject_return']
        events.append((e,[(a,ACTIONS[a]) for a in extras if svc.can(request.user,svc.ORDER_ROLES[doc.kind][a])]))
    lines=list(doc.lines.all())
    return page(request,'order.html',title=doc.number,active=doc.kind,doc=doc,lines=lines,actions=order_actions(request.user,doc),history=events,printable=printable,total=sum(l.total for l in lines),can_edit=doc.status=='draft' and svc.can(request.user,svc.PURCHASE if doc.kind=='purchase' else svc.SALES))


@login_required
@require_http_methods(['GET','POST'])
def action_form(request,pk,action,source_id=None):
    doc=get_object_or_404(Order,pk=pk)
    if action not in svc.ORDER_ROLES[doc.kind]: raise Http404
    svc.require(request.user,svc.ORDER_ROLES[doc.kind][action])
    source=get_object_or_404(Event,pk=source_id,order=doc) if source_id else None
    has_lines=action in ('receive','ship','supplier_return','request_return','accept_return')
    has_secondary=action in ('receive','supplier_return','request_return','accept_return')
    reason_required=action in ('cancel','close','request_return','supplier_return','reject_return')
    error=None; lines=[]
    for line in doc.lines.select_related('product'):
        source_pair=svc.source_items(source,line) if source else None
        if source_pair and not sum(source_pair[:2]): continue
        value_a=request.POST.get('a_'+str(line.pk),source_pair[0] if source_pair and action=='accept_return' else '')
        value_b=request.POST.get('b_'+str(line.pk),source_pair[1] if source_pair and action=='accept_return' else '')
        lines.append((line,value_a,value_b,source_pair))
    if request.method=='POST':
        items={l.pk:(a or 0,b or 0) for l,a,b,_ in lines} if has_lines else {}
        try:
            event=svc.order_action(request.user,pk,action,request.POST.get('key'),items,source_id=source_id,reason=request.POST.get('reason',''),carrier=request.POST.get('carrier',''),tracking=request.POST.get('tracking',''))
            return redirect('event',pk=event.pk)
        except ValidationError as e: error=' '.join(e.messages)
    return page(request,'action.html',title=ACTIONS[action],active=doc.kind,doc=doc,source=source,action=action,has_lines=has_lines,has_secondary=has_secondary,reason_required=reason_required,lines=lines,error=error,key=request.POST.get('key') or str(uuid4()))


@login_required
def event(request,pk):
    svc.require(request.user)
    obj=get_object_or_404(Event.objects.select_related('order','actor','warehouse','destination','source'),pk=pk)
    if obj.details.get('record'): svc.require(request.user,())
    audit_details=obj.details if obj.details.get('record') else obj.details.get('draft_changes') if (obj.order and (obj.order.kind=='sales' or svc.can(request.user,svc.COST))) else None
    return page(request,'event.html',title=obj.number,active=obj.order.kind if obj.order else 'inventory',event=obj,label=ACTIONS.get(obj.action,obj.action.replace('_',' ').title()),items=obj.details.get('items',{}).values(),moves=obj.movements.select_related('warehouse','product'),printable=request.GET.get('print')=='1',audit_details=audit_details)


@login_required
def reports(request):
    svc.require(request.user)
    kind=request.GET.get('type','stock')
    if kind not in r.REPORTS: raise Http404
    if kind=='valuation': svc.require(request.user,svc.COST)
    exporting=request.GET.get('export')=='1'
    if exporting: svc.require(request.user,('Manager',))
    report_types=[(k,v) for k,v in r.REPORTS.items() if k!='valuation' or svc.can(request.user,svc.COST)]
    fields=['warehouse','sku','category']
    if kind in ('movements','purchase','sales','returns'): fields+=['start','end','status']
    if kind=='valuation': fields+=['end']
    if kind in ('purchase','returns'): fields+=['supplier']
    if kind in ('sales','returns'): fields+=['customer']
    params={k:request.GET.get(k,'') for k in fields}
    try: heads,rows=r.data(kind,params,svc.can(request.user,svc.COST))
    except ValidationError as exc: return HttpResponse(' '.join(exc.messages),status=400,content_type='text/plain')
    if exporting: return csv_response(kind,heads,rows)
    pager,qs=paginate(request,rows)
    map_specs={'movements':[(4,Event,'event')],'returns':[(0,Event,'event'),(3,Order,'order'),(4,Event,'event')],'purchase':[(0,Order,'order')],'sales':[(0,Order,'order')]}.get(kind,[])
    links={}
    for index,model,route in map_specs:
        for number,pk in model.objects.filter(number__in={row[index] for row in pager}).values_list('number','pk'):
            links[index,number]=reverse(route,kwargs={'pk':pk})
    table=[[(value,links.get((i,value))) for i,value in enumerate(row)] for row in pager]
    return page(request,'reports.html',title='Reports',active='reports',kind=kind,report_types=report_types,fields=fields,headers=heads,pager=pager,table=table,query=qs,count=len(rows),can_export=svc.can(request.user,('Manager',)),**report_filters(request))


def catalog_queryset(section):
    _,model,_,_=forms.CATALOG[section]
    rows=model.objects.all()
    if section in ('suppliers','customers'): rows=rows.filter(kind=section[:-1])
    return rows.order_by('pk')


def catalog_columns(section):
    return {'products':['sku','name','category','barcode','unit','price','cost','active'],'suppliers':['name','contact_name','email','phone','active'],'customers':['name','contact_name','email','phone','active'],'warehouses':['code','name','address','active'],'taxes':['name','rate'],'supplier-items':['supplier','product','supplier_code','price','lead_days'],'stock-rules':['warehouse','product','reorder','target']}[section]


def display(obj, fields):
    return ['Active' if value is True else 'Archived' if value is False else '' if value is None else value if isinstance(value,(str,int,float)) else str(value) for value in (getattr(obj,f) for f in fields)]


@login_required
def catalog(request,section):
    if section not in forms.CATALOG or section=='company': raise Http404
    title,_,fields,roles=forms.CATALOG[section]
    svc.require(request.user,svc.COST if section=='supplier-items' else () if section=='taxes' else svc.READ)
    rows=catalog_queryset(section)
    if q:=request.GET.get('q'):
        lookups={'products':['sku','name','category','barcode'],'suppliers':['name','email','contact_name'],'customers':['name','email','contact_name'],'warehouses':['code','name'],'taxes':['name'],'supplier-items':['supplier__name','product__sku','supplier_code'],'stock-rules':['warehouse__code','product__sku']}[section]
        predicate=Q()
        for f in lookups: predicate|=Q(**{f+'__icontains':q})
        rows=rows.filter(predicate)
    if 'active' in fields and request.GET.get('status') in ('active','archived'): rows=rows.filter(active=request.GET['status']=='active')
    if section=='products' and request.GET.get('category'): rows=rows.filter(category__icontains=request.GET['category'])
    cols=[f for f in catalog_columns(section) if f!='cost' or svc.can(request.user,svc.COST)]
    if request.GET.get('export')=='1':
        svc.require(request.user,('Manager',))
        export_fields=[f for f in fields]
        return csv_response(section,export_fields,([getattr(o,f+'_id',None) if f=='tax' else getattr(o,f) for f in export_fields] for o in rows))
    pager,qs=paginate(request,rows)
    return page(request,'catalog.html',title=title,active=section,section=section,columns=[f.replace('_',' ').title() for f in cols],rows=[(o,display(o,cols)) for o in pager],pager=pager,query=qs,can_edit=svc.can(request.user,roles),can_export=svc.can(request.user,('Manager',)),has_active='active' in fields,can_import=section in ('products','customers','suppliers') and svc.can(request.user,roles))


def form_save(section,form,user):
    obj=form.save(commit=False)
    original=type(obj).objects.filter(pk=obj.pk).first() if obj.pk else None
    if section=='products' and original and original.cost!=obj.cost and Movement.objects.filter(product=original).exists():
        raise ValidationError('Standard cost cannot change after the first stock movement. The retained cost is used in valuation.')
    if section=='company' and original and original.currency!=obj.currency and (Order.objects.exists() or Movement.objects.exists()):
        raise ValidationError('Currency cannot change after orders or stock have been recorded.')
    if section in ('suppliers','customers'): obj.kind=section[:-1]
    obj.save()
    before={f:str(getattr(original,f)) for f in form.fields} if original else {}
    after={f:str(getattr(obj,f)) for f in form.fields}
    svc.audit(user,'update_record' if original else 'create_record',section,obj.pk,{'before':{k:v for k,v in before.items() if v!=after[k]},'after':{k:v for k,v in after.items() if before.get(k)!=v}})
    return obj


@login_required
@require_http_methods(['GET','POST'])
def catalog_edit(request,section,pk=None):
    if section not in forms.CATALOG: raise Http404
    title,_,_,roles=forms.CATALOG[section]; svc.require(request.user,roles)
    setup_kind=request.GET.get('order_setup')
    setup_sections={'purchase':('warehouses','products','suppliers'),'sales':('warehouses','products','customers')}
    if pk or section not in setup_sections.get(setup_kind,()) or not svc.can(request.user,svc.PURCHASE if setup_kind=='purchase' else svc.SALES):
        setup_kind=None
    obj=get_object_or_404(catalog_queryset(section),pk=pk) if pk else svc.company() if section=='company' else None
    form=forms.model_form(section,request.POST if request.method=='POST' else None,instance=obj)
    if request.method=='POST':
        try:
            with transaction.atomic():
                svc.lock_writes()
                if form.is_valid():
                    form_save(section,form,request.user)
                    messages.success(request,'Record saved.')
                    if setup_kind:
                        return redirect('order_new',kind=setup_kind)
                    return redirect('settings' if section=='company' else 'catalog',**({} if section=='company' else {'section':section}))
        except (ValidationError,IntegrityError) as exc:
            form.add_error(None,exc if isinstance(exc,ValidationError) else 'This conflicts with an existing record or a field constraint.')
    history=Order.objects.filter(contact=obj).order_by('-pk')[:30] if isinstance(obj,Contact) and obj.pk else []
    return page(request,'record.html',title=title if section=='company' else ('Edit ' if obj else 'Add to ')+title.lower(),active='settings' if section=='company' else section,form=form,history=history,section=section,setup_kind=setup_kind)


@login_required
@require_http_methods(['GET','POST'])
def catalog_import(request,section):
    if section not in ('products','suppliers','customers'): raise Http404
    title,_,fields,roles=forms.CATALOG[section]; svc.require(request.user,roles)
    errors=[]
    if request.method=='POST':
        try:
            upload=request.FILES.get('file')
            svc.check(upload and upload.size<=1_000_000,'Choose a CSV file under 1 MB.')
            reader=csv.DictReader(io.StringIO(upload.read().decode('utf-8-sig')),strict=True)
            svc.check(reader.fieldnames and len(set(reader.fieldnames))==len(reader.fieldnames) and not (set(reader.fieldnames)-set(fields)),'CSV has unrecognized or duplicate columns.')
            required={'sku','name'} if section=='products' else {'name'}
            svc.check(required<=set(reader.fieldnames),'Missing required columns: '+', '.join(sorted(required)))
            with transaction.atomic():
                svc.lock_writes()
                total=0
                for row in reader:
                    total+=1
                    svc.check(total<=500,'Import up to 500 rows at a time.')
                    if None in row or None in row.values(): errors.append(f'Row {reader.line_num}: wrong number of columns'); continue
                    defaults={'active':'true','cost':'0','price':'0','unit':'each'}
                    values={f:row.get(f,defaults.get(f,'')) for f in fields}
                    valid_bool=values['active'].strip().lower()
                    if valid_bool not in ('true','false','1','0','yes','no','active','archived'):
                        errors.append(f'Row {reader.line_num}: active must be true or false'); continue
                    values['active']=valid_bool in ('true','1','yes','active')
                    form=forms.model_form(section,values)
                    if not form.is_valid():
                        errors.append(f'Row {reader.line_num}: '+ '; '.join(f'{f}: {", ".join(err)}' for f,err in form.errors.items())); continue
                    try:
                        with transaction.atomic(): form_save(section,form,request.user)
                    except (ValidationError,IntegrityError): errors.append(f'Row {reader.line_num}: conflicts with an existing record or constraint.')
                svc.check(total>0,'The CSV has no data rows.')
                if errors: transaction.set_rollback(True)
            if not errors:
                messages.success(request,f'Imported {total} records.')
                return redirect('catalog',section=section)
        except (ValidationError,UnicodeError,csv.Error) as exc:
            errors.append(' '.join(exc.messages) if isinstance(exc,ValidationError) else 'Invalid UTF-8 CSV file.')
    return page(request,'import.html',title='Import '+title.lower(),section=section,errors=errors,fields=', '.join(fields),active=section)


@login_required
def contact(request,section,pk):
    if section not in ('suppliers','customers'): raise Http404
    svc.require(request.user)
    obj=get_object_or_404(catalog_queryset(section),pk=pk)
    pager,qs=paginate(request,Order.objects.filter(contact=obj).select_related('warehouse').order_by('-pk'))
    return page(request,'contact.html',title=obj.name,active=section,section=section,obj=obj,pager=pager,query=qs,can_edit=svc.can(request.user,forms.CATALOG[section][3]))


@login_required
def settings(request):
    svc.require(request.user,())
    return page(request,'settings.html',title='Settings',active='settings',accounts=get_user_model().objects.prefetch_related('groups').order_by('username'),audit=Event.objects.select_related('actor').order_by('-pk')[:30])


@login_required
@require_http_methods(['GET','POST'])
def account(request,pk=None):
    svc.require(request.user,())
    obj=get_object_or_404(get_user_model(),pk=pk) if pk else None
    if obj and obj.is_superuser and not request.user.is_superuser: raise PermissionDenied
    form=forms.AccountForm(request.POST if request.method=='POST' else None,account=obj)
    if request.method=='POST' and form.is_valid():
        values=form.cleaned_data
        if obj and obj.pk==request.user.pk and (not values['active'] or (not obj.is_superuser and 'Admin' not in values['roles'])):
            form.add_error(None,'You cannot disable your own account or remove your own administrator role.')
        else:
            with transaction.atomic():
                svc.lock_writes()
                target=obj or get_user_model()()
                before={'username':target.username,'email':target.email,'active':target.is_active,'roles':list(target.groups.values_list('name',flat=True))} if target.pk else {}
                target.username=values['username']; target.email=values['email']; target.is_active=values['active']
                if values['password']: target.set_password(values['password'])
                target.save()
                target.groups.set([Group.objects.get_or_create(name=role)[0] for role in values['roles']])
                if before.get('active') and not target.is_active:
                    from django.contrib.sessions.models import Session
                    from django.utils import timezone
                    keys = [session.pk for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator()
                            if str(session.get_decoded().get('_auth_user_id')) == str(target.pk)]
                    Session.objects.filter(pk__in=keys).delete()
                svc.audit(request.user,'update_account' if obj else 'create_account','user',target.pk,{'before':before,'after':{k:values[k] for k in ('username','email','active','roles')},'password_changed':bool(values['password'])})
            if target.pk==request.user.pk and values['password']:
                from django.contrib.auth import update_session_auth_hash
                update_session_auth_hash(request,target)
            return redirect('settings')
    return page(request,'record.html',title='Edit user' if obj else 'Add user',active='settings',form=form)
