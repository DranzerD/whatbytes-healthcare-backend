from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.generics import CreateAPIView
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import (
    AccessTokenResponse,
    LoginSerializer,
    RefreshSerializer,
    RegistrationSerializer,
    TokenPairResponse,
)


class RegistrationView(CreateAPIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    serializer_class = RegistrationSerializer


@extend_schema_view(post=extend_schema(request=LoginSerializer, responses={200: TokenPairResponse}))
class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer


@extend_schema_view(post=extend_schema(request=RefreshSerializer, responses={200: AccessTokenResponse}))
class RefreshView(TokenRefreshView):
    serializer_class = RefreshSerializer
