"""Lists and limits the cleaning rules use. Change a rule's data here."""

KNOWN_CITIES = (
    "Atlanta", "Dallas", "Fort Worth", "Houston", "Indianapolis", "Kansas City", "Memphis",
)
CITY_CORRECTIONS = {"kansas cty": "Kansas City", "ft worth": "Fort Worth"}

SOURCE_NAMES = {"legacy": "Legacy System"}

STREET_ENDINGS = {
    "avenue": "Ave", "boulevard": "Blvd", "circle": "Cir", "court": "Ct", "drive": "Dr",
    "highway": "Hwy", "lane": "Ln", "parkway": "Pkwy", "place": "Pl", "road": "Rd",
    "street": "St", "terrace": "Ter", "trail": "Trl",
}
UNIT_WORDS = {"apt", "apartment", "unit", "ste", "suite"}

# The first digit of a ZIP code depends on the state.
STATES_BY_ZIP_DIGIT = {
    "0": "CT MA ME NH NJ NY RI VT",
    "1": "DE NY PA",
    "2": "DC MD NC SC VA WV",
    "3": "AL FL GA MS TN",
    "4": "IN KY MI OH",
    "5": "IA MN MT ND SD WI",
    "6": "IL KS MO NE",
    "7": "AR LA OK TX",
    "8": "AZ CO ID NM NV TX UT WY",
    "9": "AK CA HI OR WA",
}
STATES = {state for states in STATES_BY_ZIP_DIGIT.values() for state in states.split()}
STATE_NAMES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}

# (lowest, highest) believable value. Anything outside is treated as an error.
LIMITS = {
    "list_price": (10_000, 5_000_000),
    "sqft": (300, 20_000),
    "beds": (0, 20),
    "baths": (0.5, 20),
    "year_built": (1700, 2100),
    "lot_sqft": (100, 10_000_000),
    "arv_estimate": (10_000, 10_000_000),
    "repair_estimate": (0, 5_000_000),
    "rent_estimate_monthly": (100, 100_000),
    "days_listed": (0, 10_000),
}
WHOLE_NUMBERS = {"beds", "sqft", "year_built", "lot_sqft", "days_listed"}

# A problem here goes to a person. In any other field it is only noted.
REVIEWED_FIELDS = {"city", "zip", "beds", "baths", "sqft", "list_price", "listed_date"}

LABELS = {
    "list_price": "price", "sqft": "square footage", "zip": "ZIP code", "beds": "beds",
    "baths": "baths", "city": "city", "listed_date": "listing date",
    "year_built": "year built", "lot_sqft": "lot size", "arv_estimate": "ARV estimate",
    "repair_estimate": "repair estimate", "rent_estimate_monthly": "rent estimate",
    "days_listed": "days listed",
}
