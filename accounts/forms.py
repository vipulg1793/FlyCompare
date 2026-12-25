from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import CustomerProfile


class CustomerRegistrationForm(UserCreationForm):
    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Full Name"}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "name@example.com"}),
    )
    mobile_number = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+91 9876543210"}),
    )
    username = forms.CharField(
        label="Unique Login ID",
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Choose a unique login ID"}),
    )

    class Meta:
        model = User
        fields = ("username", "full_name", "email", "mobile_number")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Create a strong password"}
        )
        self.fields["password2"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Confirm your password"}
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email ID already exists.")
        return email

    def clean_mobile_number(self):
        mobile = self.cleaned_data["mobile_number"].strip()
        digits = "".join(ch for ch in mobile if ch.isdigit())
        if len(digits) < 10:
            raise forms.ValidationError("Enter a valid mobile number with at least 10 digits.")
        return mobile

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        parts = self.cleaned_data["full_name"].strip().split(None, 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ""
        if commit:
            user.save()
            CustomerProfile.objects.create(
                user=user,
                full_name=self.cleaned_data["full_name"].strip(),
                email=self.cleaned_data["email"],
                mobile_number=self.cleaned_data["mobile_number"],
            )
        return user


class CustomerLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Login ID",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter your Login ID"}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Enter password"}),
    )


class CustomerProfileForm(forms.ModelForm):
    preferred_currency = forms.ChoiceField(
        choices=[("INR", "INR (₹)"), ("USD", "USD ($)"), ("EUR", "EUR (€)"), ("GBP", "GBP (£)")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = CustomerProfile
        fields = ("full_name", "email", "mobile_number", "preferred_airport", "preferred_currency")
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "mobile_number": forms.TextInput(attrs={"class": "form-control"}),
            "preferred_airport": forms.TextInput(
                attrs={"class": "form-control text-uppercase", "maxlength": "3", "placeholder": "DEL"}
            ),
        }

    def clean_mobile_number(self):
        mobile = self.cleaned_data["mobile_number"].strip()
        digits = "".join(ch for ch in mobile if ch.isdigit())
        if len(digits) < 10:
            raise forms.ValidationError("Enter a valid mobile number with at least 10 digits.")
        return mobile

    def clean_preferred_airport(self):
        return (self.cleaned_data.get("preferred_airport") or "").strip().upper()
