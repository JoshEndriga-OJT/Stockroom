from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.http import HttpResponse
import csv
from django.conf import settings
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from .forms import AgentMessageForm, CategoryForm, CannedResponseForm, DepartmentForm, MessageForm, ProfileForm, AccountCreateForm, AccountEditForm, SupportLoginForm, TicketForm
from .models import AuditLog, CannedResponse, Department, Notification, Profile, Rating, Ticket, TicketAttachment, TicketCategory, TicketMessage, TicketPriority, TicketStatus
from .forms import TicketRoutingForm


def profile(user):
    return Profile.objects.get_or_create(user=user)[0]


def is_staff(user):
    return user.is_superuser or profile(user).role in ('agent', 'admin')


def is_admin(user):
    return user.is_superuser or profile(user).role == 'admin'


def ticket_conflict(request, ticket, text):
    return render(request, 'supportdesk/ticket_conflict.html', base(request, ticket=ticket, reason=text, title='Ticket not changed'), status=409)


def notify(user, ticket, text):
    if user and user != ticket.customer or (user and user == ticket.customer and profile(user).email_notifications):
        Notification.objects.create(user=user, ticket=ticket, message=text)
        if user.email and getattr(settings, 'SUPPORTDESK_EMAIL_NOTIFICATIONS', False):
            transaction.on_commit(lambda: send_mail(f'{ticket.number} · SupportDesk update', text, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True))


def audit(actor, action, ticket=None, **details):
    AuditLog.objects.create(actor=actor, ticket=ticket, action=action, details=details)


def base(request, **context):
    context.setdefault('unread_count', Notification.objects.filter(user=request.user, read_at__isnull=True).count() if request.user.is_authenticated else 0)
    context.setdefault('current_role', ('admin' if request.user.is_superuser else profile(request.user).role) if request.user.is_authenticated else '')
    context.setdefault('local_demo', settings.DEBUG)
    return context


def landing(request):
    if request.user.is_authenticated:
        return redirect('supportdesk:dashboard')
    return render(request, 'supportdesk/landing.html', base(request, public=True))


class RateLimitedLoginView(LoginView):
    template_name = 'supportdesk/auth.html'
    extra_context = {'mode': 'Sign in'}
    authentication_form = SupportLoginForm
    next_page = '/supportdesk/dashboard/'

    def _key(self):
        return f'supportdesk-login:{self.request.META.get("REMOTE_ADDR", "unknown")}'

    def form_invalid(self, form):
        key = self._key()
        attempts = cache.get(key, 0) + 1
        cache.set(key, attempts, 300)
        if attempts > 10:
            return HttpResponse('Too many login attempts. Try again in five minutes.', status=429)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._key())
        return super().form_valid(form)


@login_required
def dashboard(request):
    qs = Ticket.objects.select_related('status', 'priority', 'category', 'customer', 'assigned_agent')
    if is_staff(request.user):
        tickets = qs
    else:
        return redirect('supportdesk:ticket_list')
    stats = {
        'total': tickets.count(),
        **{slug: tickets.filter(status__slug=slug).count() for slug in ('pending','ongoing','done')},
    }
    recent = tickets[:8]
    satisfaction = Rating.objects.filter(ticket__in=tickets).aggregate(avg=Avg('score'))['avg']
    return render(request, 'supportdesk/dashboard.html', base(request, stats=stats, recent=recent, satisfaction=satisfaction, title='Dashboard'))


@login_required
def ticket_list(request):
    qs = Ticket.objects.select_related('status', 'priority', 'category', 'customer', 'assigned_agent')
    if not is_staff(request.user): qs = qs.filter(customer=request.user)
    q = request.GET.get('q', '').strip()
    if q: qs = qs.filter(Q(number__icontains=q) | Q(subject__icontains=q) | Q(description__icontains=q))
    for key in ('status__slug', 'priority__slug', 'category_id'):
        query_key = 'status' if key == 'status__slug' else key
        value = request.GET.get(query_key)
        if value and (key != 'category_id' or (value.isascii() and value.isdecimal() and len(value)<19)):
            qs = qs.filter(**{key: value})
    page = Paginator(qs, 15).get_page(request.GET.get('page'))
    filters=request.GET.copy(); filters.pop('page',None)
    return render(request, 'supportdesk/tickets.html', base(request, tickets=page, filter_query=filters.urlencode(), categories=TicketCategory.objects.filter(active=True), statuses=TicketStatus.objects.all(), priorities=TicketPriority.objects.all(), title='Ticket queue' if is_staff(request.user) else 'My tickets'))


