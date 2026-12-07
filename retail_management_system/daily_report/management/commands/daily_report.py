import os
import time
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from daily_report import data, render, send


class Command(BaseCommand):
    help = ('The daily management report. render: save the PDF and image to a folder; send: email it now; '
            'run: send today\'s scheduled report if it is due (--loop keeps checking once a minute).')

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['render', 'send', 'run'])
        parser.add_argument('--out', default='.', help='render: the folder to save into')
        parser.add_argument('--to', help='send: comma-separated addresses instead of the saved recipients')
        parser.add_argument('--date', help='render/send: the office day, YYYY-MM-DD (default today in Samoa)')
        parser.add_argument('--loop', action='store_true', help='run: keep checking once a minute')

    def handle(self, *args, action, out, to=None, date=None, loop=False, **opts):
        day = self._day(date)
        if action == 'render':
            report = data.build(day)
            os.makedirs(out, exist_ok=True)
            for name, _, body, *_ in send.attachments(report):
                path = os.path.join(out, name)
                with open(path, 'wb') as f:
                    f.write(body)
                self.stdout.write(f'Saved {path}')
        elif action == 'send':
            addresses = [a.strip() for a in (to or '').split(',') if a.strip()] or None
            run = send.send_now(to=addresses, cc=[] if addresses else None, today=day, sent_by='command line')
            if run.status != 'Sent':
                raise CommandError(run.detail)
            self.stdout.write(self.style.SUCCESS(f'Sent from {send.sender()} to {run.sent_to}.'))
        else:
            self.stdout.write(f'Daily report scheduler started; sending from {send.sender()}.')
            while True:
                try:
                    run = send.run_scheduled()
                    if run:
                        self.stdout.write(f'Daily report {run.day}: {run.status} {run.detail}'.strip())
                except Exception as exc:   # keep the loop alive, e.g. through a locked database
                    self.stderr.write(f'Daily report check failed: {exc}')
                    try:
                        send.heartbeat(error=f'{type(exc).__name__}: {exc}')
                    except Exception:
                        pass
                if not loop:
                    break
                close_old_connections()
                time.sleep(60)

    @staticmethod
    def _day(value):
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise CommandError('--date must look like 2026-12-08')
