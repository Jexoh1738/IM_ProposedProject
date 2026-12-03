"""
Emergency and crisis contacts shown on /help/.

VERIFIED December 2026 against: a 2025 Commission on Human Rights statement and DOH/NCMH news coverage (NCMH),
Cebu Daily News and Find A Helpline (Tawag Paglaum), the Inquirer (Hopeline) and a directory that checked each
number at the operator's own site (all). Numbers change. Re-check this list every few months, and edit it here only.
Anything with a single source (e.g. In Touch Community Services) is deliberately NOT included.

"display" is what people read; "tel" is what the phone dials (tel: link).
"""
LAST_VERIFIED = "December 2026"

EMERGENCY = {
    "name": "National Emergency Hotline",
    "display": "911",
    "tel": "911",
    "note": "Police, fire or medical emergency, anywhere in the Philippines.",
}


def _n(display, tel, label=""):
    return {"display": display, "tel": tel, "label": label}


HELPLINES = [
    {
        "name": "Tawag Paglaum-Centro Bisaya",
        "badge": "Based in Cebu",
        "about": "A 24/7 crisis intervention and suicide helpline for Cebu and Central Visayas.",
        "hours": "24/7",
        "numbers": [
            _n("0939-937-5433", "+639399375433", "Smart / TNT / Sun"),
            _n("0939-936-5433", "+639399365433", "Smart / TNT / Sun"),
            _n("0926-626-4236", "+639266264236", "Globe / TM"),
        ],
    },
    {
        "name": "NCMH Crisis Hotline",
        "badge": "National",
        "about": "The Department of Health's National Center for Mental Health. Psychological first aid and referrals.",
        "hours": "24/7",
        "numbers": [
            _n("1553", "1553", "Landline"),
            _n("1800-1888-1553", "180018881553", "Toll-free"),
            _n("0919-057-1553", "+639190571553", "Smart / TNT"),
            _n("0917-899-8727", "+639178998727", "Globe / TM"),
            _n("0966-351-4518", "+639663514518", "Globe / TM"),
        ],
        "website": {"label": "ncmhusaptayo.com", "url": "https://www.ncmhusaptayo.com"},
    },
    {
        "name": "Hopeline PH",
        "badge": "National",
        "about": "Run by the Natasha Goulbourn Foundation. A toll-free suicide and emotional crisis line.",
        "hours": "24/7",
        "numbers": [
            _n("0917-558-4673", "+639175584673", "Globe / TM"),
            _n("0918-873-4673", "+639188734673", "Globe / TM"),
            _n("(02) 8804-4673", "0288044673", "Landline"),
        ],
    },
]
