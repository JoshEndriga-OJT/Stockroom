from django.conf import settings
from django.db import models


class Ticket(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ONGOING = 'ongoing', 'Ongoing'
        DONE = 'done', 'Done'

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='stockroom_tickets')
    subject = models.CharField(max_length=140)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    first_response_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='stockroom_tickets_closed')

    class Meta:
        ordering = ['-updated_at','-pk']
        indexes = [models.Index(fields=['customer','status','-updated_at']), models.Index(fields=['status','-updated_at'])]
        constraints = [models.CheckConstraint(name='support_valid_ticket_state', condition=(
            models.Q(status='pending',first_response_at__isnull=True,closed_at__isnull=True,closed_by__isnull=True)
            | models.Q(status='ongoing',first_response_at__isnull=False,closed_at__isnull=True,closed_by__isnull=True)
            | models.Q(status='done',first_response_at__isnull=False,closed_at__isnull=False,closed_by__isnull=False)
        ))]

    @property
    def reference(self):
        return f'ST-{self.pk:06d}'


class Message(models.Model):
    ticket = models.ForeignKey(Ticket,on_delete=models.PROTECT,related_name='messages')
    author = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    body = models.TextField()
    internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at','pk']
