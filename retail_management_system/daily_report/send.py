"""Emailing the daily report: a short summary in the email itself, with the full report attached as a PDF and as
one PNG image. It goes through Microsoft 365 (fe_orders.office365) from DAILY_REPORT_SENDER (agent@ahliki.com) to
the recipients set in the admin panel.

The scheduled send (run_scheduled, called once a minute by `python manage.py daily_report run --loop`) follows the
schedule set in the admin panel: a start date, an optional end date, a time, and how it repeats (once, every day,
trading days, weekdays, picked days of the week, or monthly). It goes at most once on any day. The database allows one scheduled send per day, so a second server or a
restart can't send it twice; a failed send is tried again 10 minutes later, up to MAX_ATTEMPTS times in all.
"""
import datetime
import html
import logging
import urllib.error

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from fe_orders import office365

from . import data, render
from .models import ReportSettings, SentReport

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RETRY_AFTER = datetime.timedelta(minutes=10)
STUCK_AFTER = datetime.timedelta(minutes=30)   # a send still "Sending" this long ago died with its process
KEEP_HISTORY = datetime.timedelta(days=7)      # Sent reports older than this are deleted automatically


def prune_history(today):
    """Delete Sent reports from before the last 7 days, so the history never holds more than a week."""
    deleted, _ = SentReport.objects.filter(day__lt=today - KEEP_HISTORY).delete()
    return deleted


class ReportNotSent(Exception):
    pass


def sender():
    return settings.DAILY_REPORT_SENDER


def mail_ready():
    """Microsoft 365 credentials are set (the sender comes from DAILY_REPORT_SENDER, not OFFICE365_SENDER)."""
    c = office365._config()
    return all(c.get(k) for k in ('TENANT_ID', 'CLIENT_ID', 'CLIENT_SECRET'))


# ── The email ───────────────────────────────────────────────────────────────────

IMAGE_ID = 'daily-report'   # the content id the body's <img> points at


def email(report):
    """(subject, HTML body): the report's image shown in the email itself, under a one-line heading. The headline
    figures are the image's alt text, for anyone whose mail client holds images back. The PDF is attached."""
    today = report['today']
    summary = '; '.join(f'{label}: {t["value"]}{" " + t["of"] if t.get("of") else ""}, {t.get("note") or t["sub"]}'
                        for label, t in zip(('Corporate sales', 'Sites sales', 'Social followers', 'Product sales'),
                                            render.tiles(report)))
    body = (f'<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#172B4D">'
            f'<p style="margin:0 0 12px;color:#3B4B66">Daily management report for {today:%A} {today.day} {today:%B %Y}, '
            f'trading day {report["days_done"]} of {report["trading_days"]}. The PDF is attached for printing.</p>'
            f'<img src="cid:{IMAGE_ID}" width="1100" alt="{html.escape(summary)}" '
            f'style="display:block;width:100%;max-width:1100px;height:auto;border:1px solid #E3E8F0">'
            f'<p style="color:#94A3B8;font-size:12px;margin-top:14px">Ah Liki Investment Corp System</p></div>')
    return f'Daily Management Report · {today:%a} {today.day} {today:%b %Y}', body


def attachments(report):
    """The PDF as an attachment, and the PNG as the inline image the email shows."""
    name = f'Ah Liki daily report {report["today"]:%Y-%m-%d}'
    return [(f'{name}.pdf', 'application/pdf', render.pdf_bytes(report)),
            (f'{name}.png', 'image/png', render.png_bytes(report), IMAGE_ID)]


# ── Sending ─────────────────────────────────────────────────────────────────────

