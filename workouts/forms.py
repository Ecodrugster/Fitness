from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Booking

User = get_user_model()


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ['comment']
        labels = {
            'comment': 'Комментарий для тренера',
        }
        widgets = {
            'comment': forms.Textarea(
                attrs={
                    'rows': 3,
                    'placeholder': 'Например: Впервые на занятии',
                }
            ),
        }


class ClientRegistrationForm(UserCreationForm):
    first_name = forms.CharField(
        label='Имя',
        max_length=150,
        required=True,
    )
    last_name = forms.CharField(
        label='Фамилия',
        max_length=150,
        required=True,
    )
    email = forms.EmailField(
        label='Email',
        required=False,
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')
        labels = {
            'username': 'Имя пользователя (логин)',
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['first_name'].strip()
        user.last_name = self.cleaned_data['last_name'].strip()
        user.email = self.cleaned_data['email'].strip()
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user