@login_required
@require_http_methods(['GET', 'POST'])
def ticket_create(request):
    if is_staff(request.user):
        return HttpResponse('Only customers can submit tickets.', status=403)
    form = TicketForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        uploads = request.FILES.getlist('attachments')
        if any(upload.size > 2 * 1024 * 1024 for upload in uploads):
            form.add_error(None, 'Each attachment must be under 2 MB.')
            return render(request, 'supportdesk/ticket_form.html', base(request, form=form, title='Create ticket'))
        with transaction.atomic():
            ticket = form.save(commit=False)
            ticket.customer = request.user
            ticket.status = TicketStatus.objects.get(slug='pending')
            ticket.save()
            message = TicketMessage.objects.create(ticket=ticket, author=request.user, body=ticket.description)
            for upload in uploads:
                TicketAttachment.objects.create(message=message, file=upload)
            audit(request.user, 'ticket_created', ticket, subject=ticket.subject)
            for agent in User.objects.filter(support_profile__role__in=['agent', 'admin'], is_active=True): notify(agent, ticket, f'{ticket.number} is waiting for support.')
        return redirect('supportdesk:ticket_detail', pk=ticket.pk)
    return render(request, 'supportdesk/ticket_form.html', base(request, form=form, title='Submit a support request'))


def can_view(user, ticket):
    return ticket.customer_id == user.id or is_staff(user)


@login_required
def ticket_detail(request, pk):
    ticket = get_object_or_404(Ticket.objects.select_related('customer', 'assigned_agent', 'department', 'category', 'priority', 'status'), pk=pk)
    if not can_view(request.user, ticket): raise Http404
    messages_qs = ticket.messages.select_related('author').prefetch_related('attachments')
    if not is_staff(request.user): messages_qs = messages_qs.filter(is_internal=False)
    staff = is_staff(request.user)
    return render(request, 'supportdesk/ticket_detail.html', base(request, ticket=ticket, thread=messages_qs,
        reply_form=AgentMessageForm() if staff else MessageForm(), staff=staff,
        routing_form=TicketRoutingForm(instance=ticket) if staff and not ticket.status.is_closed else None,
        canned=CannedResponse.objects.filter(active=True) if staff else CannedResponse.objects.none(),
        done_status_id=TicketStatus.objects.get(slug='done').pk if staff and ticket.status.slug == 'ongoing' else None, title=ticket.number))


@login_required
@require_http_methods(['GET', 'HEAD'])
def ticket_attachment(request, pk):
    from pathlib import PurePosixPath
    attachment = get_object_or_404(TicketAttachment.objects.select_related('message__ticket'), pk=pk)
    if not can_view(request.user, attachment.message.ticket) or (attachment.message.is_internal and not is_staff(request.user)):
        raise Http404
    try:
        stream = attachment.file.open('rb')
    except FileNotFoundError:
        raise Http404 from None
    response = FileResponse(stream, as_attachment=True, filename=PurePosixPath(attachment.file.name).name)
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@require_http_methods(['POST'])
def ticket_reply(request, pk):
    staff = is_staff(request.user)
    form = (AgentMessageForm if staff else MessageForm)(request.POST)
    with transaction.atomic():
        ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)
        if not can_view(request.user, ticket): raise Http404
        if ticket.status.is_closed:
            return ticket_conflict(request, ticket, 'Done tickets are read-only.')
        if not form.is_valid():
            messages.error(request, 'Enter a message before sending.')
            return redirect('supportdesk:ticket_detail', pk=pk)
        msg = form.save(commit=False)
        msg.ticket = ticket
        msg.author = request.user
        msg.is_internal = bool(staff and form.cleaned_data.get('is_internal'))
        msg.save()
        if not msg.is_internal:
            fields = ['updated_at']
            if staff and ticket.status.slug == 'pending':
                ticket.status = TicketStatus.objects.get(slug='ongoing')
                if not ticket.assigned_agent_id:
                    ticket.assigned_agent = request.user
                    fields.append('assigned_agent')
                fields.append('status')
                audit(request.user, 'ticket_started', ticket, previous='pending', status='ongoing')
            if staff and not ticket.first_response_at:
                ticket.first_response_at = timezone.now()
                fields.append('first_response_at')
            ticket.save(update_fields=fields)
            recipient = ticket.customer if staff else ticket.assigned_agent
            if recipient:
                notify(recipient, ticket, f'New reply on {ticket.number}.')
        audit(request.user, 'internal_note' if msg.is_internal else 'message_added', ticket)
    return redirect('supportdesk:ticket_detail', pk=pk)


