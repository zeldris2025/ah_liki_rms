from django import forms
from django.contrib import admin, messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils.html import format_html

from . import data, render, send
from .models import WEEKDAYS, Recipient, ReportSettings, SentReport


class ReportSettingsForm(forms.ModelForm):
    """The days of the week as tick boxes (stored as digits, Monday = 0)."""
    weekdays = forms.MultipleChoiceField(choices=WEEKDAYS, required=False, widget=forms.CheckboxSelectMultiple,
                                         label='Days of the week', help_text='For "On the days of the week picked below".')

    class Meta:
        model = ReportSettings
        fields = ['enabled', 'start_date', 'end_date', 'send_time', 'repeat', 'weekdays', 'month_day']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['weekdays'] = list(self.instance.weekdays or '')

    def clean_weekdays(self):
        return ''.join(sorted(set(self.cleaned_data['weekdays'])))


class RecipientInline(admin.TabularInline):
    model = Recipient
    extra = 1
    fields = ['name', 'email', 'copy', 'active']


@admin.register(ReportSettings)
class ReportSettingsAdmin(admin.ModelAdmin):
    """One page: who gets the report, when, and buttons to preview it or send it now."""
    form = ReportSettingsForm
    inlines = [RecipientInline]
    change_form_template = 'admin/daily_report/reportsettings/change_form.html'
    fieldsets = [
        ('Schedule', {'fields': ['enabled', ('start_date', 'end_date'), 'send_time', 'repeat', 'weekdays', 'month_day',
                                 'next_send']}),
        ('Email', {'fields': ['sender', 'email_status', 'last_sent']}),
    ]
    readonly_fields = ['next_send', 'sender', 'email_status', 'last_sent']

    @admin.display(description='Next send')
    def next_send(self, obj):
        if not obj or not obj.enabled:
            return 'Sending is off'
        when = obj.next_send(data.office_now())
        if when is None:
            return 'No more sends: the schedule has ended'
        return f'{when:%A} {when.day} {when:%B %Y}, {when:%H:%M} Samoa time  ·  {obj.describe()}'

    @admin.display(description='Sent from')
    def sender(self, obj):
        return send.sender()

    @admin.display(description='Microsoft 365')
    def email_status(self, obj):
        if send.mail_ready():
            return 'Connected settings found'
        return format_html('<b style="color:#C9372C">Not set up</b>: set OFFICE365_TENANT_ID, OFFICE365_CLIENT_ID and '
                           'OFFICE365_CLIENT_SECRET. Nothing is sent until then.')

    @admin.display(description='Last send')
    def last_sent(self, obj):
        run = SentReport.objects.first()
        if not run:
            return 'Not sent yet'
        detail = f' ({run.detail})' if run.detail else ''
        return f'{run.day:%a %d %b %Y} · {run.get_kind_display()} · {run.status}{detail}'

    def has_add_permission(self, request):
        return not ReportSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj = ReportSettings.load()   # there is only one: open it straight away
        return redirect(reverse('admin:daily_report_reportsettings_change', args=[obj.pk]))

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path('preview.pdf', view(self.preview_pdf), name='daily_report_preview_pdf'),
            path('preview.png', view(self.preview_png), name='daily_report_preview_png'),
            path('send-now/', view(self.send_now), name='daily_report_send_now'),
        ] + super().get_urls()

    def _preview(self, request, kind):
        if not self.has_view_permission(request):
            return HttpResponse(status=403)
        report = data.build()
        if kind == 'pdf':
            body, content_type = render.pdf_bytes(report), 'application/pdf'
        else:
            body, content_type = render.png_bytes(report), 'image/png'
        response = HttpResponse(body, content_type=content_type)
        response['Content-Disposition'] = f'inline; filename="daily-report-{report["today"]:%Y-%m-%d}.{kind}"'
        return response

    def preview_pdf(self, request):
        return self._preview(request, 'pdf')

    def preview_png(self, request):
        return self._preview(request, 'png')

    def send_now(self, request):
        back = redirect(reverse('admin:daily_report_reportsettings_change', args=[ReportSettings.load().pk]))
        if request.method != 'POST' or not self.has_change_permission(request):
            return back
        run = send.send_now(sent_by=request.user.get_username())
        if run.status == 'Sent':
            messages.success(request, f'Daily report sent to {run.sent_to}.')
        else:
            messages.error(request, f'The daily report was not sent: {run.detail}')
        return back


@admin.register(SentReport)
class SentReportAdmin(admin.ModelAdmin):
    list_display = ['day', 'kind', 'status', 'attempts', 'sent_to', 'sent_by', 'updated_at']
    list_filter = ['kind', 'status']
    readonly_fields = [f.name for f in SentReport._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
