# ContactsRUs

A desktop app (Python + Tkinter) that helps you fill in missing Google Contacts photos:
it lists your Google Contacts, searches the web for photos matching a contact's name,
lets you visually confirm the right one, and uploads it straight to that contact in
Google Contacts.

Nothing is automatic/unattended — you approve every photo before it's applied, and every
API used here is an official one (Google People API for contacts, SerpApi for image
search). No scraping, no face recognition.

## What it does

- Signs in to your Google account and lists your Contacts.
- For a contact you pick (or in batch, for every contact missing a photo), searches the
  web for images of that name and shows you a grid of candidates with their source site.
- You click **Approve** on the one that's actually them (or **Skip**, or edit the search
  query, or page through more results) — nothing is set without your confirmation.
- On approval, downloads that photo and uploads it as the contact's photo via the Google
  People API.

## Before you start: what you'll need

1. **Python 3.9+** installed.
2. A **Google account** whose Contacts you want to update.
3. A **free Google Cloud project** (just for an OAuth client — no cost).
4. A **free SerpApi account** (for image search — 100 free searches/month, no card
   required).

Total cost to run this yourself: **$0**, as long as you stay under SerpApi's 100
searches/month free tier.

---

## Setup

### 1. Install Python

If you don't already have Python 3.9+ installed:

1. Go to **https://www.python.org/downloads/** and download the latest installer for your
   OS.
2. Run it. **On Windows, make sure you check "Add python.exe to PATH"** on the first
   install screen — this lets you run `python` from a terminal.
3. Verify it worked by opening a terminal (PowerShell on Windows, Terminal on
   Mac/Linux) and running:
   ```
   python --version
   ```
   It should print a version number (3.9 or higher).

### 2. Download this project

**Option A — with git:**
```
git clone <this-repo-url>
cd ContactsRUs
```

**Option B — without git:** on the GitHub page for this repo, click the green **Code**
button → **Download ZIP**, then unzip it anywhere and open a terminal in that folder.

Then install the app's dependencies:
```
pip install -r requirements.txt
```

### 3. Google Cloud: create a project and enable the People API

1. Go to **https://console.cloud.google.com/** and sign in.
2. Top-left project dropdown → **New Project** → name it anything (e.g. `ContactsRUs`) →
   **Create**. Make sure it's selected in the dropdown afterward.
3. Go to **https://console.cloud.google.com/apis/library/people.googleapis.com** and
   click **Enable**.

### 4. Google Cloud: configure the OAuth consent screen

This is what lets the app ask your Google account for permission to read/write your
contacts. Go to **https://console.cloud.google.com/apis/credentials/consent**.

> Google's console layout for this section changes periodically. If you see a single
> multi-step wizard, just fill in the required fields and continue through it. If you see
> tabs (**Overview / Branding / Audience / Clients / Data Access / ...**), use these:

1. **Branding** — set an app name and support/developer email (anything, it's just for
   you).
2. **Audience** — set publishing status to **Testing**, then under **Test users** click
   **Add users** and add your own Google email address. (Testing mode means no Google
   review process — but only test users you list can sign in.)
3. **Data Access** — click **Add or remove scopes**, search for `contacts`, check the
   box for `.../auth/contacts` (full contacts access — needed because the app writes
   photos, not just reads), then **Update** and **Save**.
4. **Clients** — click **Create Client** → Application type **Desktop app** → name it
   anything → **Create**. Download the resulting JSON (look for a download icon/button on
   the client), rename it to **`credentials.json`**, and put it in the project folder
   (next to `main.py`).

### 5. SerpApi: get an image-search API key

> **Why SerpApi and not Google's own Custom Search API?** Google has closed the Custom
> Search JSON API to new developer accounts — even a correctly configured project gets a
> permanent `403: This project does not have access` error. Bing's Image Search API was
> also fully retired by Microsoft in 2025. SerpApi is a paid-search proxy that still
> returns real Google Images results and has a workable free tier, so it's what this app
> uses. Don't waste time trying to set up Google's Custom Search API — it won't work for
> a new project.

