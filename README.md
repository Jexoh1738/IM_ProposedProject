# Wellspace

A wellbeing companion for students: weekly check-ins, free checkup finder, appointment booking, reminders and progress tracking. Built with Django and PostgreSQL (Supabase).

## Features
- Accounts: register, log in, log out, password reset by email
- Weekly check-in survey, history (SQL JOIN + subquery) and a progress chart
- Free checkups directory with search, saved places and appointment booking (with cancel)
- Profile settings and reminder preferences
- Phone-friendly navigation

## Run it locally
1. Create and activate a virtual environment, then install the packages:
   ```
   pip install "Django>=4.2" python-dotenv dj-database-url "psycopg[binary]"
   ```
   (`requirements.txt` lists the exact versions used with Django 6.1 on Python 3.12+.)
2. Copy `.env.example` to `.env` (next to `manage.py`) and fill in `SECRET_KEY` and `DATABASE_URL`.
3. Set up the database and sample data:
   ```
   python manage.py migrate
   python manage.py seed_survey
   python manage.py seed_facilities
   python manage.py createsuperuser      # for /admin/
   python manage.py runserver
   ```
4. Open http://127.0.0.1:8000/

Password-reset emails are printed in the `runserver` terminal unless you set `EMAIL_HOST` in `.env`.

## Settings you can change in `.env`
See `.env.example` for the full list. The important ones: `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `TIME_ZONE` (default `Asia/Manila`) and the email settings.

## Tests
```
python manage.py test
```
GitHub Actions runs the same tests on every push and pull request, together with a Django system check, a missing-migrations check and a scan for leftover merge-conflict markers (`.github/workflows/ci.yml`).

## Deploying
Set these in the host's environment (never commit them):
- `DEBUG=False`
- `SECRET_KEY` (a new long random value) and `DATABASE_URL`
- `ALLOWED_HOSTS=your-domain.com` and `CSRF_TRUSTED_ORIGINS=https://your-domain.com`
- `BEHIND_PROXY=True` if the host terminates HTTPS and forwards `X-Forwarded-Proto`

With `DEBUG=False` the site also turns on secure cookies, HTTPS redirect and HSTS. After deploying, run `python manage.py check --deploy`, then `python manage.py collectstatic`. Serving the collected static files needs a static-file server or a package such as WhiteNoise, which is not installed here.

Login attempts are limited to 5 wrong passwords per email and address in 15 minutes. The counter lives in each server process's memory, so with several workers use a shared cache (database or Redis) for it to apply across them.

## Project layout
`apps/` holds one app per area (`login`, `register`, `profile`, `user_settings`, `surveys`, `facilities`, `home`, `core`). `templates/` and `static/` are shared across apps. `docs/sql/` has the standalone SQL used for the database demo.

## Privacy, terms and "Get help now"

- **Privacy Notice** (`/privacy/`) and **Terms of Use** (`/terms/`) are public pages. Registration requires accepting them, and the time is stored on the person's `UserPreference` (`privacy_consent_at`). Set `PRIVACY_CONTACT_EMAIL` in `.env` to show a contact address on both pages. These texts were written for a student project and describe how the app works today. If you change what data the app collects, update them.
- **Data control:** in Settings > Privacy & data, people can download their data as JSON and permanently delete their account (password required; administrator accounts are excluded and must be removed in `/admin/`).
- **Get help now** (`/help/`) is public on purpose. The emergency and crisis numbers live in one file, `apps/home/helplines.py`. They were verified in December 2026. **Re-check them every few months** (official DOH/NCMH sources first) and update `LAST_VERIFIED`. A test fails if a displayed number and its dialled `tel:` number ever disagree.
- After a very low check-in (mood 1, stress 5, or low mood with high stress), the result page shows a support card. The rule is in `apps/surveys/support.py`. It reads only the 1-5 ratings, never the free-text note.

## Visits and recommendations

- **Visits:** a booking can record the *type* of checkup (`Appointment.category`). Once the appointment time has passed, the person is asked "Did you go?" on **My appointments** (and on the home screen from the next day, for 14 days). "I went" saves a `CheckupVisit` (type, date, optional "how did it go?") and sets `Appointment.outcome`; "I couldn't make it" only sets the outcome. This prompt is controlled by the same **Appointment reminders** switch in Settings > Preferences.
- **Check-in after a visit:** a weekly check-in submitted within 14 days of a visit is linked to it (`SurveyResponse.visit`). History shows an "After your visit" tag, and the Progress page marks the checkup on the chart and compares the person's average ratings before and since. It is a comparison of their own numbers only, not a claim that the checkup caused any change.
- **Recommended for you** (home screen): rules live in `apps/home/recommendations.py` and read only the 1-5 ratings and the yes/no pain answer, never the free-text note. Mental wellbeing: a very hard latest week (mood 1 or stress 5) or two hard weeks in a row. General checkup: pain in the latest check-in or 2 of the last 3, or poor sleep two weeks in a row. It looks at the last two weeks only, hides itself while an appointment of that type is already booked, and "Not now" hides it for a week. Clinics are matched through `HealthCategory.kind` (words such as "mental", "physical" or "general"), so keep those spellings sensible when adding categories in `/admin/`.

