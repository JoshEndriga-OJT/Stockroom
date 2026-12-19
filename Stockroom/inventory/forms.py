from django import forms
from django.contrib.auth import get_user_model, password_validation
from .models import Company, Contact, Product, StockRule, SupplierItem, Tax, Warehouse
from .services import ROLES

CATALOG = {
    'products': ('Products', Product, ('sku','barcode','name','description','category','unit','cost','price','tax','active'), ('Purchasing',)),
    'suppliers': ('Suppliers',Contact,('name','contact_name','email','phone','billing_address','shipping_address','active'),('Purchasing',)),
    'customers': ('Customers',Contact,('name','contact_name','email','phone','billing_address','shipping_address','active'),('Sales',)),
    'warehouses':('Warehouses',Warehouse,('code','name','address','active'),()),
    'taxes':('Tax rates',Tax,('name','rate'),()),
    'supplier-items':('Supplier catalog',SupplierItem,('supplier','product','supplier_code','price','lead_days'),('Purchasing',)),
    'stock-rules':('Reorder rules',StockRule,('warehouse','product','reorder','target'),('Purchasing','Manager')),
    'company':('Company settings',Company,('name','currency','timezone','purchase_prefix','sales_prefix','event_prefix','require_purchase_approval'),()),
}


def model_form(section, *args, **kwargs):
    _,model,fields,_=CATALOG[section]
    form_class=forms.modelform_factory(model, fields=fields)
    form=form_class(*args,**kwargs)
    if section=='company':
        form.fields['currency'].help_text='ISO-style three-letter code. Set before posting any stock or orders.'
    if section=='products':
        form.fields['cost'].help_text='Standard cost is locked after the first posted stock movement for this product.'
    return form


class AccountForm(forms.Form):
    username=forms.CharField(max_length=150)
    email=forms.EmailField(required=False)
    password=forms.CharField(widget=forms.PasswordInput,required=False,strip=False,help_text='Required for new accounts; blank leaves the current password unchanged.')
    roles=forms.MultipleChoiceField(choices=[(r,r) for r in ROLES],widget=forms.CheckboxSelectMultiple,required=False,help_text='Customer is a standalone role with no inventory or staff access. Agent grants ticket queue access; assign additional inventory roles only if needed.')
    active=forms.BooleanField(required=False,initial=True)

    def __init__(self,*args,account=None,**kwargs):
        self.account=account
        super().__init__(*args,**kwargs)
        if account:
            self.initial.update(username=account.username,email=account.email,active=account.is_active,roles=list(account.groups.values_list('name',flat=True)))

    def clean_username(self):
        value=self.cleaned_data['username']
        get_user_model()._meta.get_field('username').run_validators(value)
        if get_user_model().objects.filter(username__iexact=value).exclude(pk=getattr(self.account,'pk',None)).exists():
            raise forms.ValidationError('That username is already in use.')
        return value

    def clean(self):
        data=super().clean()
        roles=data.get('roles',[])
        if 'Customer' in roles and (len(roles)>1 or (self.account and self.account.is_superuser)):
            self.add_error('roles','Customer accounts must not have other roles or administrator privileges.')
        password=data.get('password')
        if password:
            candidate=get_user_model()(username=data.get('username',''),email=data.get('email',''))
            try: password_validation.validate_password(password,candidate)
            except forms.ValidationError as exc: self.add_error('password',exc)
        elif not self.account:
            self.add_error('password','Enter a strong password for the new account.')
        return data
