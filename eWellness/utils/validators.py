from django.core.validators import RegexValidator

mobile_validator = RegexValidator(
    regex=r'^\+?\d{10,15}$',
    message="Enter a valid mobile number (10 to 15 digits, optional leading +).",
)

pincode_validator = RegexValidator(
    regex=r'^\d{6}$',
    message="Enter a valid 6 digit pincode.",
)

gstin_validator = RegexValidator(
    regex=r'^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$',
    message="Enter a valid 15 character GSTIN.",
)

pan_validator = RegexValidator(
    regex=r'^[A-Z]{5}\d{4}[A-Z]$',
    message="Enter a valid 10 character PAN.",
)

ifsc_validator = RegexValidator(
    regex=r'^[A-Z]{4}0[A-Z0-9]{6}$',
    message="Enter a valid IFSC code.",
)
