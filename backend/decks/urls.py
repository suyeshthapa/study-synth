from rest_framework.routers import DefaultRouter
from rest_framework import viewsets
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError

from .models import Document
from .serializers import DocumentSerializer
from .views import (
    DeckViewSet,
    CardViewSet,
    ModelCatalogView,
    ChatView,
    SchemaGenerationView,
    ConversationViewSet,
    SavedNoteViewSet,
    QuizViewSet,
    QuizAttemptView,
)
from django.urls import path


class DocumentViewSet(viewsets.ModelViewSet):
    """Authenticated, owner-scoped document library endpoints."""
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Document.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        if Document.objects.filter(owner=self.request.user).count() >= 20:
            raise ValidationError({"file": "You can upload up to 20 source files."})
        serializer.save(owner=self.request.user)

    def perform_destroy(self, instance):
        # FileField storage is private and is not exposed through MEDIA_URL.
        instance.file.delete(save=False)
        instance.delete()

router = DefaultRouter()
router.register("decks", DeckViewSet, basename="deck")
router.register("cards", CardViewSet, basename="card")
router.register("documents", DocumentViewSet, basename="document")
router.register("conversations", ConversationViewSet, basename="conversation")
router.register("notes", SavedNoteViewSet, basename="note")
router.register("quizzes", QuizViewSet, basename="quiz")

urlpatterns = router.urls + [
    path("model-catalog/", ModelCatalogView.as_view(), name="model-catalog"),
    path("chat/", ChatView.as_view(), name="ai-chat"),
    path(
        "generate/<str:schema_type>/",
        SchemaGenerationView.as_view(),
        name="schema-generation",
    ),
    path("quizzes/<int:quiz_id>/attempt/", QuizAttemptView.as_view(), name="quiz-attempt"),
]
