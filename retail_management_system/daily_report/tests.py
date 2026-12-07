import datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from shops.models import (MonthlySales, PinnedProduct, ProductGroup, ProductSales, QuickLinkTarget, SalesRep,
                          SalesTarget, Shop, Site, SiteSales, SiteTarget)
from social.models import SocialCount

from . import data, render, send
from .models import Recipient, ReportSettings, SentReport

SAMOA = ZoneInfo('Pacific/Apia')
TODAY = datetime.date(2026, 12, 8)          # a Tuesday: trading day 7 of 27 in December 2026
DEC, NOV = datetime.date(2026, 12, 1), datetime.date(2026, 11, 1)
UPLOADED = datetime.datetime(2026, 12, 7, 10, 0, tzinfo=SAMOA)   # figures run to Mon 7 Dec: 6 trading days
OFFICE365 = {'TENANT_ID': 't', 'CLIENT_ID': 'c', 'CLIENT_SECRET': 's', 'SENDER': 'orders@ahliki.ws'}


def seed():
    SalesRep.objects.all().delete()
    Site.objects.all().delete()
    SalesRep.objects.create(key='grace', name='Grace', streams='Ministries', customer_types='ministr', order=1)
    shop = Shop.objects.create(name='Ministry of Health', customer_type='Ministry')
    MonthlySales.objects.create(shop=shop, month=DEC, sales=Decimal(6000))
    MonthlySales.objects.create(shop=shop, month=NOV, sales=Decimal(25000))
    SalesTarget.objects.create(manager='grace', month=DEC, amount=Decimal(30000))

    hq = Site.objects.create(name='ALW HQ', order=1)
    savaii = Site.objects.create(name='ALW Savaii', order=2)
    SiteSales.objects.create(site=hq, month=DEC, sales=Decimal(12000))
    SiteTarget.objects.create(site=hq, month=DEC, amount=Decimal(20000))
    SiteTarget.objects.create(site=savaii, month=DEC, amount=Decimal(10000))

    group = ProductGroup.objects.create(name='Tip Top', keywords='tip top')
    ProductSales.objects.create(product_code='TT1', product_name='TIP TOP BREAD', month=DEC, total_sales=Decimal(6000))
    QuickLinkTarget.objects.create(group=group, month=DEC, amount=Decimal(30000))
    PinnedProduct.objects.create(product_code='RICE')
    ProductSales.objects.create(product_code='RICE', product_name='RICE 10KG', month=DEC, total_sales=Decimal(5000))
    ProductSales.objects.create(product_code='RICE', product_name='RICE 10KG', month=datetime.date(2025, 12, 1),
                                total_sales=Decimal(10000))

    SocialCount.objects.create(company='farmer_joe', date=datetime.date(2026, 11, 28), facebook=1000, instagram=200)
    SocialCount.objects.create(company='farmer_joe', date=datetime.date(2026, 12, 5), facebook=1030, instagram=210)

    for model in (MonthlySales, SiteSales, ProductSales):
        model.objects.update(updated_at=UPLOADED)


class ReportDataTests(TestCase):
    def setUp(self):
        seed()
        self.report = data.build(TODAY)

    def test_month_and_trading_days(self):
        self.assertEqual(self.report['month'], DEC)
        self.assertEqual((self.report['days_done'], self.report['trading_days']), (7, 27))

    def test_corporate_forecast(self):
        corp = self.report['corporate']
        self.assertEqual((corp['covered'], corp['days'], corp['as_of']), (6, 27, datetime.date(2026, 12, 7)))
        grace = corp['rows'][0]
        self.assertEqual(grace['actual'], 6000)
        self.assertAlmostEqual(grace['projected'], 27000)   # 1,000 a trading day × 27
        self.assertEqual((grace['pct_projected'], grace['status'], grace['status_label']), (90, 'risk', 'Almost there'))
        self.assertEqual(corp['total']['target'], 30000)

    def test_sites_forecast(self):
        hq, savaii = self.report['sites']['rows']
        self.assertAlmostEqual(hq['projected'], 54000)
        self.assertEqual(hq['status'], 'on')
        self.assertEqual((savaii['actual'], savaii['status']), (0, 'off'))
        self.assertEqual(self.report['sites']['counts'], {'targeted': 2, 'meeting': 1, 'risk': 0, 'behind': 1})

    def test_products_forecast(self):
        rows = {r['name']: r for r in self.report['products']['rows']}
        self.assertEqual((rows['Tip Top']['target'], rows['Tip Top']['status']), (30000, 'risk'))   # 27,000 of 30,000
        rice = rows['RICE 10KG']
        self.assertEqual((rice['target'], rice['manual_target'], rice['status']), (10000, False, 'on'))   # last December

    def test_social_numbers(self):
        soc = self.report['social']
        fj = next(r for r in soc['rows'] if r['key'] == 'farmer_joe')
        self.assertEqual((fj['total'], fj['change'], fj['month_change']), (1240, 40, 40))
        self.assertEqual(soc['latest'], datetime.date(2026, 12, 5))

    def test_no_figures_yet(self):
        MonthlySales.objects.filter(month=DEC).delete()
        corp = data.build(TODAY)['corporate']
        self.assertFalse(corp['uploaded'])
        self.assertEqual(corp['rows'][0]['status_label'], 'No figures yet')

    def test_finished_month_counts_every_day(self):
        self.assertEqual(data.coverage(UPLOADED, NOV, TODAY)[:2], (25, 25))