1. Go to **https://serpapi.com/users/sign_up** and create a free account.
2. Once logged in, your API key is shown on your **Dashboard** — copy it.

### 6. First run

```
python main.py
```

On first launch you'll see a setup form. Paste in:
- **SerpApi key** (from step 5)
- **credentials.json path** (from step 4 — defaults to `credentials.json` if it's in the
  project folder already)

Click **Save and continue**. Your browser will open for Google sign-in/consent — sign in
with the account whose contacts you want to manage. Since the app is in "Testing" mode
and hasn't gone through Google's verification review, you'll likely see an **"Google
hasn't verified this app"** warning — click **Advanced → Go to ContactsRUs (unsafe)** to
proceed. This is expected and safe for an app you set up yourself; it only happens because
personal/small-scale OAuth apps aren't submitted for Google's review process.

Your contact list should now load.

---

## Using the app

- **Filter** box narrows the contact list by name.
- Click a contact to preview their current photo (if any) on the right.
- **Find photo...** opens the search dialog for the selected contact.
- **Find photos for all missing** queues up every contact without a photo and walks you
  through them one at a time (Approve/Skip on each moves to the next automatically).

In the search dialog:
- The search query defaults to the contact's name (plus organization, if known, to help
  disambiguate common names) — you can edit it and re-search.
- Click **Approve** under any candidate to confirm it's the right person; you'll get one
  more yes/no confirmation before it's uploaded.
- **More results** / **Previous results** page through candidates without extra API
  calls where possible (up to 100 results are fetched and cached per search).
- The number of SerpApi searches left this month is shown in the top-right of the main
  window and in the search dialog.

## Privacy notes

- Contacts you manage never see anything — Google Contacts entries are private to your
  account, and searching someone's name or downloading a photo doesn't notify them.
- SerpApi (the search provider) does see and log the query text (i.e. the name you
  searched), the same as any API you call — that's the only third party involved.
- Nothing is uploaded or shared anywhere except directly to your own Google Contacts.

## Troubleshooting

- **"This project does not have access to Custom Search JSON API"** — you're trying to
  use Google's own Custom Search API instead of SerpApi. See step 5 above; this app is
  built around SerpApi, not Google Custom Search.
- **Google sign-in says the app is unverified** — expected for a personal OAuth app in
  Testing mode; click through "Advanced → Go to ContactsRUs (unsafe)".
- **"Daily/Monthly quota used up"** — SerpApi's free tier is 100 searches/month; it
  resets automatically at the start of the next calendar month, or you can upgrade your
  SerpApi plan.
- **A search error shows up instead of results** — the dialog surfaces the exact error
  message from SerpApi or the network call; it's usually self-explanatory (bad key,
  network issue, etc).

## Packaging as a standalone .exe (optional)

If you want to run this without a Python install on the machine:

```
pip install pyinstaller
pyinstaller --onefile --windowed main.py
```

The resulting `dist/main.exe` still needs `credentials.json` and `config.json` sitting
next to it (these are per-account secrets, not something to bundle into a binary you'd
share with others).

## Project structure

```
main.py                  # entry point
config.py                # loads/saves config.json (SerpApi key, credentials.json path)
google_auth.py           # OAuth2 flow + token.json caching for the People API
contacts_service.py      # People API wrapper: list_contacts(), update_contact_photo()
image_search.py          # SerpApi wrapper + monthly quota tracker
ui/
  app.py                 # main window: contact list, preview pane, first-run setup form
  review_dialog.py       # candidate photo grid: search, page, approve, skip
requirements.txt
config.example.json
```

## What this app deliberately doesn't do

- No automated face verification/matching — every photo is a manual human confirmation.
- No web scraping outside the official SerpApi/Google People API calls.
- No syncing of anything other than contact photos (names, emails, etc. are read-only
  here).

## Files never to commit

`config.json`, `credentials.json`, and `token.json` all contain account-specific secrets
and are already listed in `.gitignore`. If you fork/share this repo, each user creates
their own via the steps above.