@login_required
@require_http_methods(['POST'])
def ticket_update(request, pk):
    if not is_staff(request.user): return HttpResponse('Forbidden', status=403)
    with transaction.atomic():
        ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)
        if ticket.status.is_closed:
            return ticket_conflict(request, ticket, 'Done tickets are read-only.')
        done = TicketStatus.objects.get(slug='done')
        if ticket.status.slug != 'ongoing' or request.POST.get('status') != str(done.pk):
            return ticket_conflict(request, ticket, 'Only ongoing tickets can be marked Done.')
        ticket.status = done
        ticket.resolved_at = ticket.closed_at = timezone.now()
        ticket.save(update_fields=['status','resolved_at','closed_at','updated_at'])
        notify(ticket.customer, ticket, f'{ticket.number} is Done.')
        audit(request.user, 'ticket_done', ticket, previous='ongoing', status='done')
    messages.success(request, 'Ticket marked Done. The conversation is now read-only.')
    return redirect('supportdesk:ticket_detail', pk=pk)


@login_required
@require_http_methods(['POST'])
def ticket_routing(request, pk):
    if not is_staff(request.user): return HttpResponse('Forbidden', status=403)
    with transaction.atomic():
        ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)
        if ticket.status.is_closed:
            return ticket_conflict(request, ticket, 'Done tickets are read-only.')
        form = TicketRoutingForm(request.POST, instance=ticket)
        if not form.is_valid():
            return render(request, 'supportdesk/routing_errors.html', base(request, form=form, ticket=ticket, title='Check ticket details'), status=422)
        if form.changed_data:
            form.save()
            audit(request.user, 'ticket_routed', ticket, fields=form.changed_data)
    messages.success(request, 'Ticket details saved.')
    return redirect('supportdesk:ticket_detail', pk=pk)


@login_required
def notifications(request):
    if not is_staff(request.user): return HttpResponse('Forbidden', status=403)
    rows = Notification.objects.filter(user=request.user).select_related('ticket')
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return render(request, 'supportdesk/notifications.html', base(request, notifications=rows, title='Notifications'))


@login_required
@require_http_methods(['GET', 'POST'])
def profile_settings(request):
    if not is_staff(request.user): return HttpResponse('Forbidden', status=403)
    obj = profile(request.user); form = ProfileForm(request.POST or None, instance=obj, user=request.user)
    if request.method == 'POST' and form.is_valid(): form.save(); messages.success(request, 'Profile updated.'); return redirect('supportdesk:profile')
    return render(request, 'supportdesk/profile.html', base(request, form=form, title='Profile settings'))


@login_required
@require_http_methods(['GET', 'POST'])
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        updated_user = form.save()
        update_session_auth_hash(request, updated_user)
        prof = profile(request.user)
        prof.must_change_password = False
        prof.save(update_fields=['must_change_password'])
        messages.success(request, 'Password updated.')
        return redirect('supportdesk:dashboard')
    return render(request, 'supportdesk/auth.html', base(request, form=form, mode='Change password', title='Change password'))


