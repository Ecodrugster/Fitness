from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from workouts.models import Workout

User = get_user_model()


class Command(BaseCommand):
    help = 'Создаёт администратора, двух клиентов и четыре тестовые тренировки.'

    def handle(self, *args, **options):
        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@fitnessclub.local',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('admin12345')
            admin_user.save()
            self.stdout.write(self.style.SUCCESS('Создан суперпользователь: admin'))
        else:
            self.stdout.write('Суперпользователь admin уже существует')

        clients = [
            {
                'username': 'client1',
                'first_name': 'Иван',
                'last_name': 'Петров',
                'email': 'ivan.petrov@example.com',
                'password': 'client12345',
            },
            {
                'username': 'client2',
                'first_name': 'Анна',
                'last_name': 'Смирнова',
                'email': 'anna.smirnova@example.com',
                'password': 'client12345',
            },
        ]

        for client_data in clients:
            password = client_data['password']
            user, created = User.objects.get_or_create(
                username=client_data['username'],
                defaults={
                    'first_name': client_data['first_name'],
                    'last_name': client_data['last_name'],
                    'email': client_data['email'],
                    'is_staff': False,
                    'is_superuser': False,
                },
            )
            if created:
                user.set_password(password)
                user.save()
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Создан клиент: {user.username} ({user.first_name} {user.last_name})"
                    )
                )
            else:
                self.stdout.write(f'Клиент {user.username} уже существует')

        now = timezone.localtime(timezone.now())
        workouts_data = [
            {
                'title': 'Стретчинг и мобильность',
                'direction': 'Стретчинг',
                'trainer_name': 'Ольга Морозова',
                'start_time': (now - timedelta(days=2)).replace(
                    hour=19, minute=0, second=0, microsecond=0
                ),
                'available_spots': 6,
            },
            {
                'title': 'Интенсивный кроссфит',
                'direction': 'Кроссфит',
                'trainer_name': 'Дмитрий Орлов',
                'start_time': (now + timedelta(days=1)).replace(
                    hour=18, minute=30, second=0, microsecond=0
                ),
                'available_spots': 1,
            },
            {
                'title': 'Утренняя йога',
                'direction': 'Йога',
                'trainer_name': 'Елена Волкова',
                'start_time': (now + timedelta(days=2)).replace(
                    hour=10, minute=0, second=0, microsecond=0
                ),
                'available_spots': 5,
            },
            {
                'title': 'Пилатес Баланс',
                'direction': 'Пилатес',
                'trainer_name': 'Мария Соколова',
                'start_time': (now + timedelta(days=3)).replace(
                    hour=11, minute=0, second=0, microsecond=0
                ),
                'available_spots': 8,
            },
        ]

        for data in workouts_data:
            workout, created = Workout.objects.update_or_create(
                title=data['title'],
                defaults={
                    'direction': data['direction'],
                    'trainer_name': data['trainer_name'],
                    'start_time': data['start_time'],
                    'available_spots': data['available_spots'],
                },
            )
            action = 'Создана' if created else 'Обновлена'
            self.stdout.write(
                self.style.SUCCESS(
                    f"{action} тренировка: {workout} | мест: {workout.available_spots}"
                )
            )