class RenderTests(TestCase):
    def test_pdf_and_png(self):
        seed()
        report = data.build(TODAY)
        self.assertTrue(render.pdf_bytes(report).startswith(b'%PDF'))
        self.assertTrue(render.png_bytes(report, scale=1).startswith(b'\x89PNG'))

    def test_empty_database(self):
        SalesRep.objects.all().delete()
        Site.objects.all().delete()
        report = data.build(TODAY)
        self.assertTrue(render.pdf_bytes(report).startswith(b'%PDF'))
        import pypdfium2 as pdfium   # the image is the first page only, so all four sections must fit on it
        self.assertEqual(len(pdfium.PdfDocument(render.one_page_pdf(report))), 1)


@override_settings(OFFICE365=OFFICE365, DAILY_REPORT_SENDER='agent@ahliki.com')
class SendTests(TestCase):
    def setUp(self):
        seed()
        s = ReportSettings.load()
        Recipient.objects.create(settings=s, name='GM', email='gm@ahliki.ws')
        Recipient.objects.create(settings=s, email='cfo@ahliki.ws', copy=Recipient.CC)
        Recipient.objects.create(settings=s, email='old@ahliki.ws', active=False)

    @mock.patch('daily_report.send.office365.send_mail')
    def test_send_now(self, send_mail):
        run = send.send_now(today=TODAY, sent_by='admin')
        self.assertEqual(run.status, 'Sent')
        args, kwargs = send_mail.call_args
        self.assertEqual(args[0], ['gm@ahliki.ws'])
        self.assertEqual(kwargs['cc'], ['cfo@ahliki.ws'])
        self.assertEqual(kwargs['sender'], 'agent@ahliki.com')
        self.assertIn('Daily Management Report', args[1])
        names = [a[0] for a in kwargs['attachments']]
        self.assertEqual(names, ['Ah Liki daily report 2026-12-08.pdf', 'Ah Liki daily report 2026-12-08.png'])
        self.assertTrue(kwargs['attachments'][1][2].startswith(b'\x89PNG'))
        self.assertEqual(kwargs['attachments'][1][3], send.IMAGE_ID)   # the image is shown in the email, not attached
        self.assertIn(f'src="cid:{send.IMAGE_ID}"', args[2])
        self.assertEqual(len(kwargs['attachments'][0]), 3)                # the PDF stays an attachment

    @mock.patch('daily_report.send.office365.send_mail', side_effect=send.office365.Office365Error('HTTP 404: MailboxNotEnabledForRESTAPI'))
    def test_failure_is_recorded(self, send_mail):
        run = send.send_now(today=TODAY)
        self.assertEqual(run.status, 'Failed')
        self.assertIn('agent@ahliki.com is a mailbox', run.detail)

    def test_no_recipients(self):
        Recipient.objects.all().delete()
        run = send.send_now(today=TODAY)
        self.assertEqual(run.status, 'Failed')
        self.assertIn('No recipients', run.detail)


class InlineImageTests(TestCase):
    def test_graph_payload(self):
        from fe_orders import office365
        item = office365._file_attachment('r.png', 'image/png', b'x', 'daily-report')
        self.assertEqual((item['isInline'], item['contentId']), (True, 'daily-report'))
        self.assertNotIn('isInline', office365._file_attachment('r.pdf', 'application/pdf', b'x'))