def deliver(to, cc=(), today=None):
    """Build, draw and email the report. Raises ReportNotSent with the reason."""
    if not to and not cc:
        raise ReportNotSent('No recipients: add them in the admin panel under Daily Report → Settings and recipients.')
    if not mail_ready():
        raise ReportNotSent('Microsoft 365 email is not set up (OFFICE365_TENANT_ID, OFFICE365_CLIENT_ID and '
                            'OFFICE365_CLIENT_SECRET).')
    report = data.build(today)
    subject, body = email(report)
    try:
        office365.send_mail(list(to) or list(cc), subject, body, sender=sender(), attachments=attachments(report),
                            cc=list(cc) if to else [])
    except (office365.Office365Error, urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        hint = ''
        if 'Access' in str(exc) or 'not found' in str(exc).lower() or 'MailboxNotEnabled' in str(exc):
            hint = f' Check that {sender()} is a mailbox (or shared mailbox) in Microsoft 365.'
        raise ReportNotSent(f'{exc}{hint}') from exc
    return report


def _addresses(to, cc):
    return ', '.join(list(to) + [f'{a} (cc)' for a in cc])


def send_now(to=None, cc=None, today=None, sent_by=''):
    """Send the report straight away (the admin's Send now, or the command line). Returns the SentReport."""
    s = ReportSettings.load()
    to = s.to_addresses() if to is None else to
    cc = s.cc_addresses() if cc is None else cc
    day = today or data.office_now().date()
    run = SentReport.objects.create(day=day, kind=SentReport.MANUAL, attempts=1, sent_to=_addresses(to, cc),
                                    sent_by=sent_by)
    _finish(run, to, cc, today)
    return run


def _finish(run, to, cc, today=None):
    try:
        deliver(to, cc, today)
        run.status, run.detail = 'Sent', ''
    except ReportNotSent as exc:
        log.warning('Daily report not sent: %s', exc)
        run.status, run.detail = 'Failed', str(exc)
    except Exception as exc:   # a drawing bug must not stop tomorrow's report
        log.exception('Daily report failed')
        run.status, run.detail = 'Failed', f'{type(exc).__name__}: {exc}'
    run.save(update_fields=['status', 'detail', 'updated_at'])


def is_due(s, now):
    """Whether the schedule set in the admin panel sends at this office time (once its send time has come)."""
    return s.enabled and now.time() >= s.send_time and s.sends_on(now.date())


def _claim(day, now):
    """Today's scheduled send, if this process may make it: a new one, or a failed one ready to try again."""
    try:
        with transaction.atomic():
            return SentReport.objects.create(day=day, kind=SentReport.SCHEDULED, attempts=1)
    except IntegrityError:
        pass
    ready = (Q(status='Failed', updated_at__lte=now - RETRY_AFTER) |
             Q(status='Sending', updated_at__lte=now - STUCK_AFTER))
    claimed = (SentReport.objects.filter(ready, day=day, kind=SentReport.SCHEDULED, attempts__lt=MAX_ATTEMPTS)
               .update(status='Sending', attempts=F('attempts') + 1, updated_at=now))
    return SentReport.objects.get(day=day, kind=SentReport.SCHEDULED) if claimed else None


def heartbeat(error=''):
    """Note that the scheduler checked just now (and the error it hit, if any), for the admin page."""
    ReportSettings.load()
    ReportSettings.objects.filter(pk=1).update(checked_at=timezone.now(), check_error=str(error)[:300])


SCHEDULER_STALE = datetime.timedelta(minutes=5)


def scheduler_state(s):
    """(running, words) about the scheduler, from the last time it checked."""
    if s.checked_at is None:
        return False, ('Not running. It starts about 2 minutes after the app starts, when OFFICE365_TENANT_ID is set and '
                       'the Startup Command is "sh startup.sh" (App Service, Configuration, General settings).')
    age = timezone.now() - s.checked_at
    when = timezone.localtime(s.checked_at, data.office_tz())
    error = f' Last error: {s.check_error}' if s.check_error else ''
    if age > SCHEDULER_STALE:
        return False, (f'Stopped: it last checked {when:%a %d %b, %H:%M} Samoa time. Turn on Always On (App Service, '
                       f'Configuration, General settings) so the app never sleeps, then restart the app.{error}')
    return True, f'Running: last checked at {when:%H:%M} Samoa time.{error}'


def today_scheduled(day):
    return SentReport.objects.filter(day=day, kind=SentReport.SCHEDULED).first()


def today_state(s, now):
    """What is happening with today's scheduled report, in words."""
    run = today_scheduled(now.date())
    if run:
        at = timezone.localtime(run.updated_at, data.office_tz())
        if run.status == 'Sent':
            return f'Sent at {at:%H:%M} to {run.sent_to}. The next one follows the schedule; Send now sends another today.'
        if run.status == 'Failed':
            more = 'It will try again in 10 minutes.' if run.attempts < MAX_ATTEMPTS else 'No more tries today.'
            return f'Failed at {at:%H:%M} (try {run.attempts} of {MAX_ATTEMPTS}): {run.detail} {more}'
        return 'Sending now.'
    if not s.enabled:
        return 'Not sending: sending is off.'
    if not s.sends_on(now.date()):
        return 'Not sending today: today is not a send day in this schedule.'
    if not (s.to_addresses() or s.cc_addresses()):
        return 'Waiting: add at least one active recipient below.'
    if not mail_ready():
        return 'Waiting: Microsoft 365 email is not set up.'
    if now.time() < s.send_time:
        return f'Goes at {s.send_time:%H:%M} Samoa time.'
    running, _ = scheduler_state(s)
    return ('Due now: the scheduler sends it within a minute.' if running
            else 'Due, but the scheduler is not running (see Scheduler above).')


def run_scheduled(now=None):
    """Send today's report if it's time and it hasn't gone yet. Returns the SentReport it sent (or tried), or None."""
    now = now or data.office_now()
    heartbeat()
    prune_history(now.date())
    s = ReportSettings.load()
    if not is_due(s, now):
        return None
    to, cc = s.to_addresses(), s.cc_addresses()
    if not (to or cc) or not mail_ready():
        return None   # nothing to do until recipients and Microsoft 365 are set up (the admin page says so)
    run = _claim(now.date(), timezone.now())
    if run is None:
        return None
    run.sent_to = _addresses(to, cc)
    run.save(update_fields=['sent_to'])
    _finish(run, to, cc, now.date())
    return run
