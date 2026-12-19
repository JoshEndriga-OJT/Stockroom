from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from supportdesk.models import BusinessSettings, Department, Profile, Ticket, TicketCategory, TicketPriority


class Command(BaseCommand):
    help = 'Seed SupportDesk settings, taxonomy, and documented demo accounts.'

    def handle(self, *args, **options):
        for name, slug, order in [('Low','low',1),('Medium','medium',2),('High','high',3),('Urgent','urgent',4)]: TicketPriority.objects.update_or_create(slug=slug, defaults={'name':name,'sort_order':order})
        for name in ('Technical support', 'Billing', 'Account management'):
            Department.objects.get_or_create(name=name)
        for name in ('General question', 'Technical issue', 'Billing', 'Feature request'):
            TicketCategory.objects.get_or_create(name=name)
        BusinessSettings.objects.get_or_create(singleton=True)
        User = get_user_model()
        legacy = User.objects.filter(username='customer@example.com').first()
        customer = User.objects.filter(username='user').first()
        if legacy and not customer:
            legacy.username = 'user'; legacy.email = 'user@example.com'; legacy.save(update_fields=['username', 'email']); customer = legacy
        elif legacy and customer and legacy.pk != customer.pk:
            Ticket.objects.filter(customer=legacy).update(customer=customer)
            legacy.delete()
        legacy_agent = User.objects.filter(username='agent@example.com').first()
        agent = User.objects.filter(username='agent').first()
        if legacy_agent and not agent:
            legacy_agent.username = 'agent'; legacy_agent.save(update_fields=['username']); agent = legacy_agent
        accounts = [('user','user@example.com','pass123','customer'),('agent','agent@example.com','pass123','agent'),('admin@example.com','admin@example.com','ChangeMe123!','admin')]
        for username, email, password, role in accounts:
            user, created = User.objects.get_or_create(username=username, defaults={'email':email, 'is_staff':role in ('agent','admin')})
            if created:
                user.set_password(password)
                user.save()
                profile, _ = Profile.objects.get_or_create(user=user)
                profile.role = role
                profile.must_change_password = False
                profile.save(update_fields=['role','must_change_password'])
        customer = User.objects.get(username='user')
        Profile.objects.filter(user=customer).update(role='customer', must_change_password=False)
        agent = User.objects.get(username='agent')
        agent.set_password('pass123'); agent.save(update_fields=['password'])
        Profile.objects.filter(user=agent).update(role='agent', must_change_password=False)
        self.stdout.write(self.style.SUCCESS('SupportDesk seeded. Customer login: user / pass123.'))