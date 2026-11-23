"""The redesign: the executive dashboard, the Atlas client details, the client profile, the FE home, the reports
centre and the locally served front-end libraries. Mostly about who sees what, since the new pages show more."""
from datetime import date

from django.contrib.auth.models import Group, User
from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings
from django.urls import reverse

from . import corporate
from .models import CustomerProductSales, MonthlySales, SalesRep, SalesTarget, Shop


def _user(name, *groups, **extra):
    user = User.objects.create_user(name, password='pw', **extra)
    for g in groups:
        user.groups.add(Group.objects.get(name=g))
    return user


class ExecutiveDashboardTests(TestCase):
    def setUp(self):
        SalesRep.objects.all().delete()
        self.grace = _user('grace', 'Sales')
        SalesRep.objects.create(key='grace', name='Grace', streams='Ministries', customer_types='ministr',
                                color='#7C3AED', order=1, user=self.grace)
        SalesRep.objects.create(key='ruth', name='Ruth', streams='Banks', customer_types='bank', color='#0EA5E9', order=2)
        today = date.today()
        self.month = today.replace(day=1)
        for key, ctype, now, before in (('grace', 'Ministry', 500, 400), ('ruth', 'Bank', 777, 1000)):
            shop = Shop.objects.create(name=f'{key} client', customer_code=key.upper(), customer_type=ctype, island='Upolu')
            MonthlySales.objects.create(shop=shop, month=self.month, sales=now)
            MonthlySales.objects.create(shop=shop, month=self.month.replace(year=today.year - 1), sales=before)
            SalesTarget.objects.create(manager=key, month=self.month, amount=1000)

    def get(self, user, **params):
        self.client.force_login(user)
        return self.client.get(reverse('dashboard'), params)

    def test_manager_figures_match_corporate_sales(self):
        ctx = self.get(_user('boss', 'Manager')).context
        corp = ctx['corp']
        summary, _ = corporate.year_summary(date.today().year)
        self.assertEqual(corp['ytd_actual'], sum(m['ytd_actual'] for m in summary))
        ytd = next(t for t in corporate.combined_summary(summary)['tables'] if t['key'] == 'ytd')
        self.assertEqual(corp['growth_pct'], ytd['total']['fin_variance_pct'])
        self.assertEqual(corp['ytd_pct'], round((500 + 777) / 2000 * 100))
        self.assertEqual([s['key'] for s in corp['streams']], ['grace', 'ruth'])
        self.assertEqual(corp['month']['actual'], 1277)

    def test_stream_filter(self):
        corp = self.get(_user('boss', 'Manager'), stream='ruth').context['corp']
        self.assertEqual([m['key'] for m in corp['reps']], ['ruth'])
        self.assertEqual(corp['ytd_actual'], 777)
        self.assertEqual(corp['month']['actual'], 777)

    def test_rep_only_gets_their_own_stream(self):
        page = self.get(self.grace, stream='ruth')   # asking for someone else's stream changes nothing
        corp = page.context['corp']
        self.assertEqual((corp['own'], [m['key'] for m in corp['reps']], corp['all_reps']), ('grace', ['grace'], []))
        html = page.content.decode()   # client names are on All Clients for everyone; other reps' sales are not
        self.assertNotIn('Ruth', html)
        self.assertNotIn('#0EA5E9', html)
        self.assertNotIn('777', html)

    def test_marketing_gets_no_sales_figures(self):
        page = self.get(_user('mk', 'Marketing'))
        self.assertIsNone(page.context['corp'])
        self.assertIsNone(page.context['site_perf'])
        html = page.content.decode()
        self.assertNotIn('/corporate-sales/', html)
        for figure in ('1,277', '1277', '777'):
            self.assertNotIn(figure, html)
        self.assertIn('Field Executive Operations', html)
        self.assertIn('Sponsorships', html)

    def test_sales_gets_no_marketing_or_fe(self):
        ctx = self.get(_user('sl', 'Sales')).context
        self.assertIsNone(ctx['fe'])
        self.assertEqual(ctx['marketing'], {})
        self.assertIsNotNone(ctx['corp'])

    def test_bad_filters_fall_back(self):
        page = self.get(_user('boss', 'Manager'), year='abc', month='zz', stream='<b>')
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context['corp']['year'], date.today().year)
        self.assertEqual(page.context['corp']['stream'], '')

    def test_projection_is_labelled(self):
        corp = self.get(_user('boss', 'Manager')).context['corp']
        if corp['month']['in_progress']:
            self.assertContains(self.client.get(reverse('dashboard')), 'Projection — not confirmed sales')

    def test_social_counts_are_labelled_as_recorded(self):
        self.assertContains(self.get(_user('boss', 'Manager')), 'Recorded follower counts')


