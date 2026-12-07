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


class ReportNotSent(Exception):
    pass


def sender():
    return settings.DAILY_REPORT_SENDER


def mail_ready():
    """Microsoft 365 credentials are set (the sender comes from DAILY_REPORT_SENDER, not OFFICE365_SENDER)."""
    c = office365._config()
    return all(c.get(k) for k in ('TENANT_ID', 'CLIENT_ID', 'CLIENT_SECRET'))


# ── The email ───────────────────────────────────────────────────────────────────

_INK = {'reached': '#0F9D8A', 'on': '#0F9D8A', 'risk': '#B7791F', 'off': '#C9372C', 'missed': '#C9372C',
        'none': '#64748B', 'nodata': '#64748B'}


def _line(label, tile):
    """One headline: the section, its figure and, in its status colour, how it's doing."""
    e = html.escape
    status = ''
    if tile.get('note'):
        colour = _INK.get(tile.get('status'), '#3B4B66')
        status = f' · <span style="color:{colour};font-weight:700">{e(tile["note"])}</span>'
    figure = e(tile['value'] + (' ' + tile['of'] if tile.get('of') else ''))
    return (f'<tr><td style="padding:6px 14px 6px 0;color:#64748B;white-space:nowrap">{e(label)}</td>'
            f'<td style="padding:6px 0"><b>{figure}</b> · {e(tile["sub"])}{status}</td></tr>')


def email(report):
    """(subject, HTML body): four headline lines; the full report is in the attachments."""
    today = report['today']
    t = render.tiles(report)
    rows = ''.join(_line(label, tile) for label, tile in zip(
        ('Corporate sales', 'Sites sales', 'Social followers', 'Product sales'), t))
    body = (f'<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#172B4D">'
            f'<h2 style="margin:0;font-size:19px;color:#14243A">Daily Management Report</h2>'
            f'<p style="margin:2px 0 12px;color:#64748B">{today:%A} {today.day} {today:%B %Y} · '
            f'trading day {report["days_done"]} of {report["trading_days"]}</p>'
            f'<table style="border-collapse:collapse">{rows}</table>'
            f'<p style="margin:14px 0 0;color:#3B4B66">The full report, with the graphs, is attached as a PDF and as an image.</p>'
            f'<p style="color:#94A3B8;font-size:12px;margin-top:16px">Ah Liki Investment Corp System</p></div>')
    return f'Daily Management Report · {today:%a} {today.day} {today:%b %Y}', body


def attachments(report):
    name = f'Ah Liki daily report {report["today"]:%Y-%m-%d}'
    return [(f'{name}.pdf', 'application/pdf', render.pdf_bytes(report)),
            (f'{name}.png', 'image/png', render.png_bytes(report))]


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


def run_scheduled(now=None):
    """Send today's report if it's time and it hasn't gone yet. Returns the SentReport it sent (or tried), or None."""
    now = now or data.office_now()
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
