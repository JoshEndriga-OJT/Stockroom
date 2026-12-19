from django.db import migrations


def migrate_statuses(apps, schema_editor):
    Status = apps.get_model('supportdesk', 'TicketStatus')
    Ticket = apps.get_model('supportdesk', 'Ticket')
    db = schema_editor.connection.alias
    statuses = Status.objects.using(db)
    tickets = Ticket.objects.using(db)
    pending, ongoing, done = [statuses.update_or_create(slug=slug, defaults={'name':name,'sort_order':i,'is_closed':slug=='done'})[0]
        for i,(slug,name) in enumerate((('pending','Pending'),('ongoing','Ongoing'),('done','Done')),1)]
    legacy = statuses.exclude(pk__in=(pending.pk,ongoing.pk,done.pk))
    historical = tickets.filter(status_id__in=legacy.values('pk'))
    historical.filter(status__is_closed=True).update(status_id=done.pk)
    historical.filter(status__slug='open').update(status_id=ongoing.pk)
    historical.filter(first_response_at__isnull=False).update(status_id=ongoing.pk)
    historical.update(status_id=pending.pk)
    legacy.delete()


class Migration(migrations.Migration):
    dependencies = [('supportdesk','0002_ticket_guest_token_ticket_requester_email_and_more')]
    # Legacy statuses are merged; restoring their distinctions requires a backup.
    operations = [migrations.RunPython(migrate_statuses)]