@login_required
def reports(request):
    if not is_staff(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    qs = Ticket.objects.select_related('status', 'priority', 'category', 'assigned_agent')
    if request.GET.get('from'):
        qs = qs.filter(created_at__date__gte=request.GET['from'])
    if request.GET.get('to'):
        qs = qs.filter(created_at__date__lte=request.GET['to'])
    status_counts = list(qs.values('status__name').annotate(total=Count('id')).order_by('-total'))
    priority_counts = list(qs.values('priority__name').annotate(total=Count('id')).order_by('-total'))
    category_counts = list(qs.values('category__name').annotate(total=Count('id')).order_by('-total'))
    agent_rows = list(qs.filter(assigned_agent__isnull=False).values('assigned_agent__username').annotate(total=Count('id'), satisfaction=Avg('rating__score')).order_by('-total'))
    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="supportdesk-report.csv"'
        writer = csv.writer(response)
        writer.writerow(['Ticket', 'Subject', 'Status', 'Priority', 'Category', 'Agent', 'Created', 'Resolved'])
        for ticket in qs.order_by('created_at'):
            writer.writerow([ticket.number, ticket.subject, ticket.status.name, ticket.priority.name, ticket.category.name, ticket.assigned_agent.username if ticket.assigned_agent else '', ticket.created_at.isoformat(), ticket.resolved_at.isoformat() if ticket.resolved_at else ''])
        return response
    return render(request, 'supportdesk/reports.html', base(request, title='Reports', total=qs.count(), status_counts=status_counts, priority_counts=priority_counts, category_counts=category_counts, agent_rows=agent_rows))


@login_required
def admin_area(request):
    if not is_admin(request.user): return JsonResponse({'error': 'Forbidden'}, status=403)
    edit_type = request.GET.get('edit')
    edit_id = request.GET.get('id')
    forms_by_type = {
        'category': (CategoryForm, TicketCategory),
        'department': (DepartmentForm, Department),
        'canned': (CannedResponseForm, CannedResponse),
    }
    if edit_type not in forms_by_type: edit_type = None
    active_form = None
    if edit_type:
        form_class, model = forms_by_type[edit_type]
        instance = get_object_or_404(model, pk=edit_id) if edit_id else None
        active_form = form_class(request.POST or None, instance=instance)
        if request.method == 'POST' and active_form.is_valid():
            obj = active_form.save(commit=False)
            if edit_type == 'canned': obj.created_by = request.user if not obj.pk else obj.created_by
            obj.save(); audit(request.user, f'{edit_type}_saved'); messages.success(request, 'Administration record saved.')
            return redirect('supportdesk:admin_area')
    return render(request, 'supportdesk/admin.html', base(request, categories=TicketCategory.objects.all(), departments=Department.objects.all(), canned=CannedResponse.objects.all(), users=User.objects.select_related('support_profile'), title='Administration', active_form=active_form, edit_type=edit_type))

@login_required
@require_http_methods(['GET','POST'])
def accounts(request, pk=None):
    if not is_admin(request.user): return HttpResponse('Forbidden', status=403)
    account = get_object_or_404(User, pk=pk) if pk else None
    if account and account.is_superuser and not request.user.is_superuser:
        return HttpResponse('Forbidden', status=403)
    if account:
        form = AccountEditForm(request.POST if request.method == 'POST' else None, instance=account, lock_role=account.pk == request.user.pk or account.is_superuser)
    else:
        form = AccountCreateForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            if account:
                target = User.objects.select_for_update().get(pk=account.pk)
                if target.is_superuser and not request.user.is_superuser:
                    return HttpResponse('Forbidden', status=403)
                prof = profile(target)
                old_role = prof.role
                target.email = form.cleaned_data['email']
                target.save(update_fields=['email'])
                if target.pk != request.user.pk and not target.is_superuser:
                    prof.role = form.cleaned_data['role']
                    prof.save(update_fields=['role'])
                audit(request.user, 'account_updated', account_id=target.pk, previous_role=old_role, role=prof.role)
            else:
                target = form.save()
                prof = profile(target)
                prof.role = form.cleaned_data['role']
                prof.must_change_password = True
                prof.save(update_fields=['role','must_change_password'])
                audit(request.user, 'account_created', account_id=target.pk, role=prof.role)
        messages.success(request, 'Account saved.')
        return redirect('supportdesk:accounts')
    return render(request, 'supportdesk/accounts.html', base(request, form=form, account=account, users=User.objects.select_related('support_profile').order_by('username'), title='Accounts'))


@login_required
@require_http_methods(['POST'])
def account_access(request, pk, active):
    if not is_admin(request.user): return HttpResponse('Forbidden', status=403)
    with transaction.atomic():
        account = get_object_or_404(User.objects.select_for_update(), pk=pk)
        if account.pk == request.user.pk or account.is_superuser:
            return HttpResponse('You cannot change access for this account.', status=403)
        if account.is_active != active:
            account.is_active = active
            # Revoke stored sessions so reactivation requires a new login.
            account.save(update_fields=['is_active'])
            from django.contrib.sessions.models import Session
            for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
                if str(session.get_decoded().get('_auth_user_id')) == str(account.pk):
                    session.delete()
            audit(request.user, 'account_reactivated' if active else 'account_deactivated', account_id=account.pk)
    messages.success(request, 'Account reactivated.' if active else 'Account deactivated. Ticket history was preserved.')
    return redirect('supportdesk:accounts')