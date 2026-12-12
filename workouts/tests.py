from datetime import timedelta

from django.contrib import admin
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Booking, Workout


class FitnessModelsAndAdminTests(TestCase):
    def test_models_registered_in_admin(self):
        self.assertIn(Workout, admin.site._registry)
        self.assertIn(Booking, admin.site._registry)

    def test_booking_foreign_keys_and_status_choices(self):
        user_field = Booking._meta.get_field('user')
        workout_field = Booking._meta.get_field('workout')
        status_field = Booking._meta.get_field('status')

        self.assertEqual(user_field.related_model, User)
        self.assertEqual(workout_field.related_model, Workout)
        self.assertEqual(
            list(status_field.choices),
            [('active', 'Активна'), ('cancelled', 'Отменена')],
        )
        self.assertEqual(status_field.default, Booking.Status.ACTIVE)

    def test_create_workout_and_booking(self):
        user = User.objects.create_user(username='testclient', password='password123')
        workout = Workout.objects.create(
            title='Функциональный тренинг',
            direction='Функционал',
            trainer_name='Алексей Кузнецов',
            start_time=timezone.now() + timedelta(days=1),
            available_spots=3,
        )
        booking = Booking.objects.create(
            workout=workout,
            user=user,
            comment='Первый раз на занятии',
        )

        self.assertEqual(booking.status, 'active')
        self.assertEqual(booking.get_status_display(), 'Активна')
        self.assertIsNotNone(booking.created_at)
        self.assertFalse(workout.is_past)

        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=['status'])
        booking.refresh_from_db()
        self.assertEqual(booking.get_status_display(), 'Отменена')

    def test_seed_data_command(self):
        call_command('seed_data')

        clients = User.objects.filter(is_staff=False, is_superuser=False)
        self.assertEqual(clients.count(), 2)

        workouts = Workout.objects.all()
        self.assertEqual(workouts.count(), 4)

        now = timezone.now()
        past_workouts = workouts.filter(start_time__lt=now)
        upcoming_one_spot = workouts.filter(start_time__gt=now, available_spots=1)

        self.assertEqual(past_workouts.count(), 1)
        self.assertEqual(upcoming_one_spot.count(), 1)

    def test_admin_pages_render_for_superuser(self):
        call_command('seed_data')
        admin_user = User.objects.get(username='admin')
        self.client.force_login(admin_user)

        for url in ('/admin/workouts/workout/', '/admin/workouts/booking/'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)

    def test_booking_admin_columns_and_filters(self):
        call_command('seed_data')
        admin_user = User.objects.get(username='admin')
        client1 = User.objects.get(username='client1')
        client2 = User.objects.get(username='client2')
        yoga = Workout.objects.get(title='Утренняя йога')
        crossfit = Workout.objects.get(title='Интенсивный кроссфит')

        Booking.objects.create(
            workout=yoga,
            user=client1,
            comment='Впервые на йоге, прошу подсказать по инвентарю',
            status=Booking.Status.ACTIVE,
        )
        Booking.objects.create(
            workout=yoga,
            user=client2,
            comment='Отменила участие в йоге',
            status=Booking.Status.CANCELLED,
        )
        Booking.objects.create(
            workout=crossfit,
            user=client2,
            comment='Иду на кроссфит',
            status=Booking.Status.ACTIVE,
        )

        booking_admin = admin.site._registry[Booking]
        self.assertEqual(
            booking_admin.list_display,
            ('workout', 'client_name', 'comment', 'status'),
        )
        self.assertEqual(booking_admin.list_filter, ('workout', 'status'))

        self.client.force_login(admin_user)
        response = self.client.get(
            '/admin/workouts/booking/',
            {'workout__id__exact': yoga.pk, 'status__exact': Booking.Status.ACTIVE},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Иван Петров')
        self.assertContains(response, 'Впервые на йоге, прошу подсказать по инвентарю')
        self.assertContains(response, 'Активна')
        self.assertNotContains(response, 'Отменила участие в йоге')
        self.assertNotContains(response, 'Иду на кроссфит')

        # Workout change page should render BookingInline with enrolled clients and comments
        workout_change_resp = self.client.get(f'/admin/workouts/workout/{yoga.pk}/change/')
        self.assertEqual(workout_change_resp.status_code, 200)
        self.assertContains(workout_change_resp, 'Записавшиеся участники')
        self.assertContains(workout_change_resp, 'Иван Петров')
        self.assertContains(workout_change_resp, 'Впервые на йоге, прошу подсказать по инвентарю')
        self.assertContains(workout_change_resp, 'Анна Смирнова')
        self.assertContains(workout_change_resp, 'Отменила участие в йоге')


class WorkoutScheduleViewsTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.client1 = User.objects.create_user(username='c1', password='password123')
        self.client2 = User.objects.create_user(username='c2', password='password123')

        self.past_workout = Workout.objects.create(
            title='Прошедшая йога',
            direction='Йога',
            trainer_name='Елена Волкова',
            start_time=now - timedelta(days=1),
            available_spots=4,
        )
        self.later_workout = Workout.objects.create(
            title='Вечерний пилатес',
            direction='Пилатес',
            trainer_name='Мария Соколова',
            start_time=now + timedelta(days=3),
            available_spots=0,
        )
        self.middle_workout = Workout.objects.create(
            title='Утренняя йога',
            direction='Йога',
            trainer_name='Елена Волкова',
            start_time=now + timedelta(days=2),
            available_spots=5,
        )
        self.soonest_workout = Workout.objects.create(
            title='Интенсивный кроссфит',
            direction='Кроссфит',
            trainer_name='Дмитрий Орлов',
            start_time=now + timedelta(days=1),
            available_spots=1,
        )

    def test_schedule_shows_only_upcoming_ordered_by_start_time_and_no_spots_label(self):
        response = self.client.get(reverse('workouts:list'))
        self.assertEqual(response.status_code, 200)

        workouts = list(response.context['workouts'])
        self.assertEqual(
            workouts,
            [self.soonest_workout, self.middle_workout, self.later_workout],
        )
        self.assertNotContains(response, 'Прошедшая йога')
        self.assertContains(response, 'Мест нет')
        self.assertContains(response, self.middle_workout.get_absolute_url())

    def test_search_and_direction_filter_separately_and_together(self):
        # Search only (lowercase Cyrillic matching uppercase title)
        resp_search = self.client.get(reverse('workouts:list'), {'q': 'утренняя'})
        self.assertEqual(list(resp_search.context['workouts']), [self.middle_workout])

        # Direction only
        resp_dir = self.client.get(reverse('workouts:list'), {'direction': 'Йога'})
        self.assertEqual(list(resp_dir.context['workouts']), [self.middle_workout])

        # Combined search + direction
        resp_both = self.client.get(
            reverse('workouts:list'),
            {'q': 'утренняя', 'direction': 'Йога'},
        )
        self.assertEqual(list(resp_both.context['workouts']), [self.middle_workout])

        # Combined mismatch -> empty state
        resp_empty = self.client.get(
            reverse('workouts:list'),
            {'q': 'утренняя', 'direction': 'Кроссфит'},
        )
        self.assertEqual(list(resp_empty.context['workouts']), [])
        self.assertEqual(resp_empty.context['summary']['total_workouts'], 0)
        self.assertContains(resp_empty, 'Тренировки не найдены')

    def test_aggregate_summary_matches_filtered_workouts_without_join_inflation(self):
        # Add bookings so we verify aggregate() isn't distorted by bookings rows
        Booking.objects.create(
            workout=self.middle_workout,
            user=self.client1,
            status=Booking.Status.ACTIVE,
        )
        Booking.objects.create(
            workout=self.middle_workout,
            user=self.client2,
            status=Booking.Status.ACTIVE,
        )

        response = self.client.get(reverse('workouts:list'))
        summary = response.context['summary']
        # Upcoming workouts spots: 1 + 5 + 0 = 6, count = 3, avg = 2.0
        self.assertEqual(summary['total_workouts'], 3)
        self.assertEqual(summary['total_spots'], 6)
        self.assertAlmostEqual(summary['avg_spots'], 2.0)

        # Filtered summary for Йога only (5 spots, 1 workout, avg 5.0)
        resp_filtered = self.client.get(reverse('workouts:list'), {'direction': 'Йога'})
        filtered_summary = resp_filtered.context['summary']
        self.assertEqual(filtered_summary['total_workouts'], 1)
        self.assertEqual(filtered_summary['total_spots'], 5)
        self.assertAlmostEqual(filtered_summary['avg_spots'], 5.0)

    def test_annotate_active_bookings_excludes_cancelled_and_keeps_zero_bookings(self):
        # soonest_workout: 2 active + 1 cancelled -> 2
        Booking.objects.create(
            workout=self.soonest_workout,
            user=self.client1,
            status=Booking.Status.ACTIVE,
        )
        Booking.objects.create(
            workout=self.soonest_workout,
            user=self.client2,
            status=Booking.Status.ACTIVE,
        )
        Booking.objects.create(
            workout=self.soonest_workout,
            user=self.client1,
            status=Booking.Status.CANCELLED,
        )

        # middle_workout: only 1 cancelled -> must stay in schedule with count 0
        Booking.objects.create(
            workout=self.middle_workout,
            user=self.client1,
            status=Booking.Status.CANCELLED,
        )

        # later_workout: no bookings at all -> must stay in schedule with count 0
        response = self.client.get(reverse('workouts:list'))
        counts_by_id = {
            w.pk: w.active_bookings_count for w in response.context['workouts']
        }

        self.assertEqual(
            counts_by_id,
            {
                self.soonest_workout.pk: 2,
                self.middle_workout.pk: 0,
                self.later_workout.pk: 0,
            },
        )

    def test_detail_view_renders_workout_and_active_bookings_count(self):
        Booking.objects.create(
            workout=self.later_workout,
            user=self.client1,
            status=Booking.Status.ACTIVE,
        )
        Booking.objects.create(
            workout=self.later_workout,
            user=self.client2,
            status=Booking.Status.CANCELLED,
        )

        response = self.client.get(self.later_workout.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['workout'].active_bookings_count, 1)
        self.assertContains(response, 'Вечерний пилатес')
        self.assertContains(response, 'Мария Соколова')
        self.assertContains(response, 'Мест нет')


class WorkoutBookingTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.client1 = User.objects.create_user(username='client1', password='password123')
        self.client2 = User.objects.create_user(username='client2', password='password123')

        self.past_workout = Workout.objects.create(
            title='Прошедшая тренировка',
            direction='Стретчинг',
            trainer_name='Ольга Морозова',
            start_time=now - timedelta(hours=3),
            available_spots=4,
        )
        self.one_spot_workout = Workout.objects.create(
            title='Интенсивный кроссфит',
            direction='Кроссфит',
            trainer_name='Дмитрий Орлов',
            start_time=now + timedelta(days=1),
            available_spots=1,
        )
        self.multi_spot_workout = Workout.objects.create(
            title='Утренняя йога',
            direction='Йога',
            trainer_name='Елена Волкова',
            start_time=now + timedelta(days=2),
            available_spots=5,
        )

    def test_guest_sees_login_prompt_and_cannot_book(self):
        detail_url = self.one_spot_workout.get_absolute_url()
        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Войти в аккаунт')
        self.assertNotContains(response, 'Комментарий для тренера')

        book_url = reverse('workouts:book', kwargs={'pk': self.one_spot_workout.pk})
        post_response = self.client.post(book_url, {'comment': 'Гость'})
        self.assertRedirects(post_response, f"{reverse('login')}?next={book_url}")
        self.assertEqual(Booking.objects.count(), 0)
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 1)

    def test_login_page_and_redirect_back_to_workout(self):
        detail_url = self.multi_spot_workout.get_absolute_url()
        login_url = reverse('login')

        get_resp = self.client.get(login_url, {'next': detail_url})
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'Вход в аккаунт')

        post_resp = self.client.post(
            login_url,
            {
                'username': 'client1',
                'password': 'password123',
                'next': detail_url,
            },
        )
        self.assertRedirects(post_resp, detail_url)

        detail_resp = self.client.get(detail_url)
        self.assertContains(detail_resp, 'Комментарий для тренера')

    def test_successful_booking_saves_comment_and_decrements_spots(self):
        self.client.force_login(self.client1)
        book_url = reverse('workouts:book', kwargs={'pk': self.one_spot_workout.pk})

        response = self.client.post(
            book_url,
            {'comment': 'Впервые на занятии'},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Вы успешно записались на тренировку!')

        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 0)

        booking = Booking.objects.get(
            workout=self.one_spot_workout,
            user=self.client1,
        )
        self.assertEqual(booking.comment, 'Впервые на занятии')
        self.assertEqual(booking.status, Booking.Status.ACTIVE)

    def test_refuses_booking_for_past_workout(self):
        self.client.force_login(self.client1)
        book_url = reverse('workouts:book', kwargs={'pk': self.past_workout.pk})

        response = self.client.post(book_url, {'comment': 'Хочу попасть'}, follow=True)
        self.assertContains(response, 'тренировка уже началась или прошла')
        self.assertEqual(Booking.objects.count(), 0)
        self.past_workout.refresh_from_db()
        self.assertEqual(self.past_workout.available_spots, 4)

    def test_refuses_booking_when_no_spots_left(self):
        # First client takes the only spot
        self.client.force_login(self.client1)
        book_url = reverse('workouts:book', kwargs={'pk': self.one_spot_workout.pk})
        self.client.post(book_url, {'comment': 'Первый клиент'})

        # Second client gets refused because 0 spots left
        self.client.force_login(self.client2)
        response = self.client.post(book_url, {'comment': 'Второй клиент'}, follow=True)
        self.assertContains(response, 'не осталось свободных мест')
        self.assertEqual(Booking.objects.filter(workout=self.one_spot_workout).count(), 1)
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 0)

    def test_refuses_duplicate_active_booking(self):
        self.client.force_login(self.client1)
        book_url = reverse('workouts:book', kwargs={'pk': self.multi_spot_workout.pk})

        self.client.post(book_url, {'comment': 'Первая запись'})
        response = self.client.post(book_url, {'comment': 'Повторная запись'}, follow=True)

        self.assertContains(response, 'уже есть активная запись')
        self.assertEqual(
            Booking.objects.filter(
                workout=self.multi_spot_workout,
                user=self.client1,
                status=Booking.Status.ACTIVE,
            ).count(),
            1,
        )
        self.multi_spot_workout.refresh_from_db()
        self.assertEqual(self.multi_spot_workout.available_spots, 4)

    def test_allows_rebooking_after_cancelled_booking(self):
        Booking.objects.create(
            workout=self.multi_spot_workout,
            user=self.client1,
            comment='Старая отменённая запись',
            status=Booking.Status.CANCELLED,
        )
        self.client.force_login(self.client1)
        book_url = reverse('workouts:book', kwargs={'pk': self.multi_spot_workout.pk})

        response = self.client.post(book_url, {'comment': 'Новая запись'}, follow=True)
        self.assertContains(response, 'Вы успешно записались на тренировку!')
        self.multi_spot_workout.refresh_from_db()
        self.assertEqual(self.multi_spot_workout.available_spots, 4)
        self.assertEqual(
            Booking.objects.filter(
                workout=self.multi_spot_workout,
                user=self.client1,
                status=Booking.Status.ACTIVE,
            ).count(),
            1,
        )


class MyBookingsAndCancellationTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.client1 = User.objects.create_user(username='client1', password='password123')
        self.client2 = User.objects.create_user(username='client2', password='password123')

        self.past_workout = Workout.objects.create(
            title='Прошедший стретчинг',
            direction='Стретчинг',
            trainer_name='Ольга Морозова',
            start_time=now - timedelta(days=1),
            available_spots=4,
        )
        self.one_spot_workout = Workout.objects.create(
            title='Интенсивный кроссфит',
            direction='Кроссфит',
            trainer_name='Дмитрий Орлов',
            start_time=now + timedelta(days=1),
            available_spots=1,
        )
        self.yoga_workout = Workout.objects.create(
            title='Утренняя йога',
            direction='Йога',
            trainer_name='Елена Волкова',
            start_time=now + timedelta(days=2),
            available_spots=5,
        )

    def test_guest_is_redirected_from_my_bookings(self):
        url = reverse('workouts:my_bookings')
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_my_bookings_shows_only_current_user_with_status_display_and_cancel_button_rules(self):
        active_upcoming = Booking.objects.create(
            workout=self.yoga_workout,
            user=self.client1,
            comment='Впервые на йоге',
            status=Booking.Status.ACTIVE,
        )
        cancelled_upcoming = Booking.objects.create(
            workout=self.one_spot_workout,
            user=self.client1,
            comment='Передумал',
            status=Booking.Status.CANCELLED,
        )
        active_past = Booking.objects.create(
            workout=self.past_workout,
            user=self.client1,
            comment='Уже сходил',
            status=Booking.Status.ACTIVE,
        )
        # Another client's booking must not appear
        Booking.objects.create(
            workout=self.yoga_workout,
            user=self.client2,
            comment='Чужой комментарий',
            status=Booking.Status.ACTIVE,
        )

        self.client.force_login(self.client1)
        response = self.client.get(reverse('workouts:my_bookings'))
        self.assertEqual(response.status_code, 200)

        self.assertContains(response, 'Утренняя йога')
        self.assertContains(response, 'Елена Волкова')
        self.assertContains(response, 'Впервые на йоге')
        self.assertContains(response, 'Статус: Активна')
        self.assertContains(response, 'Статус: Отменена')
        self.assertNotContains(response, 'Чужой комментарий')

        # Cancel URL should exist ONLY for active_upcoming
        self.assertContains(
            response,
            reverse('workouts:cancel_booking', kwargs={'pk': active_upcoming.pk}),
        )
        self.assertNotContains(
            response,
            reverse('workouts:cancel_booking', kwargs={'pk': cancelled_upcoming.pk}),
        )
        self.assertNotContains(
            response,
            reverse('workouts:cancel_booking', kwargs={'pk': active_past.pk}),
        )

    def test_cancel_booking_updates_status_returns_spot_and_keeps_history(self):
        self.client.force_login(self.client1)
        self.client.post(
            reverse('workouts:book', kwargs={'pk': self.one_spot_workout.pk}),
            {'comment': 'Попробую кроссфит'},
        )
        booking = Booking.objects.get(workout=self.one_spot_workout, user=self.client1)
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 0)

        cancel_url = reverse('workouts:cancel_booking', kwargs={'pk': booking.pk})
        response = self.client.post(cancel_url, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Запись отменена')
        self.assertContains(response, 'Статус: Отменена')

        booking.refresh_from_db()
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.one_spot_workout.available_spots, 1)

        # Schedule active_bookings_count should drop back to 0
        list_resp = self.client.get(reverse('workouts:list'))
        counts = {w.pk: w.active_bookings_count for w in list_resp.context['workouts']}
        self.assertEqual(counts[self.one_spot_workout.pk], 0)

    def test_repeat_cancel_does_not_increment_spots_again(self):
        booking = Booking.objects.create(
            workout=self.one_spot_workout,
            user=self.client1,
            comment='Запись',
            status=Booking.Status.ACTIVE,
        )
        self.client.force_login(self.client1)
        cancel_url = reverse('workouts:cancel_booking', kwargs={'pk': booking.pk})

        self.client.post(cancel_url)
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 2)

        # Second cancel on the exact same booking must NOT add another spot
        second_resp = self.client.post(cancel_url, follow=True)
        self.assertContains(second_resp, 'уже была отменена')
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 2)

    def test_cannot_cancel_other_users_booking_or_past_workout_booking(self):
        other_booking = Booking.objects.create(
            workout=self.yoga_workout,
            user=self.client2,
            status=Booking.Status.ACTIVE,
        )
        past_booking = Booking.objects.create(
            workout=self.past_workout,
            user=self.client1,
            status=Booking.Status.ACTIVE,
        )

        self.client.force_login(self.client1)
        resp_other = self.client.post(
            reverse('workouts:cancel_booking', kwargs={'pk': other_booking.pk})
        )
        self.assertEqual(resp_other.status_code, 404)
        other_booking.refresh_from_db()
        self.yoga_workout.refresh_from_db()
        self.assertEqual(other_booking.status, Booking.Status.ACTIVE)
        self.assertEqual(self.yoga_workout.available_spots, 5)

        resp_past = self.client.post(
            reverse('workouts:cancel_booking', kwargs={'pk': past_booking.pk}),
            follow=True,
        )
        self.assertContains(resp_past, 'уже началась или прошла')
        past_booking.refresh_from_db()
        self.past_workout.refresh_from_db()
        self.assertEqual(past_booking.status, Booking.Status.ACTIVE)
        self.assertEqual(self.past_workout.available_spots, 4)

    def test_client_can_book_again_after_cancelling_and_history_keeps_both(self):
        self.client.force_login(self.client1)
        book_url = reverse('workouts:book', kwargs={'pk': self.one_spot_workout.pk})

        # 1. Book (1 -> 0)
        self.client.post(book_url, {'comment': 'Первая попытка'})
        first_booking = Booking.objects.get(workout=self.one_spot_workout, user=self.client1)

        # 2. Cancel (0 -> 1)
        self.client.post(
            reverse('workouts:cancel_booking', kwargs={'pk': first_booking.pk})
        )
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 1)

        # 3. Re-book (1 -> 0)
        rebook_resp = self.client.post(
            book_url,
            {'comment': 'Планы вернулись'},
            follow=True,
        )
        self.assertContains(rebook_resp, 'Вы успешно записались на тренировку!')
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(self.one_spot_workout.available_spots, 0)

        # Both cancelled and active bookings exist in history
        statuses = list(
            Booking.objects.filter(
                workout=self.one_spot_workout,
                user=self.client1,
            ).values_list('status', flat=True)
        )
        self.assertCountEqual(statuses, [Booking.Status.CANCELLED, Booking.Status.ACTIVE])

    def test_cancel_from_workout_detail_page_redirects_back(self):
        self.client.force_login(self.client1)
        detail_url = self.one_spot_workout.get_absolute_url()
        self.client.post(
            reverse('workouts:book', kwargs={'pk': self.one_spot_workout.pk}),
            {'comment': 'Сразу на странице'},
        )
        booking = Booking.objects.get(workout=self.one_spot_workout, user=self.client1)

        detail_resp = self.client.get(detail_url)
        cancel_url = reverse('workouts:cancel_booking', kwargs={'pk': booking.pk})
        self.assertContains(detail_resp, cancel_url)
        self.assertContains(detail_resp, f'value="{detail_url}"')

        cancel_resp = self.client.post(cancel_url, {'next': detail_url})
        self.assertRedirects(cancel_resp, detail_url)

        booking.refresh_from_db()
        self.one_spot_workout.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.one_spot_workout.available_spots, 1)

    def test_my_bookings_splits_upcoming_and_history_with_tabs(self):
        active_upcoming = Booking.objects.create(
            workout=self.yoga_workout,
            user=self.client1,
            comment='Жду йогу',
            status=Booking.Status.ACTIVE,
        )
        cancelled_upcoming = Booking.objects.create(
            workout=self.one_spot_workout,
            user=self.client1,
            comment='Отменил кроссфит',
            status=Booking.Status.CANCELLED,
        )
        active_past = Booking.objects.create(
            workout=self.past_workout,
            user=self.client1,
            comment='Прошедшее занятие',
            status=Booking.Status.ACTIVE,
        )

        self.client.force_login(self.client1)

        resp_all = self.client.get(reverse('workouts:my_bookings'))
        self.assertEqual(resp_all.context['upcoming_bookings'], [active_upcoming])
        self.assertCountEqual(
            resp_all.context['history_bookings'],
            [cancelled_upcoming, active_past],
        )
        self.assertContains(resp_all, 'Предстоящие записи')
        self.assertContains(resp_all, 'История (прошедшие и отменённые)')

        resp_upcoming = self.client.get(reverse('workouts:my_bookings'), {'tab': 'upcoming'})
        self.assertContains(resp_upcoming, 'Жду йогу')
        self.assertNotContains(resp_upcoming, 'Отменил кроссфит')
        self.assertNotContains(resp_upcoming, 'Прошедшее занятие')

        resp_history = self.client.get(reverse('workouts:my_bookings'), {'tab': 'history'})
        self.assertNotContains(resp_history, 'Жду йогу')
        self.assertContains(resp_history, 'Отменил кроссфит')
        self.assertContains(resp_history, 'Прошедшее занятие')


