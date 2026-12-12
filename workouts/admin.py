from django.contrib import admin

from .models import Booking, Workout


class BookingInline(admin.TabularInline):
    model = Booking
    extra = 0
    fields = ('user', 'client_name', 'comment', 'status', 'created_at')
    readonly_fields = ('client_name', 'created_at')
    ordering = ('-created_at',)
    show_change_link = True
    verbose_name = 'Участник'
    verbose_name_plural = 'Записавшиеся участники'

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user')

    @admin.display(description='Имя клиента')
    def client_name(self, obj: Booking) -> str:
        if not obj.user_id:
            return '—'
        return obj.user.get_full_name() or obj.user.username


@admin.register(Workout)
class WorkoutAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'direction',
        'trainer_name',
        'start_time',
        'available_spots',
        'is_past_display',
    )
    list_filter = ('direction', 'trainer_name', 'start_time')
    search_fields = ('title', 'direction', 'trainer_name')
    date_hierarchy = 'start_time'
    ordering = ('start_time',)
    inlines = (BookingInline,)

    @admin.display(boolean=True, description='Прошла')
    def is_past_display(self, obj: Workout) -> bool:
        return obj.is_past


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'workout',
        'client_name',
        'comment',
        'status',
    )
    list_filter = ('workout', 'status')
    search_fields = (
        'user__username',
        'user__first_name',
        'user__last_name',
        'workout__title',
        'comment',
    )
    list_select_related = ('workout', 'user')
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)

    @admin.display(description='Имя клиента', ordering='user__first_name')
    def client_name(self, obj: Booking) -> str:
        return obj.user.get_full_name() or obj.user.username
