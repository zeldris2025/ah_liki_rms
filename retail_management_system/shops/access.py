"""Office access levels: Sales, Marketing and Manager, plus the two Finance levels.

A user's level comes from their group (Sales / Marketing / Manager / Financial Controller / Finance Staff).
Superusers are Managers. Sales and Marketing each have areas they can't open, and neither can edit or delete
clients, or download or export anything. Staff with no level only get a read-only Ah Liki Atlas (sign-in lands them there).
Finance only get their dashboard, a read-only Ah Liki Atlas and Car Allocations (the Finance cars).
HR only get the Career Connect HR dashboard and vacancies pages (and the public portal).
Social only get their dashboard, the Social analytics, a read-only Ah Liki Atlas, Social #s and Car Allocations.
Product QTY Sales only get their dashboard, the analytics and Product QTY, and can download those pages' CSV reports.
"""
from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve

from aj_sales.access import AJ_GROUP, AJ_URL_NAMES
from career_connect.access import HR_ALLOWED, HR_DOWNLOADS, HR_GROUP, PUBLIC_URL_NAMES as CAREER_CONNECT_PUBLIC
from social.access import SOCIAL_GROUP, SOCIAL_URL_NAMES

SALES, MARKETING, MANAGER = 'Sales', 'Marketing', 'Manager'
ROLES = (SALES, MARKETING, MANAGER)
FINANCIAL_CONTROLLER, FINANCE_STAFF = 'Financial Controller', 'Finance Staff'
FINANCE_ROLES = (FINANCIAL_CONTROLLER, FINANCE_STAFF)

# Car Allocations and the bell, for the access levels with an allow-list
CAR_URL_NAMES = {'car_allocations', 'car_bookings', 'car_booking_search', 'car_book', 'car_booking_edit',
                 'car_booking_cancel', 'car_booking_approve', 'car_booking_decline',
                 'notifications', 'notifications_read'}
# The only pages Finance can open (the Atlas without its pin-moving URL, so it's read-only)
FINANCE_ALLOWED = {'login', 'logout', 'dashboard', 'atlas'} | CAR_URL_NAMES | CAREER_CONNECT_PUBLIC
# The only pages Social can open (the Atlas read-only too; their dashboard is the Social one)
SOCIAL_ALLOWED = {'login', 'logout', 'dashboard', 'atlas'} | CAR_URL_NAMES | SOCIAL_URL_NAMES | CAREER_CONNECT_PUBLIC
# The only pages staff with no access level can open: the Atlas, read-only (no pin-moving URL)
VIEWER_ALLOWED = {'login', 'logout', 'atlas'} | CAREER_CONNECT_PUBLIC
# The only pages Product QTY Sales can open (their dashboard is the QTY one)
AJ_ALLOWED = {'login', 'logout', 'dashboard'} | AJ_URL_NAMES

# URL names in each restricted area. Anything not listed (dashboard, clients, territories, atlas) is open to everyone.
AREAS = {
    'corporate_sales': {'corporate_sales', 'corporate_targets', 'corporate_manager', 'site_sales_entry',
                        'business_list', 'add_business', 'edit_business', 'delete_business'},
    # Changing or deleting a client (All Clients and HORECA Clients): Managers only. Viewing and adding aren't in here
    'edit_clients':    {'edit_shop', 'delete_shop', 'edit_business', 'delete_business'},
    'product_sales':   {'product_sales', 'product_sales_pin', 'quick_link_targets',
                        'product_group_add', 'product_group_edit', 'product_sales_export'},
    'promotions':      {'promotion_list', 'add_promotion', 'edit_promotion'},
    'sponsorships':    {'sponsorship_list', 'add_sponsorship', 'edit_sponsorship', 'delete_sponsorship',
                        'import_sponsorships'},
    'fe_ordering':     {'sales_export', 'product_list', 'product_add', 'product_edit', 'product_toggle',
                        'product_delete', 'product_import', 'product_template', 'product_export'},  # plus every fe_* URL
    'monthly_sales':   {'monthly_sales'},
    'analytics':       {'analytics'},   # Managers only
    'audit':           {'audit_log'},   # the Audit Log: Managers only
    'social':          SOCIAL_URL_NAMES,   # Social #s and their analytics: Managers (and the Social level)
    'aj':              AJ_URL_NAMES,       # Product QTY Sales: Managers (and the Product QTY Sales level)
    'surveys':         {'survey_list', 'add_survey', 'survey_detail', 'edit_survey', 'delete_survey', 'survey_analysis',
                        'add_survey_response', 'import_survey_responses', 'import_surveys', 'edit_survey_response', 'delete_survey_response'},
    'reports':         {'reports', 'download_report'},
    # Survey and sponsorship CSV imports sit under their own areas, so Marketing can use them without Bulk Import
    'bulk_import':     {'import_shops', 'import_monthly_sales', 'import_product_sales', 'import_businesses',
                        'product_import', 'import_customer_product_sales', 'import_site_sales', 'download_site_sales_template',
                        'download_shop_template', 'download_business_template', 'download_sponsorship_template',
                        'download_survey_template', 'download_sales_template', 'download_product_sales_template',
                        'download_customer_product_sales_template', 'product_template'},
}

