from django.urls import path
from .views import EtimsConfigurationAPIView, EtimsDocumentListAPIView, EtimsDocumentRetryAPIView, EtimsTestAPIView
urlpatterns = [path("etims/configuration/", EtimsConfigurationAPIView.as_view()), path("etims/test/", EtimsTestAPIView.as_view()), path("etims/documents/", EtimsDocumentListAPIView.as_view()), path("etims/documents/<int:document_id>/retry/", EtimsDocumentRetryAPIView.as_view())]
