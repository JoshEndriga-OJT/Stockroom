import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Profile(models.Model):
    ROLE_CHOICES = [('customer', 'Customer'), ('agent', 'Support agent'), ('admin', 'Administrator')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='customer')
    department = models.ForeignKey('Department', null=True, blank=True, on_delete=models.SET_NULL, related_name='members')
    must_change_password = models.BooleanField(default=False)
    email_notifications = models.BooleanField(default=True)
    avatar = models.FileField(upload_to='supportdesk/avatars/', blank=True)


class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    def __str__(self): return self.name


class TicketCategory(models.Model):
    name = models.CharField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    def __str__(self): return self.name


class TicketStatus(models.Model):
    name = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_closed = models.BooleanField(default=False)

    class Meta: ordering = ['sort_order', 'name']

    def __str__(self): return self.name


class TicketPriority(models.Model):
    name = models.CharField(max_length=30, unique=True)
    slug = models.SlugField(unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta: ordering = ['sort_order', 'name']

    def __str__(self): return self.name


class Ticket(models.Model):
    number = models.CharField(max_length=24, unique=True, editable=False)
    subject = models.CharField(max_length=200)
    description = models.TextField()
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='support_tickets')
    requester_name = models.CharField(max_length=120, blank=True)
    requester_email = models.EmailField(blank=True)
    requester_phone = models.CharField(max_length=40, blank=True)
    guest_token = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    assigned_agent = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='assigned_support_tickets')
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL)
    category = models.ForeignKey(TicketCategory, on_delete=models.PROTECT)
    priority = models.ForeignKey(TicketPriority, on_delete=models.PROTECT)
    status = models.ForeignKey(TicketStatus, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    first_response_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [models.Index(fields=['status', 'updated_at']), models.Index(fields=['customer', 'updated_at'])]

    def save(self, *args, **kwargs):
        if not self.number:
            latest = Ticket.objects.order_by('-id').values_list('id', flat=True).first() or 0
            self.number = f'SD-{latest + 1:06d}'
        if not self.guest_token:
            self.guest_token = uuid.uuid4()
        super().save(*args, **kwargs)

    def __str__(self): return f'{self.number} · {self.subject}'


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='messages')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    body = models.TextField()
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ['created_at']


class TicketAttachment(models.Model):
    message = models.ForeignKey(TicketMessage, on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='supportdesk/tickets/%Y/%m/')
    uploaded_at = models.DateTimeField(auto_now_add=True)


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_notifications')
    ticket = models.ForeignKey(Ticket, null=True, blank=True, on_delete=models.CASCADE)
    message = models.CharField(max_length=255)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ['-created_at']


class CannedResponse(models.Model):
    title = models.CharField(max_length=120)
    body = models.TextField()
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class Rating(models.Model):
    ticket = models.OneToOneField(Ticket, on_delete=models.CASCADE, related_name='rating')
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    ticket = models.ForeignKey(Ticket, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ['-created_at']


class BusinessSettings(models.Model):
    singleton = models.BooleanField(default=True, unique=True)
    business_name = models.CharField(max_length=120, default='SupportDesk')
    support_email = models.EmailField(default='support@example.com')
    timezone = models.CharField(max_length=64, default='UTC')
    business_hours = models.CharField(max_length=200, default='Mon–Fri, 09:00–17:00')
    email_notifications = models.BooleanField(default=True)