class AtlasClientDetailsTests(TestCase):
    """Customer code, type and photos on the Atlas only for those who can open the client's page."""

    def setUp(self):
        Shop.objects.create(name='Jane Store', customer_code='C9', customer_type='Retail', address='Apia')

    def shop(self, user):
        self.client.force_login(user)
        data = self.client.get(reverse('atlas')).context['atlas_data']
        return data['details'], data['shops'][0]

    def test_office_levels_get_details(self):
        for user in (_user('m', 'Manager'), _user('s', 'Sales'), _user('k', 'Marketing')):
            details, shop = self.shop(user)
            self.assertTrue(details)
            self.assertEqual((shop['code'], shop['type'], shop['photos']), ('C9', 'Retail', []))

    def test_read_only_and_fe_levels_get_the_map_as_before(self):
        for user in (_user('f', 'Financial Controller'), _user('fe', 'fe_boys'), _user('soc', 'Social'), _user('none')):
            details, shop = self.shop(user)
            self.assertFalse(details)
            for key in ('code', 'type', 'photos'):
                self.assertNotIn(key, shop)


class ClientProfileTests(TestCase):
    def setUp(self):
        from fe_orders.models import Order
        self.shop = Shop.objects.create(name='Jane Store', customer_code='C1', customer_type='Ministry')
        CustomerProductSales.objects.create(shop=self.shop, product_code='P1', product_name='Sun Rice 20kg',
                                            month=date(2026, 5, 1), sales=321)
        self.order = Order.objects.create(shop=self.shop, placed_by=_user('fe', 'fe_boys'))

    def page(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('shop_detail', args=[self.shop.pk])).content.decode()

    def test_manager_sees_products_and_orders(self):
        html = self.page(_user('m', 'Manager'))
        self.assertIn('Sun Rice 20kg', html)
        self.assertIn(reverse('fe_order_detail', args=[self.order.pk]), html)

    def test_marketing_sees_orders_but_no_sales(self):
        html = self.page(_user('k', 'Marketing'))
        self.assertNotIn('Sun Rice 20kg', html)
        self.assertNotIn('Monthly Sales', html)
        self.assertIn(reverse('fe_order_detail', args=[self.order.pk]), html)

    def test_sales_sees_products_but_no_fe_orders(self):
        html = self.page(_user('s', 'Sales'))
        self.assertIn('Sun Rice 20kg', html)
        self.assertNotIn(reverse('fe_order_detail', args=[self.order.pk]), html)
        self.assertNotIn(reverse('edit_shop', args=[self.shop.pk]), html)


class FEHomeTests(TestCase):
    def test_counts_are_the_field_executives_own(self):
        from fe_orders.models import Order
        shop = Shop.objects.create(name='Jane Store')
        me, other = _user('fe1', 'fe_boys'), _user('fe2', 'fe_boys')
        Order.objects.create(shop=shop, placed_by=me)
        Order.objects.create(shop=shop, placed_by=other, status='Delivered')
        self.client.force_login(me)
        ctx = self.client.get(reverse('fe_home')).context
        self.assertEqual(dict(ctx['order_statuses']), {'Pending': 1, 'Confirmed': 0, 'Delivered': 0, 'Cancelled': 0})
        self.assertEqual(len(ctx['recent_orders']), 1)


class ReportsCentreTests(TestCase):
    def test_hr_report_only_with_the_hr_permission(self):
        self.client.force_login(_user('m', 'Manager'))
        self.assertNotIn(reverse('hr_employees_export'), self.client.get(reverse('reports')).content.decode())
        self.client.force_login(_user('root', is_superuser=True))
        self.assertIn(reverse('hr_employees_export'), self.client.get(reverse('reports')).content.decode())


class LocalAssetsTests(TestCase):
    """Bootstrap, Chart.js, Leaflet and the fonts come from our own static files, not a CDN."""

    def test_vendored_files_are_there(self):
        for path in ('vendor/bootstrap/bootstrap.min.css', 'vendor/bootstrap/bootstrap.bundle.min.js',
                     'vendor/chartjs/chart.umd.min.js', 'vendor/leaflet/leaflet.js', 'vendor/leaflet/leaflet.css',
                     'vendor/markercluster/leaflet.markercluster.js', 'vendor/leaflet-heat/leaflet-heat.js',
                     'vendor/flatpickr/flatpickr.min.js', 'vendor/html2canvas/html2canvas.min.js',
                     'vendor/fonts/inter-latin-wght-normal.woff2', 'sms/sms.css', 'sms/sms.js', 'sms/sms-charts.js'):
            self.assertTrue(finders.find(path), path)

    @override_settings(OFFICE365={})
    def test_pages_load_nothing_from_a_cdn(self):
        self.client.force_login(_user('m', 'Manager'))
        for url in (reverse('dashboard'), reverse('atlas'), reverse('analytics'), reverse('car_allocations'),
                    reverse('career_connect'), reverse('login')):
            html = self.client.get(url).content.decode()
            for host in ('cdn.jsdelivr.net', 'fonts.googleapis.com', 'unpkg.com'):
                self.assertNotIn(host, html, url)