class ClientRegistrationTests(TestCase):
    def setUp(self):
        self.workout = Workout.objects.create(
            title='Утренняя йога',
            direction='Йога',
            trainer_name='Елена Волкова',
            start_time=timezone.now() + timedelta(days=2),
            available_spots=5,
        )

    def test_register_creates_client_logs_in_and_redirects_to_next(self):
        detail_url = self.workout.get_absolute_url()
        register_url = reverse('register')

        get_resp = self.client.get(register_url, {'next': detail_url})
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'Регистрация клиента')

        post_resp = self.client.post(
            register_url,
            {
                'username': 'new_client',
                'first_name': 'Мария',
                'last_name': 'Иванова',
                'email': 'maria@example.com',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
                'next': detail_url,
            },
        )
        self.assertRedirects(post_resp, detail_url)

        user = User.objects.get(username='new_client')
        self.assertEqual(user.get_full_name(), 'Мария Иванова')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_register_ignores_unsafe_external_next_url(self):
        post_resp = self.client.post(
            reverse('register'),
            {
                'username': 'safe_client',
                'first_name': 'Олег',
                'last_name': 'Сидоров',
                'email': '',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
                'next': 'https://evil.example/steal',
            },
        )
        self.assertRedirects(post_resp, reverse('workouts:list'))