@override_settings(OFFICE365=OFFICE365)
@mock.patch('daily_report.send.attachments', return_value=[('r.pdf', 'application/pdf', b'%PDF')])
class ScheduleTests(TestCase):
    def setUp(self):
        s = ReportSettings.load()
        ReportSettings.objects.update(start_date=datetime.date(2026, 1, 1))
        Recipient.objects.create(settings=s, email='gm@ahliki.ws')

    def at(self, day, hour, minute=0):
        return datetime.datetime.combine(day, datetime.time(hour, minute), SAMOA)

    @mock.patch('daily_report.send.office365.send_mail')
    def test_once_a_day_after_the_send_time(self, send_mail, _):
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 7, 0)))   # before 07:30
        run = send.run_scheduled(self.at(TODAY, 7, 31))
        self.assertEqual((run.status, run.day, run.sent_to), ('Sent', TODAY, 'gm@ahliki.ws'))
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 9, 0)))   # already sent today
        self.assertEqual(send_mail.call_count, 1)
        send.run_scheduled(self.at(TODAY + datetime.timedelta(days=1), 7, 45))
        self.assertEqual(send_mail.call_count, 2)

    def test_history_older_than_a_week_is_deleted(self, _):
        for age in (0, 7, 8, 30):
            SentReport.objects.create(day=TODAY - datetime.timedelta(days=age), kind='manual', status='Sent')
        send.run_scheduled(self.at(TODAY, 6))
        kept = sorted((TODAY - r.day).days for r in SentReport.objects.all())
        self.assertEqual(kept, [0, 7])

    @mock.patch('daily_report.send.office365.send_mail')
    def test_start_and_end_dates(self, send_mail, _):
        ReportSettings.objects.update(start_date=TODAY + datetime.timedelta(days=1), end_date=TODAY + datetime.timedelta(days=2))
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 8)))                              # before the start
        self.assertIsNotNone(send.run_scheduled(self.at(TODAY + datetime.timedelta(days=1), 8)))
        self.assertIsNone(send.run_scheduled(self.at(TODAY + datetime.timedelta(days=3), 8)))  # after the end
        self.assertEqual(send_mail.call_count, 1)

    def test_repeat_rules(self, _):
        s = ReportSettings.load()
        s.start_date = datetime.date(2026, 1, 1)
        week = [TODAY + datetime.timedelta(days=i) for i in range(7)]   # Tue 8 to Mon 14 Dec

        def days(**kw):
            for k, v in kw.items():
                setattr(s, k, v)
            return [d.day for d in week if s.sends_on(d)]
        self.assertEqual(days(repeat='daily'), [8, 9, 10, 11, 12, 13, 14])
        self.assertEqual(days(repeat='trading'), [8, 9, 10, 11, 12, 14])
        self.assertEqual(days(repeat='weekdays'), [8, 9, 10, 11, 14])
        self.assertEqual(days(repeat='weekly', weekdays='04'), [11, 14])                     # Mondays and Fridays
        self.assertEqual(days(repeat='monthly', month_day=10), [10])
        self.assertEqual(days(repeat='once', start_date=datetime.date(2026, 12, 12)), [12])
        s.repeat, s.month_day = 'monthly', 31
        self.assertTrue(s.sends_on(datetime.date(2027, 2, 28)))                               # the last day of a short month

    def test_next_send(self, _):
        s = ReportSettings.load()
        s.start_date, s.repeat = datetime.date(2026, 1, 1), 'trading'
        self.assertEqual(s.next_send(self.at(TODAY, 7)), self.at(TODAY, 7, 30))
        saturday = datetime.date(2026, 12, 12)
        self.assertEqual(s.next_send(self.at(saturday, 9)), self.at(saturday, 9))   # due, not sent yet: goes now
        self.assertEqual(s.next_send(self.at(saturday, 9), done_today=True), self.at(datetime.date(2026, 12, 14), 7, 30))
        s.repeat = 'once'
        self.assertIsNone(s.next_send(self.at(TODAY, 9)))

    @mock.patch('daily_report.send.office365.send_mail')
    def test_not_on_sundays_or_when_off(self, send_mail, _):
        self.assertIsNone(send.run_scheduled(self.at(datetime.date(2026, 12, 13), 8)))   # a Sunday
        ReportSettings.objects.update(enabled=False)
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 8)))
        send_mail.assert_not_called()

    @mock.patch('daily_report.send.office365.send_mail', side_effect=send.office365.Office365Error('HTTP 503'))
    def test_failed_send_is_retried_three_times(self, send_mail, _):
        self.assertEqual(send.run_scheduled(self.at(TODAY, 8)).status, 'Failed')
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 8, 1)))   # not again straight away
        for attempt in (2, 3):
            SentReport.objects.update(updated_at=timezone.now() - datetime.timedelta(minutes=11))
            self.assertEqual(send.run_scheduled(self.at(TODAY, 9)).attempts, attempt)
        SentReport.objects.update(updated_at=timezone.now() - datetime.timedelta(minutes=11))
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 10)))
        self.assertEqual(send_mail.call_count, 3)

    @mock.patch('daily_report.send.office365.send_mail')
    def test_scheduler_heartbeat_and_today(self, send_mail, _):
        s = ReportSettings.load()
        self.assertFalse(send.scheduler_state(s)[0])                    # never checked: not running
        self.assertIn('Goes at 07:30', send.today_state(s, self.at(TODAY, 7)))
        send.run_scheduled(self.at(TODAY, 7, 31))
        s = ReportSettings.load()
        self.assertTrue(send.scheduler_state(s)[0])
        self.assertIn('Sent at', send.today_state(s, self.at(TODAY, 8)))
        ReportSettings.objects.update(checked_at=timezone.now() - datetime.timedelta(minutes=20))
        running, words = send.scheduler_state(ReportSettings.load())
        self.assertFalse(running)
        self.assertIn('Always On', words)

    @mock.patch('daily_report.send.office365.send_mail')
    def test_waits_for_recipients(self, send_mail, _):
        Recipient.objects.all().delete()
        self.assertIsNone(send.run_scheduled(self.at(TODAY, 8)))
        self.assertFalse(SentReport.objects.exists())


