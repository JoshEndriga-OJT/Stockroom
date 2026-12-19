from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from . import access
from .forms import ReplyForm, StaffReplyForm, TicketForm
from .models import Message, Ticket


def visible(user):
    if access.staff(user):
        return Ticket.objects.all()
    if access.customer(user):
        return Ticket.objects.filter(customer=user)
    raise PermissionDenied


@login_required
def queue(request):
    tickets = visible(request.user).select_related('customer')
    status = request.GET.get('status','')
    if status in Ticket.Status.values:
        tickets = tickets.filter(status=status)
    else:
        status = ''
    pager = Paginator(tickets,25).get_page(request.GET.get('page',1))
    return render(request,'support/queue.html',{'active':'support','title':'Ticket queue' if access.staff(request.user) else 'My tickets',
        'pager':pager,'statuses':Ticket.Status.choices,'status':status,'query':f'status={status}'})


@login_required
@require_http_methods(['GET','POST'])
def create(request):
    if not access.customer(request.user):
        raise PermissionDenied
    form = TicketForm(request.POST if request.method=='POST' else None)
    if request.method=='POST' and form.is_valid():
        with transaction.atomic():
            ticket = Ticket.objects.create(customer=request.user,subject=form.cleaned_data['subject'])
            Message.objects.create(ticket=ticket,author=request.user,body=form.cleaned_data['body'])
        return redirect('support:detail',pk=ticket.pk)
    return render(request,'support/new.html',{'title':'Submit a ticket','active':'support','form':form})


def show(request,ticket,*,form=None,error=None,status=200):
    staff = access.staff(request.user)
    thread = ticket.messages.select_related('author')
    if not staff:
        thread = thread.filter(internal=False)
    return render(request,'support/detail.html',{'active':'support','title':ticket.reference,'ticket':ticket,
        'thread':thread,'form':form if form is not None else (StaffReplyForm() if staff else ReplyForm()),'error':error},status=status)


@login_required
def detail(request,pk):
    return show(request,get_object_or_404(visible(request.user).select_related('customer','closed_by'),pk=pk))


@login_required
@require_POST
@transaction.atomic
def reply(request,pk):
    # PostgreSQL locks this ticket row; local SQLite starts an IMMEDIATE transaction.
    ticket = get_object_or_404(visible(request.user).select_for_update(),pk=pk)
    if ticket.status == Ticket.Status.DONE:
        return show(request,ticket,error='Done tickets are read-only.',status=409)
    staff = access.staff(request.user)
    form = (StaffReplyForm if staff else ReplyForm)(request.POST)
    if not form.is_valid():
        return show(request,ticket,form=form,status=422)
    internal = bool(staff and form.cleaned_data.get('internal'))
    Message.objects.create(ticket=ticket,author=request.user,body=form.cleaned_data['body'],internal=internal)
    fields = ['updated_at'] if not internal else []
    if not internal and staff and ticket.status == Ticket.Status.PENDING:
        ticket.status = Ticket.Status.ONGOING
        ticket.first_response_at = timezone.now()
        fields += ['status','first_response_at']
    if fields:
        ticket.save(update_fields=fields)
    return redirect('support:detail',pk=pk)


@login_required
@require_POST
@transaction.atomic
def done(request,pk):
    if not access.staff(request.user):
        raise PermissionDenied
    ticket = get_object_or_404(Ticket.objects.select_for_update(),pk=pk)
    if ticket.status != Ticket.Status.ONGOING:
        error = 'Done tickets are read-only.' if ticket.status == Ticket.Status.DONE else 'Send a public reply before marking this ticket Done.'
        return show(request,ticket,error=error,status=409)
    ticket.status = Ticket.Status.DONE
    ticket.closed_at = timezone.now()
    ticket.closed_by = request.user
    ticket.save(update_fields=['status','closed_at','closed_by','updated_at'])
    messages.success(request,'Ticket marked Done.')
    return redirect('support:detail',pk=pk)
