from django import forms
from apps.cases.models import QdrCase
from apps.users.models import QdrUser


class StartCaseForm(forms.Form):
    case_owner = forms.ModelChoiceField(
        queryset=QdrUser.objects.filter(is_active=True, role__in=['ADMIN', 'CASE_OWNER']),
        empty_label='-- Select Case Owner --',
    )
    create_ticket_time = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}),
    )
    start_comment = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Start comment...'}),
    )
    notify_owner = forms.BooleanField(required=False, initial=True)


class ContinueCaseForm(forms.Form):
    latest_action = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Latest action taken...'}),
    )
    root_cause = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Root cause analysis...'}),
    )
    containment_action = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Containment action...'}),
    )
    corrective_action = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Corrective action...'}),
    )
    affected_qty = forms.DecimalField(
        required=False,
        min_value=0,
        widget=forms.NumberInput(attrs={'placeholder': '0'}),
    )
    remark = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 2, 'placeholder': 'Remark...'}),
    )


class ReopenCaseForm(forms.Form):
    reopen_reason = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Reason for reopening...'}),
    )
