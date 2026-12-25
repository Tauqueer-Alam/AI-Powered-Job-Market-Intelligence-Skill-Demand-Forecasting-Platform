"""Shared location vocabulary for stored searches, market analysis and prediction."""
import re

from sqlalchemy import func, or_

from app.models import Job

CITY_ALIASES = {
    "Bengaluru": ("Bangalore", "Banglore", "Bangaluru", "Bengalore", "BLR"),
    "Gurugram": ("Gurgaon", "Gurugram", "Gurugram (Gurgaon)"),
    "Hyderabad": ("Hyderbad", "Secunderabad", "Hyd"),
    "Pune": ("Poona",),
    "Delhi": ("New Delhi",),
    "Noida": (), "Greater Noida": (), "Ghaziabad": (), "Faridabad": (),
    "Mumbai": ("Bombay",), "Navi Mumbai": (), "Chennai": ("Madras",),
    "Kolkata": ("Calcutta",), "Ahmedabad": (), "Jaipur": (), "Indore": (),
    "Kochi": ("Cochin",), "Coimbatore": (), "Chandigarh": (), "Lucknow": (),
    "Bhubaneswar": (), "Vadodara": ("Baroda",), "Nagpur": (), "Mohali": (),
    "Mysuru": ("Mysore",), "Thiruvananthapuram": ("Trivandrum",),
    "Remote India": ("Work From Home", "Remote - India", "India Remote", "Remote, India"),
    "Delhi NCR": ("Delhi-NCR", "NCR", "Delhi / NCR"),
}
NCR = ("Delhi", "Gurugram", "Noida", "Greater Noida", "Ghaziabad", "Faridabad", "Delhi NCR")
ALIASES = {alias.casefold(): city for city, aliases in CITY_ALIASES.items() for alias in (city, *aliases)}
ALIASES.update({"in": "India", "india": "India", "uk": "United Kingdom", "gb": "United Kingdom",
                "united kingdom": "United Kingdom"})
CITY_PATTERN = re.compile(r"(?<!\w)(" + "|".join(
    re.escape(key) for key in sorted(ALIASES, key=len, reverse=True)
    if ALIASES[key] in CITY_ALIASES and len(key) > 3
) + r")(?!\w)", re.I)


def canonical_city(value: str | None) -> str | None:
    if not value:
        return None
    city = " ".join(value.split())
    return ALIASES.get(city.casefold(), city) or None


def market_conditions(location: str | None = None, country: str | None = None, *, exact=False):
    conditions = [Job.country_code == country.upper()] if country else []
    city = canonical_city(location)
    if city in ("India", "United Kingdom"):
        conditions.append(Job.country_code == ("IN" if city == "India" else "GB"))
    elif city in CITY_ALIASES and not exact:
        names = NCR if city == "Delhi NCR" else (city,)
        labels = [key for key, name in ALIASES.items() if name in names]
        # Match leading city for a state-qualified listing, or any delimited
        # city for an employer listing advertised in several Indian offices.
        conditions.append(Job.country_code == "IN")
        conditions.append(or_(
            func.lower(Job.location).in_(labels),
            *(Job.location.istartswith(label + ",", autoescape=True) for label in labels),
            *(func.lower(" | " + Job.location + " | ").contains(" | " + name.lower() + " | ")
              for name in names),
        ))
    elif city:
        conditions.append(Job.location == city if exact else Job.location.icontains(city, autoescape=True))
    return conditions
