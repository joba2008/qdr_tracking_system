from django import forms
from apps.users.models import QdrUser


class LoginForm(forms.Form):
    username = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={'placeholder': 'Username', 'autofocus': True}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Password'}),
    )


class UserForm(forms.ModelForm):
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'placeholder': 'Leave blank to keep current password'}),
        help_text='Leave blank to keep current password. Default for new users: 0000',
    )

    class Meta:
        model = QdrUser
        fields = ['username', 'display_name', 'email', 'role', 'is_active']
        widgets = {
            'username': forms.TextInput(attrs={'placeholder': 'Login username'}),
            'display_name': forms.TextInput(attrs={'placeholder': 'Display name'}),
            'email': forms.EmailInput(attrs={'placeholder': 'Email address'}),
        }

    def __init__(self, *args, **kwargs):
        self.is_create = kwargs.pop('is_create', False)
        super().__init__(*args, **kwargs)
        if not self.is_create:
            self.fields['username'].widget.attrs['readonly'] = True

    def clean_username(self):
        username = self.cleaned_data['username']
        if self.is_create:
            if QdrUser.objects.filter(username=username).exists():
                raise forms.ValidationError('Username already exists.')
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get('password')
        if password:
            user.set_password(password)
        elif self.is_create:
            user.set_password('0000')
        if commit:
            user.save()
        return user
