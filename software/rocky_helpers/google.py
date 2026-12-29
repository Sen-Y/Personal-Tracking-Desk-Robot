"""Your Gmail and Google Calendar.

Rocky can read mail, save drafts, and read and add calendar events. This code has no way to send,
delete or change mail. (Google's draft permission would allow sending, so keep the sign-in file private.)
"""
import base64
import html
import re
from datetime import datetime
from email.message import EmailMessage
from email.utils import parseaddr

import requests

from rocky_voice.net import net

from . import keep

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.compose",
          "https://www.googleapis.com/auth/calendar.events"]
CLIENT, TOKEN = "google_client.json", "google_token.json"
MAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
CALENDAR = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


class NotReady(Exception):
    """Something needs setting up or fixing by the person. The message is fit to be read aloud."""


def sign_in():
    """Open the browser once and remember the result. Do this on a computer with a browser."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not (keep.HOME / CLIENT).exists():
        raise NotReady(f"Save your Google client file as {keep.HOME / CLIENT} first. The README explains how to get it.")
    flow = InstalledAppFlow.from_client_secrets_file(str(keep.HOME / CLIENT), SCOPES)
    import json
    keep.write(TOKEN, json.loads(flow.run_local_server(port=0).to_json()))


def ready():
    return (keep.HOME / TOKEN).exists()


class Google:
    def __init__(self, session=None):
        self.session = session

    def _connect(self):
        if self.session:
            return self.session
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        saved = keep.read(TOKEN, {})
        if not saved:
            raise NotReady("Your Google account isn't connected yet.")
        self.session = AuthorizedSession(Credentials.from_authorized_user_info(saved))
        return self.session

    def _call(self, method, url, **more):
        from google.auth.exceptions import RefreshError, TransportError
        if not net.up("google"):
            raise NotReady("I can't reach Google while I'm offline.")
        try:
            answer = self._connect().request(method, url, timeout=(4, 15), **more)
        except RefreshError:
            self.session = None
            raise NotReady("My Google sign-in has run out. Please sign in again.") from None
        except (requests.RequestException, TransportError):
            net.failed("google")
            raise NotReady("I can't reach Google right now.") from None
        if answer.status_code in (401, 403):
            raise NotReady("Google wouldn't let me in. Please check my sign-in and that Gmail and Calendar are switched on for it.")
        if answer.status_code >= 400:
            raise NotReady(f"Google had a problem with that, number {answer.status_code}.")
        return answer.json()

    # --- mail ---------------------------------------------------------------------
    def find_mail(self, search, most=10):
        found = self._call("GET", f"{MAIL}/messages", params={"q": search, "maxResults": most}).get("messages", [])
        return [self._outline(m["id"]) for m in found]

    def _outline(self, id):
        m = self._call("GET", f"{MAIL}/messages/{id}", params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]})
        return self._summary(m)

    @staticmethod
    def _summary(m):
        head = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
        name, address = parseaddr(head.get("from", ""))
        when = datetime.fromtimestamp(int(m.get("internalDate", 0)) / 1000).astimezone()
        return dict(id=m["id"], sender=name or address, address=address, subject=head.get("subject", "(no subject)"),
                    when=when.strftime("%a %b %d, %I:%M %p"), preview=html.unescape(m.get("snippet", "")), unread="UNREAD" in m.get("labelIds", []))

    def read_mail(self, id):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", id):
            raise ValueError("that isn't an email id")
        m = self._call("GET", f"{MAIL}/messages/{id}", params={"format": "full"})
        return dict(self._summary(m), text=body(m.get("payload", {}))[:6000])

    def save_draft(self, to, subject, text):
        letter = EmailMessage()
        letter["To"], letter["Subject"] = to, subject
        letter.set_content(text)
        raw = base64.urlsafe_b64encode(letter.as_bytes()).decode()
        self._call("POST", f"{MAIL}/drafts", json={"message": {"raw": raw}})

    # --- calendar --------------------------------------------------------------------
    def events(self, start, end, most=20):
        found = self._call("GET", CALENDAR, params=dict(timeMin=start.isoformat(), timeMax=end.isoformat(), singleEvents="true",
                                                       orderBy="startTime", maxResults=most)).get("items", [])
        return [self._event(e) for e in found if e.get("status") != "cancelled"]

    @staticmethod
    def _event(e):
        whole = "date" in e.get("start", {})
        start = datetime.fromisoformat(e["start"].get("dateTime") or e["start"]["date"]).astimezone()
        return dict(id=e["id"], title=e.get("summary", "Busy"), start=start, all_day=whole, place=e.get("location", ""))

    def add_event(self, title, start, end):
        self._call("POST", CALENDAR, json=dict(summary=title, start={"dateTime": start.isoformat()}, end={"dateTime": end.isoformat()}))


def body(part):
    """The readable text of an email, from its plain version if it has one."""
    def find(p, kind):
        if p.get("mimeType") == kind and p.get("body", {}).get("data") and not p.get("filename"):
            data = p["body"]["data"]
            return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
        return next((t for q in p.get("parts", []) if (t := find(q, kind))), "")
    text = find(part, "text/plain")
    if not text:
        text = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", find(part, "text/html"))
        text = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"https?://\S{60,}", "(link)", text)
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\u200b\u200c\ufeff\xa0]+", " ", text)).strip()