BLOCKED = {
    SALES:     {'edit_clients', 'product_sales', 'promotions', 'sponsorships', 'fe_ordering',
                'monthly_sales', 'surveys', 'reports', 'bulk_import', 'analytics', 'social', 'aj', 'audit'},   # Insights = monthly sales, surveys, reports
    MARKETING: {'edit_clients', 'corporate_sales', 'product_sales', 'monthly_sales', 'reports', 'bulk_import', 'analytics', 'social', 'aj', 'audit'},
    MANAGER:   set(),
}

# Downloads and exports: Managers only
EXPORT_URLS = {'download_report', 'aj_template', 'product_sales_export', 'product_export', 'sales_export', 'product_template',
               'download_shop_template', 'download_business_template', 'download_sponsorship_template',
               'download_survey_template', 'download_sales_template', 'download_product_sales_template',
               'download_customer_product_sales_template', 'download_site_sales_template'}


def roles_of(user):
    if not user.is_authenticated:
        return set()
    if user.is_superuser:
        return {MANAGER}
    return set(user.groups.filter(name__in=ROLES).values_list('name', flat=True))


def finance_roles_of(user):
    if not user.is_authenticated or user.is_superuser:
        return set()
    return set(user.groups.filter(name__in=FINANCE_ROLES).values_list('name', flat=True))


def is_finance(user):
    """In a Finance group and no office level (someone with both keeps their office access)."""
    return bool(finance_roles_of(user)) and not roles_of(user)


def is_hr(user):
    """In the HR group and no office or Finance level (someone with both keeps their other access)."""
    return (user.is_authenticated and not user.is_superuser and not roles_of(user) and not finance_roles_of(user)
            and user.groups.filter(name=HR_GROUP).exists())


def is_social(user):
    """In the Social group and no office, Finance or HR level (someone with both keeps their other access)."""
    return (user.is_authenticated and not user.is_superuser and not roles_of(user) and not finance_roles_of(user)
            and user.groups.filter(name=SOCIAL_GROUP).exists() and not is_hr(user))


def is_aj(user):
    """In the Product QTY Sales group and no office, Finance, HR or Social level (someone with both keeps their other access)."""
    return (user.is_authenticated and not user.is_superuser and not roles_of(user) and not finance_roles_of(user)
            and user.groups.filter(name=AJ_GROUP).exists() and not is_hr(user) and not is_social(user))


def is_viewer(user):
    """No access level at all: no office, Finance, HR, Social or Product QTY Sales group."""
    return (user.is_authenticated and not user.is_superuser and not roles_of(user) and not finance_roles_of(user)
            and not is_hr(user) and not is_social(user) and not is_aj(user))


def blocked_areas(user):
    """Areas this user can't open. Several levels combine: an area is open if any of them allows it."""
    roles = roles_of(user)
    if not roles:
        return set().union(*BLOCKED.values())
    return set.intersection(*(BLOCKED[r] for r in roles))


def areas_of(url_name):
    """Every area a URL belongs to (e.g. the product CSV import is both FE Ordering and Bulk Import)."""
    areas = {area for area, names in AREAS.items() if url_name in names}
    if url_name.startswith('fe_'):
        areas.add('fe_ordering')
    return areas


def can_see_sales(request):
    """Client sales figures belong to Corporate Sales and Monthly Sales; Marketing has neither."""
    return not {'corporate_sales', 'monthly_sales'} <= getattr(request, 'blocked_areas', set())


def role_label(user):
    if is_hr(user):
        return HR_GROUP
    if is_social(user):
        return SOCIAL_GROUP
    if is_aj(user):
        return AJ_GROUP
    if is_finance(user):
        return FINANCIAL_CONTROLLER if FINANCIAL_CONTROLLER in finance_roles_of(user) else FINANCE_STAFF
    roles = roles_of(user)
    for r in (MANAGER, MARKETING, SALES):
        if r in roles:
            return r
    return 'No access level'


