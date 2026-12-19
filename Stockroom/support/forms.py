from django import forms


class TicketForm(forms.Form):
    subject = forms.CharField(max_length=140)
    body = forms.CharField(label='Describe your issue',max_length=6000,widget=forms.Textarea(attrs={'rows':5}))


class ReplyForm(forms.Form):
    body = forms.CharField(label='Reply',max_length=6000,widget=forms.Textarea(attrs={'rows':4}))


class StaffReplyForm(ReplyForm):
    internal = forms.BooleanField(label='Private note (staff only)',required=False)
