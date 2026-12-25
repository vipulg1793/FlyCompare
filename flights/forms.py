from datetime import date, timedelta
from django import forms
from core.services import resolve_airport_code


class FlightSearchForm(forms.Form):
    TRIP_CHOICES = [
        ("one_way", "One-way"),
        ("round_trip", "Round-trip"),
    ]
    CABIN_CHOICES = [
        ("economy", "Economy"),
        ("premium_economy", "Premium Economy"),
        ("business", "Business"),
        ("first", "First Class"),
    ]

    trip_type = forms.ChoiceField(
        choices=TRIP_CHOICES,
        initial="one_way",
        widget=forms.RadioSelect(attrs={"class": "btn-check"}),
    )
    origin = forms.CharField(
        max_length=200,
        widget=forms.TextInput(
            attrs={
                "class": "form-control airport-autocomplete",
                "placeholder": "From (city, airport name, or code e.g. DEL)",
                "autocomplete": "off",
            }
        ),
    )
    destination = forms.CharField(
        max_length=200,
        widget=forms.TextInput(
            attrs={
                "class": "form-control airport-autocomplete",
                "placeholder": "To (city, airport name, or code e.g. DXB)",
                "autocomplete": "off",
            }
        ),
    )
    departure_date = forms.DateField(
        initial=lambda: date.today() + timedelta(days=7),
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    return_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    adults = forms.IntegerField(
        min_value=1,
        max_value=9,
        initial=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "1", "max": "9"}),
    )
    children = forms.IntegerField(
        min_value=0,
        max_value=8,
        initial=0,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "0", "max": "8"}),
    )
    infants = forms.IntegerField(
        min_value=0,
        max_value=4,
        initial=0,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "0", "max": "4"}),
    )
    travel_class = forms.ChoiceField(
        choices=CABIN_CHOICES,
        initial="economy",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today_iso = date.today().isoformat()
        self.fields["departure_date"].widget.attrs["min"] = today_iso
        self.fields["return_date"].widget.attrs["min"] = today_iso

    def clean(self):
        cleaned = super().clean()
        origin_raw = cleaned.get("origin", "")
        dest_raw = cleaned.get("destination", "")
        origin_code, origin_name = resolve_airport_code(origin_raw)
        dest_code, dest_name = resolve_airport_code(dest_raw)

        if len(origin_code) != 3 or not origin_code.isalpha():
            self.add_error("origin", "Select a valid departure airport or 3-letter IATA code.")
        if len(dest_code) != 3 or not dest_code.isalpha():
            self.add_error("destination", "Select a valid destination airport or 3-letter IATA code.")
        if origin_code and dest_code and origin_code == dest_code:
            self.add_error("destination", "Destination airport must be different from departure airport.")

        cleaned["origin_code"] = origin_code
        cleaned["origin_name"] = origin_name
        cleaned["destination_code"] = dest_code
        cleaned["destination_name"] = dest_name

        dep_date = cleaned.get("departure_date")
        ret_date = cleaned.get("return_date")
        trip_type = cleaned.get("trip_type")

        if dep_date and dep_date < date.today():
            self.add_error("departure_date", "Past departure dates are not allowed. Select today or a future date.")

        if trip_type == "round_trip":
            if not ret_date:
                self.add_error("return_date", "Please choose a return date for round-trip searches.")
            elif ret_date < date.today():
                self.add_error("return_date", "Past return dates are not allowed.")
            elif dep_date and ret_date < dep_date:
                self.add_error("return_date", "Return date must be the same as or later than the departure date.")
        else:
            cleaned["return_date"] = None

        adults = cleaned.get("adults") or 1
        children = cleaned.get("children") or 0
        infants = cleaned.get("infants") or 0
        cleaned["children"] = children
        cleaned["infants"] = infants

        if adults + children + infants > 9:
            self.add_error("adults", "Maximum 9 total passengers are allowed per search.")
        if infants > adults:
            self.add_error("infants", "Number of infants cannot exceed number of adults.")

        return cleaned
