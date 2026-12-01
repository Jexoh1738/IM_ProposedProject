import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


# Placeholder data for the first release. These will be replaced by verified
# facility records from the database once the local directory is curated.
PLACEHOLDER_CHECKUPS = [
    {
        "name": "City Health Office Wellness Clinic",
        "category": "General health",
        "address": "City Health Office, Downtown",
        "availability": "Walk-ins accepted · Mon–Fri",
        "details": "Basic consultations, blood pressure checks, and referrals.",
        "tag": "Free",
    },
    {
        "name": "Community Dental Care Day",
        "category": "Dental care",
        "address": "Barangay Community Center",
        "availability": "Every Wednesday · 9 AM–3 PM",
        "details": "Dental screening and simple oral-health consultations.",
        "tag": "Free",
    },
    {
        "name": "Student Mental Health Support Desk",
        "category": "Mental health",
        "address": "Campus Student Services Building",
        "availability": "Appointment recommended · Weekdays",
        "details": "Private wellbeing consultations and support referrals.",
        "tag": "Free",
    },
    {
        "name": "Community Skin & Wellness Clinic",
        "category": "Skin care",
        "address": "District Health Center",
        "availability": "Tuesday & Thursday · 8 AM–12 PM",
        "details": "Skin checks, health education, and referral support.",
        "tag": "Free",
    },
]


def search_checkups(request):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    results = PLACEHOLDER_CHECKUPS

    if query:
        query_lower = query.lower()
        results = [item for item in results if query_lower in " ".join(item.values()).lower()]
    if category:
        results = [item for item in results if item["category"] == category]

    categories = sorted({item["category"] for item in PLACEHOLDER_CHECKUPS})
    return render(request, "facilities/search.html", {
        "results": results,
        "categories": categories,
        "query": query,
        "selected_category": category,
    })
