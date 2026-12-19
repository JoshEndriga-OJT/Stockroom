from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.forms import AuthenticationForm
from .models import CannedResponse, Department, Ticket, TicketCategory, TicketMessage, Rating, Profile


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    class Meta:
        model = get_user_model()
        fields = ('username', 'email', 'password1', 'password2')


class SupportLoginForm(AuthenticationForm):
    username = forms.CharField(label='Email or username', widget=forms.TextInput(attrs={'autocomplete': 'username'}))


class TicketForm(forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ('subject', 'description', 'category', 'priority', 'department')
        widgets = {'description': forms.Textarea(attrs={'rows': 7})}


class GuestTicketForm(forms.ModelForm):
    requester_name = forms.CharField(label='Your name')
    requester_email = forms.EmailField(label='Email address')
    requester_phone = forms.CharField(label='Phone number', required=False)

    class Meta:
        model = Ticket
        fields = ('requester_name', 'requester_email', 'requester_phone', 'subject', 'description', 'category', 'priority', 'department')
        widgets = {'description': forms.Textarea(attrs={'rows': 7})}


class MessageForm(forms.ModelForm):
    class Meta:
        model = TicketMessage
        fields = ('body',)
        widgets = {'body': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Write your reply…'})}


class AgentMessageForm(MessageForm):
    is_internal = forms.BooleanField(required=False, label='Private internal note')


class TicketRoutingForm(forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ('assigned_agent','department','category','priority')

    def __init__(self, *args, **kwargs):
        from django.db.models import Q
        super().__init__(*args, **kwargs)
        staff = Q(is_active=True) & (Q(support_profile__role__in=('agent','admin')) | Q(is_superuser=True))
        self.fields['assigned_agent'].queryset = get_user_model().objects.filter(staff).order_by('username')


class RatingForm(forms.ModelForm):
    class Meta:
        model = Rating
        fields = ('score', 'comment')
        widgets = {'score': forms.Select(choices=[(i, f'{i} / 5') for i in range(1, 6)])}


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(required=False)
    last_name = forms.CharField(required=False)
    email = forms.EmailField()
    class Meta:
        model = Profile
        fields = ('email_notifications',)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            self.fields['first_name'].initial = user.first_name
            self.fields['last_name'].initial = user.last_name
            self.fields['email'].initial = user.email

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if self.user:
            self.user.first_name = self.cleaned_data['first_name']
            self.user.last_name = self.cleaned_data['last_name']
            self.user.email = self.cleaned_data['email']
            self.user.save(update_fields=['first_name', 'last_name', 'email'])
        return profile


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ('name', 'description', 'active')


class CategoryForm(forms.ModelForm):
    class Meta:
        model = TicketCategory
        fields = ('name', 'description', 'active')


class CannedResponseForm(forms.ModelForm):
    class Meta:
        model = CannedResponse
        fields = ('title', 'body', 'department', 'active')

class AccountCreateForm(RegistrationForm):
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)

    class Meta(RegistrationForm.Meta):
        fields = ('username','email','role','password1','password2')


class AccountEditForm(forms.ModelForm):
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)

    class Meta:
        model = get_user_model()
        fields = ('email',)

    def __init__(self, *args, lock_role=False, **kwargs):
        super().__init__(*args, **kwargs)
        profile = getattr(self.instance, 'support_profile', None)
        self.fields['role'].initial = 'admin' if self.instance.is_superuser else getattr(profile,'role','customer')
        self.fields['role'].disabled = lock_role
