import re
from django import forms


def normalize_flight_number(raw: str) -> str:
    """Remove spaces and hyphens and lowercase the flight number."""
    return re.sub(r"[\s-]+", "", (raw or "").strip()).lower()


class FlightTrackingForm(forms.Form):
    flight_number = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control text-uppercase",
                "placeholder": "Enter Flight Number (e.g., DE 1519, AI101, EK511)",
                "autocomplete": "off",
            }
        ),
    )

    def clean_flight_number(self):
        cleaned = normalize_flight_number(self.cleaned_data.get("flight_number", ""))
        if not cleaned:
            raise forms.ValidationError("Please enter a flight number.")
        if not re.fullmatch(r"[a-z0-9]+", cleaned):
            raise forms.ValidationError("Flight number may contain only letters and numbers.")
        return cleaned
