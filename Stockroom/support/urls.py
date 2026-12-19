from django.urls import path
from . import views

app_name = 'support'
urlpatterns = [
    path('',views.queue,name='queue'),
    path('new/',views.create,name='new'),
    path('<int:pk>/',views.detail,name='detail'),
    path('<int:pk>/reply/',views.reply,name='reply'),
    path('<int:pk>/done/',views.done,name='done'),
]