class RoleAccessMiddleware:
    """Keeps Sales and Marketing out of their blocked areas and stops every download for them."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        # FE users are handled by FEAccessMiddleware; anonymous users by @login_required
        request.is_finance = request.is_hr = request.is_social = request.is_aj = request.is_viewer = False
        if not user.is_authenticated or getattr(request, 'is_fe', False):
            request.blocked_areas, request.can_export = set(), True
            return self.get_response(request)
        if is_finance(user):
            return self.finance(request)
        if is_hr(user):
            return self.hr(request)
        if is_social(user):
            return self.social(request)
        if is_aj(user):
            return self.aj(request)
        if is_viewer(user):
            return self.viewer(request)

        request.can_export = MANAGER in roles_of(user)
        request.blocked_areas = blocked_areas(user)
        if not request.can_export:
            try:
                match = resolve(request.path_info)
            except Resolver404:
                match = None
            if match:
                name = match.url_name or ''
                if match.app_name == 'admin':
                    return deny(request, 'the admin site')
                if areas_of(name) & request.blocked_areas:
                    return deny(request, 'this page')
                if name in EXPORT_URLS or 'export' in request.GET:
                    return deny(request, 'downloads and exports')

        response = self.get_response(request)
        # Safety net: whatever the page, a non-Manager never receives a file download
        if not request.can_export and 'attachment' in response.get('Content-Disposition', ''):
            return deny(request, 'downloads and exports')
        return response

    def finance(self, request):
        """Finance: an allow-list of pages, no admin, no downloads."""
        from django.conf import settings
        request.is_finance, request.can_export, request.blocked_areas = True, False, set(AREAS)
        if not request.path_info.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            try:
                match = resolve(request.path_info)
            except Resolver404:
                match = None   # Django's normal 404
            if match and (match.app_name == 'admin' or (match.url_name or '') not in FINANCE_ALLOWED):
                return deny(request, 'the admin site' if match.app_name == 'admin' else 'this page')
        response = self.get_response(request)
        if 'attachment' in response.get('Content-Disposition', ''):
            return deny(request, 'downloads and exports')
        return response

    def hr(self, request):
        """HR: the HR dashboard, the vacancies pages and the public portal only. The dashboard (where sign-in lands) sends them to
        the HR dashboard."""
        from django.conf import settings
        request.is_hr, request.can_export, request.blocked_areas = True, False, set(AREAS)
        name = ''
        if not request.path_info.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            try:
                match = resolve(request.path_info)
            except Resolver404:
                match = None
            name = (match.url_name or '') if match else ''
            if match and match.app_name != 'admin' and name == 'dashboard':
                return redirect('hr_dashboard')
            if match and (match.app_name == 'admin' or name not in HR_ALLOWED):
                return deny(request, 'the admin site' if match.app_name == 'admin' else 'this page')
        response = self.get_response(request)
        if 'attachment' in response.get('Content-Disposition', '') and name not in HR_DOWNLOADS:
            return deny(request, 'downloads and exports')
        return response

    def social(self, request):
        """Social: an allow-list of SMS pages (their dashboard, Social #s and analytics, the Atlas, the cars),
        no admin, no downloads."""
        from django.conf import settings
        request.is_social, request.can_export = True, False
        request.blocked_areas = set(AREAS) - {'social'}
        if not request.path_info.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            try:
                match = resolve(request.path_info)
            except Resolver404:
                match = None
            if match and (match.app_name == 'admin' or (match.url_name or '') not in SOCIAL_ALLOWED):
                return deny(request, 'the admin site' if match.app_name == 'admin' else 'this page')
        response = self.get_response(request)
        if 'attachment' in response.get('Content-Disposition', ''):
            return deny(request, 'downloads and exports')
        return response

    def aj(self, request):
        """Product QTY Sales: an allow-list of pages (their dashboard, analytics, Product QTY and its upload), no admin.
        Unlike the other allow-listed levels they can download, but only from their own pages."""
        from django.conf import settings
        request.is_aj, request.can_export = True, True
        request.blocked_areas = set(AREAS) - {'aj'}
        if not request.path_info.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            try:
                match = resolve(request.path_info)
            except Resolver404:
                match = None
            if match and (match.app_name == 'admin' or (match.url_name or '') not in AJ_ALLOWED):
                return deny(request, 'the admin site' if match.app_name == 'admin' else 'this page')
        return self.get_response(request)


    def viewer(self, request):
        """No access level: a read-only Ah Liki Atlas and nothing else. The dashboard (where sign-in lands)
        sends them to the Atlas."""
        from django.conf import settings
        request.is_viewer, request.can_export, request.blocked_areas = True, False, set(AREAS)
        if not request.path_info.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            try:
                match = resolve(request.path_info)
            except Resolver404:
                match = None
            name = (match.url_name or '') if match else ''
            if match and match.app_name != 'admin' and name == 'dashboard':
                return redirect('atlas')
            if match and (match.app_name == 'admin' or name not in VIEWER_ALLOWED):
                return deny(request, 'the admin site' if match.app_name == 'admin' else 'this page')
        response = self.get_response(request)
        if 'attachment' in response.get('Content-Disposition', ''):
            return deny(request, 'downloads and exports')
        return response


def deny(request, what):
    """The 'No access' page, e.g. deny(request, 'this page')."""
    return render(request, 'shops/no_access.html', {'what': what, 'role': role_label(request.user)}, status=403)


def access_context(request):
    blocked = getattr(request, 'blocked_areas', set())
    return {
        'access': {area: area not in blocked for area in AREAS},
        'can_export': getattr(request, 'can_export', True),
        'see_sales': can_see_sales(request),
        'is_finance': getattr(request, 'is_finance', False),
        'is_hr': getattr(request, 'is_hr', False),
        'is_social': getattr(request, 'is_social', False),
        'is_aj': getattr(request, 'is_aj', False),
        'is_viewer': getattr(request, 'is_viewer', False),
        'user_role': role_label(request.user) if getattr(request, 'user', None) else '',
    }
