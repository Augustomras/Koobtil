from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views


urlpatterns = [
    path('admin/', admin.site.urls),
    path('entrar/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('sair/', auth_views.LogoutView.as_view(), name='logout'),
    path('senha/recuperar/', auth_views.PasswordResetView.as_view(
        template_name='registration/senha_pedir.html'), name='password_reset'),
    path('senha/enviado/', auth_views.PasswordResetDoneView.as_view(
        template_name='registration/senha_enviado.html'), name='password_reset_done'),
    path('senha/nova/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='registration/senha_nova.html'), name='password_reset_confirm'),
    path('senha/concluido/', auth_views.PasswordResetCompleteView.as_view(
        template_name='registration/senha_concluido.html'), name='password_reset_complete'),
    path('', include('core.urls')),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
