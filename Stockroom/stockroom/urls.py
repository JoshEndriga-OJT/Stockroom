from django.urls import include, path
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView, PasswordChangeDoneView
from inventory import views as v

urlpatterns = [
    path('',v.dashboard,name='dashboard'),
    path('support/',include('support.urls')),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('password/change/',PasswordChangeView.as_view(),name='password_change'),
    path('password/changed/',PasswordChangeDoneView.as_view(),name='password_change_done'),
    path('inventory/',v.inventory,name='inventory'),
    path('inventory/actions/<slug:action>/',v.stock_form,name='stock_action'),
    path('inventory/actions/<slug:action>/<int:source_id>/',v.stock_form,name='stock_source'),
    path('orders/type/<slug:kind>/',v.orders,name='orders'),
    path('orders/type/<slug:kind>/new/',v.order_form,name='order_new'),
    path('orders/<int:pk>/',v.order,name='order'),
    path('orders/<int:pk>/edit/',v.order_form,name='order_edit'),
    path('orders/<int:pk>/actions/<slug:action>/',v.action_form,name='order_action'),
    path('orders/<int:pk>/actions/<slug:action>/<int:source_id>/',v.action_form,name='order_source'),
    path('records/<int:pk>/',v.event,name='event'),
    path('catalog/<slug:section>/',v.catalog,name='catalog'),
    path('catalog/<slug:section>/new/',v.catalog_edit,name='catalog_new'),
    path('catalog/<slug:section>/import/',v.catalog_import,name='catalog_import'),
    path('catalog/<slug:section>/<int:pk>/edit/',v.catalog_edit,name='catalog_edit'),
    path('catalog/<slug:section>/<int:pk>/',v.contact,name='contact'),
    path('reports/',v.reports,name='reports'),
    path('settings/',v.settings,name='settings'),
    path('settings/company/',v.catalog_edit,{'section':'company'},name='company'),
    path('settings/users/new/',v.account,name='account_new'),
    path('settings/users/<int:pk>/',v.account,name='account'),
]
