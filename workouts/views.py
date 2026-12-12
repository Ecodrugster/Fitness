from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Avg, Count, F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView

from .forms import BookingForm, ClientRegistrationForm
from .models import Booking, Workout


def _get_safe_redirect_url(request, candidate: str | None) -> str | None:
    if candidate and url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return None


def register(request):
    if request.user.is_authenticated:
        return redirect('workouts:list')

    next_url = request.POST.get('next') or request.GET.get('next', '')

    if request.method == 'POST':
        form = ClientRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                'Регистрация прошла успешно! Теперь вы можете записываться на тренировки.',
            )
            safe_next = _get_safe_redirect_url(request, next_url)
            return redirect(safe_next or 'workouts:list')
    else:
        form = ClientRegistrationForm()

    return render(
        request,
        'registration/register.html',
        {
            'form': form,
            'next': next_url,
        },
    )


class MyBookingListView(LoginRequiredMixin, ListView):
    model = Booking
    template_name = 'workouts/my_bookings.html'
    context_object_name = 'bookings'

    def get_queryset(self):
        return (
            Booking.objects.filter(user=self.request.user)
            .select_related('workout')
            .order_by('-created_at')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        all_bookings = list(context['bookings'])

        upcoming_bookings = sorted(
            [
                booking
                for booking in all_bookings
                if booking.status == Booking.Status.ACTIVE
                and booking.workout.start_time > now
            ],
            key=lambda booking: booking.workout.start_time,
        )
        history_bookings = [
            booking
            for booking in all_bookings
            if booking.status == Booking.Status.CANCELLED
            or booking.workout.start_time <= now
        ]

        active_tab = self.request.GET.get('tab', 'all')
        if active_tab not in ('all', 'upcoming', 'history'):
            active_tab = 'all'

        context['upcoming_bookings'] = upcoming_bookings
        context['history_bookings'] = history_bookings
        context['active_tab'] = active_tab
        return context


class WorkoutListView(ListView):
    model = Workout
    template_name = 'workouts/workout_list.html'
    context_object_name = 'workouts'

    def get_filtered_queryset(self):
        if hasattr(self, '_filtered_queryset'):
            return self._filtered_queryset

        now = timezone.now()
        queryset = Workout.objects.filter(start_time__gt=now)
        search_query = self.request.GET.get('q', '').strip()
        direction = self.request.GET.get('direction', '').strip()

        if search_query:
            queryset = queryset.filter(title__icontains=search_query)
        if direction:
            queryset = queryset.filter(direction__iexact=direction)

        self._filtered_queryset = queryset.order_by('start_time')
        return self._filtered_queryset

    def get_queryset(self):
        return self.get_filtered_queryset().annotate(
            active_bookings_count=Count(
                'bookings',
                filter=Q(bookings__status=Booking.Status.ACTIVE),
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filtered_qs = self.get_filtered_queryset()
        context['summary'] = filtered_qs.aggregate(
            total_workouts=Count('id'),
            total_spots=Sum('available_spots'),
            avg_spots=Avg('available_spots'),
        )
        context['directions'] = (
            Workout.objects.filter(start_time__gt=timezone.now())
            .values_list('direction', flat=True)
            .distinct()
            .order_by('direction')
        )
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_direction'] = self.request.GET.get('direction', '').strip()
        return context


class WorkoutDetailView(DetailView):
    model = Workout
    template_name = 'workouts/workout_detail.html'
    context_object_name = 'workout'

    def get_queryset(self):
        return Workout.objects.annotate(
            active_bookings_count=Count(
                'bookings',
                filter=Q(bookings__status=Booking.Status.ACTIVE),
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['booking_form'] = BookingForm()
        if self.request.user.is_authenticated:
            context['active_booking'] = (
                Booking.objects.filter(
                    workout=self.object,
                    user=self.request.user,
                    status=Booking.Status.ACTIVE,
                )
                .order_by('-created_at')
                .first()
            )
        else:
            context['active_booking'] = None
        return context


@login_required
@require_POST
def book_workout(request, pk):
    form = BookingForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Проверьте корректность комментария.')
        return redirect('workouts:detail', pk=pk)

    with transaction.atomic():
        workout = get_object_or_404(
            Workout.objects.select_for_update(),
            pk=pk,
        )

        if workout.start_time <= timezone.now():
            messages.error(
                request,
                'Нельзя записаться: тренировка уже началась или прошла.',
            )
            return redirect(workout.get_absolute_url())

        has_active_booking = Booking.objects.filter(
            workout=workout,
            user=request.user,
            status=Booking.Status.ACTIVE,
        ).exists()
        if has_active_booking:
            messages.error(
                request,
                'Нельзя записаться повторно: у вас уже есть активная запись на эту тренировку.',
            )
            return redirect(workout.get_absolute_url())

        updated = Workout.objects.filter(
            pk=workout.pk,
            available_spots__gt=0,
        ).update(available_spots=F('available_spots') - 1)

        if updated == 0:
            messages.error(
                request,
                'Нельзя записаться: на тренировку не осталось свободных мест.',
            )
            return redirect(workout.get_absolute_url())

        Booking.objects.create(
            workout=workout,
            user=request.user,
            comment=form.cleaned_data['comment'].strip(),
            status=Booking.Status.ACTIVE,
        )

    messages.success(request, 'Вы успешно записались на тренировку!')
    return redirect(workout.get_absolute_url())


@login_required
@require_POST
def cancel_booking(request, pk):
    redirect_target = _get_safe_redirect_url(request, request.POST.get('next')) or 'workouts:my_bookings'

    with transaction.atomic():
        booking = get_object_or_404(
            Booking.objects.select_for_update().select_related('workout'),
            pk=pk,
            user=request.user,
        )

        if booking.workout.start_time <= timezone.now():
            messages.error(
                request,
                'Нельзя отменить запись на тренировку, которая уже началась или прошла.',
            )
            return redirect(redirect_target)

        updated = Booking.objects.filter(
            pk=booking.pk,
            user=request.user,
            status=Booking.Status.ACTIVE,
        ).update(status=Booking.Status.CANCELLED)

        if updated == 0:
            messages.error(request, 'Эта запись уже была отменена ранее.')
            return redirect(redirect_target)

        Workout.objects.filter(pk=booking.workout_id).update(
            available_spots=F('available_spots') + 1
        )

    messages.success(request, 'Запись отменена, место возвращено в расписание.')
    return redirect(redirect_target)
