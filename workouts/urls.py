from django.urls import path

from .views import (
    MyBookingListView,
    WorkoutDetailView,
    WorkoutListView,
    book_workout,
    cancel_booking,
)

app_name = 'workouts'

urlpatterns = [
    path('', WorkoutListView.as_view(), name='list'),
    path('workouts/<int:pk>/', WorkoutDetailView.as_view(), name='detail'),
    path('workouts/<int:pk>/book/', book_workout, name='book'),
    path('my-bookings/', MyBookingListView.as_view(), name='my_bookings'),
    path('bookings/<int:pk>/cancel/', cancel_booking, name='cancel_booking'),
]
