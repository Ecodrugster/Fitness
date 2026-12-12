from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Workout(models.Model):
    title = models.CharField('Название', max_length=200)
    direction = models.CharField('Направление', max_length=100)
    trainer_name = models.CharField('Имя тренера', max_length=150)
    start_time = models.DateTimeField('Дата и время начала')
    available_spots = models.PositiveIntegerField('Количество свободных мест')

    class Meta:
        verbose_name = 'Тренировка'
        verbose_name_plural = 'Тренировки'
        ordering = ['start_time']

    @property
    def is_past(self) -> bool:
        return self.start_time <= timezone.now()

    def get_absolute_url(self) -> str:
        return reverse('workouts:detail', kwargs={'pk': self.pk})

    def __str__(self) -> str:
        local_start = timezone.localtime(self.start_time)
        return f'{self.title} ({self.direction}) — {local_start:%d.%m.%Y %H:%M}'


class Booking(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Активна'
        CANCELLED = 'cancelled', 'Отменена'

    workout = models.ForeignKey(
        Workout,
        on_delete=models.CASCADE,
        related_name='bookings',
        verbose_name='Тренировка',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookings',
        verbose_name='Пользователь',
    )
    comment = models.TextField('Комментарий клиента', blank=True, default='')
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)
    status = models.CharField(
        'Статус',
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )

    class Meta:
        verbose_name = 'Запись'
        verbose_name_plural = 'Записи'
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.user.username} — {self.workout.title} ({self.get_status_display()})'