@override_settings(OFFICE365=OFFICE365)
class AdminTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser('boss', 'boss@ahliki.ws', 'pw')
        self.client.force_login(user)

    def test_settings_page_and_previews(self):
        page = self.client.get(reverse('admin:daily_report_reportsettings_changelist'), follow=True)
        self.assertContains(page, 'agent@ahliki.com')
        self.assertContains(page, 'Preview PDF')
        self.assertContains(page, 'Next send')
        self.assertContains(page, 'Scheduler')
        self.assertContains(page, "Today&#x27;s report")

    def test_saving_the_schedule(self):
        url = reverse('admin:daily_report_reportsettings_change', args=[ReportSettings.load().pk])
        form = {'enabled': 'on', 'start_date': '2026-12-08', 'end_date': '', 'send_time': '06:45', 'repeat': 'weekly',
                'weekdays': ['0', '3'], 'month_day': '',
                'recipients-TOTAL_FORMS': '1', 'recipients-INITIAL_FORMS': '0',
                'recipients-0-name': 'Me', 'recipients-0-email': 'me@ahliki.com', 'recipients-0-copy': 'to',
                'recipients-0-active': 'on'}
        self.assertEqual(self.client.post(url, form).status_code, 302)
        s = ReportSettings.load()
        self.assertEqual((s.repeat, s.weekdays, s.send_time), ('weekly', '03', datetime.time(6, 45)))
        self.assertEqual(s.to_addresses(), ['me@ahliki.com'])
        form['weekdays'] = []
        self.assertContains(self.client.post(url, form), 'Pick at least one day of the week.')
        pdf = self.client.get(reverse('admin:daily_report_preview_pdf'))
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        png = self.client.get(reverse('admin:daily_report_preview_png'))
        self.assertEqual(png['Content-Type'], 'image/png')

    @mock.patch('daily_report.send.office365.send_mail')
    def test_send_now_button(self, send_mail):
        Recipient.objects.create(settings=ReportSettings.load(), email='gm@ahliki.ws')
        page = self.client.post(reverse('admin:daily_report_send_now'), follow=True)
        self.assertContains(page, 'Daily report sent to gm@ahliki.ws')
        self.assertEqual(SentReport.objects.get().sent_by, 'boss')
