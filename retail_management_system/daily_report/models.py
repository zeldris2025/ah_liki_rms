"""The daily management report: who gets it, when it goes, and a record of every send.

The report itself (corporate sales, sites sales, social numbers and the Product Sales quick links, each with this
month's forecast) is put together in daily_report.data, drawn as a PDF and a PNG in daily_report.render, and emailed
from DAILY_REPORT_SENDER (agent@ahliki.com) in daily_report.send.
"""
import datetime

from django.db import models


WEEKDAYS = [('0', 'Mon'), ('1', 'Tue'), ('2', 'Wed'), ('3', 'Thu'), ('4', 'Fri'), ('5', 'Sat'), ('6', 'Sun')]


class ReportSettings(models.Model):
    """The one set of daily report settings, edited in the admin panel (Daily Report → Settings and recipients)."""
    ONCE, DAILY, TRADING, WEEKDAYS_ONLY, WEEKLY, MONTHLY = 'once', 'daily', 'trading', 'weekdays', 'weekly', 'monthly'
    REPEATS = [
        (ONCE, 'Once only, on the start date'),
        (DAILY, 'Every day'),
        (TRADING, 'Every trading day (Monday to Saturday)'),
        (WEEKDAYS_ONLY, 'Every weekday (Monday to Friday)'),
        (WEEKLY, 'On the days of the week picked below'),
        (MONTHLY, 'Once a month, on the day of the month below'),
    ]

    enabled      = models.BooleanField('Sending is on', default=True,
                                       help_text='Untick to stop the scheduled email (Send now below still works).')
    start_date   = models.DateField(default=datetime.date.today,
                                    help_text='The first day it may go (office date, Samoa). For "Once only", the day it goes.')
    end_date     = models.DateField(null=True, blank=True, help_text='Optional: the last day it may go. Leave blank to keep going.')
    send_time    = models.TimeField(default=datetime.time(7, 30),
                                    help_text='Office time (Samoa). It goes at, or within a minute or two of, this time.')
    repeat       = models.CharField('Repeat', max_length=10, choices=REPEATS, default=TRADING)
    weekdays     = models.CharField('Days of the week', max_length=7, blank=True, default='',
                                    help_text='For "On the days of the week picked below".')
    month_day    = models.PositiveSmallIntegerField('Day of the month', null=True, blank=True,
                                                    help_text='For "Once a month": 1–31. In a shorter month it goes on the last day.')
    updated_at   = models.DateTimeField(auto_now=True)
    # Written by the scheduler (manage.py daily_report run --loop) each minute, so the admin page can say it is running
    checked_at   = models.DateTimeField('Scheduler last checked', null=True, blank=True, editable=False)
    check_error  = models.CharField(max_length=300, blank=True, editable=False)

    def clean(self):
        from django.core.exceptions import ValidationError
        errors = {}
        if self.end_date and self.start_date and self.end_date < self.start_date:
            errors['end_date'] = 'The end date is before the start date.'
        if self.repeat == self.WEEKLY and not self.weekdays:
            errors['weekdays'] = 'Pick at least one day of the week.'
        if self.repeat == self.MONTHLY and not (self.month_day and 1 <= self.month_day <= 31):
            errors['month_day'] = 'Give a day of the month from 1 to 31.'
        if errors:
            raise ValidationError(errors)

    def sends_on(self, day):
        """Whether the schedule sends on this office date (whatever the time)."""
        if self.start_date and day < self.start_date:
            return False
        if self.end_date and day > self.end_date:
            return False
        if self.repeat == self.ONCE:
            return day == self.start_date
        if self.repeat == self.TRADING:
            return day.weekday() != 6
        if self.repeat == self.WEEKDAYS_ONLY:
            return day.weekday() < 5
        if self.repeat == self.WEEKLY:
            return str(day.weekday()) in self.weekdays
        if self.repeat == self.MONTHLY:
            import calendar
            last = calendar.monthrange(day.year, day.month)[1]
            return bool(self.month_day) and day.day == min(self.month_day, last)
        return True   # every day

    def next_send(self, now, done_today=False):
        """The next date and time the schedule sends at or after `now` (an office-time datetime), or None.
        done_today: today's scheduled report has gone already, so the next one is tomorrow at the earliest."""
        if not self.enabled:
            return None
        day = now.date()
        if done_today:
            day += datetime.timedelta(days=1)
        elif now.time() >= self.send_time:
            if self.sends_on(day):   # due and not sent yet: the scheduler sends it within a minute
                return now.replace(second=0, microsecond=0)
            day += datetime.timedelta(days=1)
        for _ in range(400):
            if self.end_date and day > self.end_date:
                return None
            if self.sends_on(day):
                return datetime.datetime.combine(day, self.send_time, now.tzinfo)
            day += datetime.timedelta(days=1)
        return None

    def describe(self):
        if self.repeat == self.WEEKLY:
            days = ', '.join(label for value, label in WEEKDAYS if value in self.weekdays) or 'no days picked'
            return f'Every {days}'
        if self.repeat == self.MONTHLY:
            return f'Monthly, on day {self.month_day}'
        return self.get_repeat_display()

    class Meta:
        verbose_name = 'Settings and recipients'
        verbose_name_plural = 'Settings and recipients'

    def __str__(self):
        return 'Daily report settings'

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def save(self, *args, **kwargs):
        self.pk = 1   # there is only ever one
        super().save(*args, **kwargs)

    def to_addresses(self):
        return [r.email for r in self.recipients.filter(active=True, copy=Recipient.TO)]

    def cc_addresses(self):
        return [r.email for r in self.recipients.filter(active=True, copy=Recipient.CC)]


class Recipient(models.Model):
    """Someone the daily report is emailed to, e.g. the General Manager."""
    TO, CC = 'to', 'cc'
    COPY_CHOICES = [(TO, 'To'), (CC, 'Cc')]

    settings = models.ForeignKey(ReportSettings, on_delete=models.CASCADE, related_name='recipients', default=1)
    name     = models.CharField(max_length=100, blank=True)
    email    = models.EmailField()
    copy     = models.CharField('Send as', max_length=2, choices=COPY_CHOICES, default=TO)
    active   = models.BooleanField(default=True, help_text='Untick to stop sending to them without removing them.')

    class Meta:
        ordering = ['copy', 'name', 'email']
        constraints = [models.UniqueConstraint(fields=['settings', 'email'], name='daily_report_recipient_once')]

    def __str__(self):
        return f'{self.name} <{self.email}>' if self.name else self.email


class SentReport(models.Model):
    """One send of the report: the scheduled one each day, or one sent by hand from the admin or the command line.
    Only one scheduled send per day: the database refuses a second, so two servers can't both send it."""
    SCHEDULED, MANUAL = 'scheduled', 'manual'
    KINDS = [(SCHEDULED, 'Daily'), (MANUAL, 'Sent by hand')]

    day        = models.DateField(help_text='The office date the report is for')
    kind       = models.CharField(max_length=10, choices=KINDS, default=SCHEDULED)
    status     = models.CharField(max_length=20, default='Sending')   # Sending, Sent, Failed
    attempts   = models.PositiveSmallIntegerField(default=0)
    sent_to    = models.TextField(blank=True)
    detail     = models.TextField(blank=True, help_text='Why it failed, if it did')
    sent_by    = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'sent report'
        constraints = [models.UniqueConstraint(fields=['day'], condition=models.Q(kind='scheduled'),
                                               name='one_scheduled_daily_report_per_day')]

    def __str__(self):
        return f'{self.get_kind_display()} report · {self.day:%d %b %Y} · {self.status}'
