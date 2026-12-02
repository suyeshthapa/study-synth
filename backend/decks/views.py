import json
import logging

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, filters, status
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from .ai import generate_cards
from .models import (
    Card,
    ChatMessage,
    Conversation,
    Deck,
    Document,
    Quiz,
    QuizAttempt,
    SavedNote,
)
from .serializers import (
    DeckSerializer,
    CardSerializer,
    GenerateRequestSerializer,
    ChatRequestSerializer,
    ChatMessageSerializer,
    ConversationSerializer,
    ConversationDetailSerializer,
    SavedNoteSerializer,
    QuizSerializer,
    QuizAttemptSerializer,
)
from .model_catalog import get_model_catalog
from app.rag.rag_pipeline import RAGPipeline
from app.model.model import Model
from app.model.schema_router import TASK_ROUTER

logger = logging.getLogger(__name__)


class AIGenerateThrottle(UserRateThrottle):
    scope = "ai_generate"  # looks up the 'ai_generate' rate in settings.py


class AIChatThrottle(UserRateThrottle):
    scope = "ai_chat"


class ModelCatalogView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(get_model_catalog())


class ChatView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [AIChatThrottle]

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        use_documents = values["use_documents"]
        documents_dir = settings.MEDIA_ROOT / "private_documents" / str(request.user.pk)
        if use_documents and not Document.objects.filter(owner=request.user).exists():
            return Response(
                {"detail": "Upload a source document before using document-based chat."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        conversation_id = values.get("conversation_id")
        if conversation_id:
            conversation = get_object_or_404(
                Conversation, pk=conversation_id, owner=request.user
            )
        else:
            conversation = Conversation.objects.create(
                owner=request.user,
                title=values["prompt"].strip()[:120] or "New chat",
            )

        user_message = ChatMessage.objects.create(
            conversation=conversation,
            role=ChatMessage.USER,
            content=values["prompt"],
        )

        previous_messages = conversation.messages.exclude(pk=user_message.pk).order_by(
            "created_at", "id"
        )
        history_messages = []
        for message in previous_messages:
            if message.role == ChatMessage.USER:
                history_messages.append({
                    "role": "user",
                    "content": message.content,
                })
            elif message.response is not None:
                compact_response = json.dumps(
                    message.response,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                history_messages.append({
                    "role": "assistant",
                    "content": f"{message.schema_type or 'Unknown'}: {compact_response}",
                })
            else:
                history_messages.append({
                    "role": "assistant",
                    "content": f"{message.schema_type or 'Unknown'}: {message.content}",
                })

        model_instance = Model(mode=values["provider"], model=values["model"])
        for message in history_messages:
            role = message.get("role")
            content = message.get("content")
            if role in {"user", "assistant"} and isinstance(content, str):
                model_instance.append_and_shrink_if_needed(
                    f"{role.upper()}:\n{content}"
                )

        pipeline = RAGPipeline(
            chunk_size=900,
            chunk_overlap=120,
            top_k=8,
            model_mode=values["provider"],
        )

        try:
            if use_documents:
                result = pipeline.generate_response(
                    model=model_instance,
                    dir=documents_dir,
                    user_id=request.user.pk,
                    prompt=values["prompt"],
                )
            else:
                result = pipeline.generate_response_for_user(
                    prompt=values["prompt"],
                    model=model_instance,
                    user_id=request.user.pk,
                )
        except Exception:
            logger.exception("AI chat generation failed for user %s", request.user.pk)
            return Response(
                {
                    "detail": "Couldn't generate a response right now. Please try again.",
                    "conversation_id": conversation.pk,
                    "user_message": ChatMessageSerializer(user_message).data,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        assistant_message = ChatMessage.objects.create(
            conversation=conversation,
            role=ChatMessage.ASSISTANT,
            content="",
            schema_type=result.__class__.__name__,
            response=result.model_dump(mode="json"),
        )
        conversation.save(update_fields=["updated_at"])

        return Response({
            "conversation_id": conversation.pk,
            "conversation_title": conversation.title,
            "user_message": ChatMessageSerializer(user_message).data,
            "assistant_message": ChatMessageSerializer(assistant_message).data,
            "schema_type": result.__class__.__name__,
            "response": result.model_dump(mode="json"),
        })


class SchemaGenerationView(APIView):
    """Generate one explicitly selected response schema without chat routing."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [AIChatThrottle]

    def post(self, request, schema_type):
        schema = next(
            (
                candidate
                for candidate in TASK_ROUTER.values()
                if candidate.__name__ == schema_type
            ),
            None,
        )
        if schema is None:
            return Response(
                {"detail": f"Unsupported response schema: {schema_type}."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        use_documents = values["use_documents"]
        documents_dir = settings.MEDIA_ROOT / "private_documents" / str(request.user.pk)
        if use_documents and not Document.objects.filter(owner=request.user).exists():
            return Response(
                {"detail": "Upload a source document before using document-based generation."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        model_instance = Model(mode=values["provider"], model=values["model"])
        pipeline = RAGPipeline(
            chunk_size=900,
            chunk_overlap=120,
            top_k=8,
            model_mode=values["provider"],
        )
        try:
            if use_documents:
                result = pipeline.generate_response(
                    model=model_instance,
                    dir=documents_dir,
                    user_id=request.user.pk,
                    prompt=values["prompt"],
                    schema_type=schema,
                )
            else:
                result = pipeline.generate_response_for_user(
                    prompt=values["prompt"],
                    model=model_instance,
                    user_id=request.user.pk,
                    schema_type=schema,
                )
        except Exception:
            logger.exception(
                "Explicit %s generation failed for user %s",
                schema_type,
                request.user.pk,
            )
            return Response(
                {"detail": "Couldn't generate a response right now. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({
            "schema_type": result.__class__.__name__,
            "response": result.model_dump(mode="json"),
        })


class ConversationViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return Conversation.objects.filter(owner=self.request.user).prefetch_related("messages")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ConversationDetailSerializer
        return ConversationSerializer

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class SavedNoteViewSet(viewsets.ModelViewSet):
    serializer_class = SavedNoteSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]
    filter_backends = [filters.SearchFilter]
    search_fields = ["title"]

    def get_queryset(self):
        return SavedNote.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class QuizViewSet(viewsets.ModelViewSet):
    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]
    filter_backends = [filters.SearchFilter]
    search_fields = ["title"]

    def get_queryset(self):
        return Quiz.objects.filter(owner=self.request.user).prefetch_related("attempts")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class QuizAttemptView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, quiz_id):
        quiz = get_object_or_404(Quiz, pk=quiz_id, owner=request.user)
        attempts = quiz.attempts.all()
        return Response([
            {
                "id": attempt.id,
                "score": attempt.score,
                "correct_count": attempt.correct_count,
                "total_questions": attempt.total_questions,
                "submitted_at": attempt.submitted_at,
            }
            for attempt in attempts
        ])

    def post(self, request, quiz_id):
        quiz = get_object_or_404(Quiz, pk=quiz_id, owner=request.user)
        serializer = QuizAttemptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submitted = serializer.validated_data["answers"]
        questions = quiz.questions or []
        outcomes = []
        normalized_answers = {}
        correct_count = 0

        for raw_index, answer in submitted.items():
            if not str(raw_index).isdigit() or int(raw_index) >= len(questions):
                return Response({"answers": f"Invalid question index: {raw_index}."}, status=400)
            index = int(raw_index)
            question = questions[index]
            expected = question.get("correct_answer")
            additional_expected = question.get("multiple_correct_answers") or []
            expected_labels = [expected, *additional_expected]
            options = question.get("options") or {}
            is_multi = len(expected_labels) > 1

            if is_multi:
                if not isinstance(answer, list) or any(not isinstance(item, str) for item in answer):
                    return Response({"answers": f"Answer for question {index + 1} must be a list of option labels."}, status=400)
                if len(answer) != len(set(answer)) or any(item not in options for item in answer):
                    return Response({"answers": f"Answer for question {index + 1} contains invalid options."}, status=400)
                is_correct = set(answer) == set(expected_labels)
                normalized_answers[str(index)] = answer
            else:
                if not isinstance(answer, str) or answer not in options:
                    return Response({"answers": f"Answer for question {index + 1} must be an option label."}, status=400)
                is_correct = answer == expected
                normalized_answers[str(index)] = answer

            correct_count += int(is_correct)
            outcomes.append({
                "question_index": index,
                "is_correct": is_correct,
                "selected_answer": answer,
                "correct_answer": expected_labels if is_multi else expected,
                "explanation": question.get("explanation", ""),
            })

        # Unanswered questions count as incorrect and are included in the review.
        answered_indices = {int(index) for index in normalized_answers}
        for index, question in enumerate(questions):
            if index not in answered_indices:
                outcomes.append({
                    "question_index": index,
                    "is_correct": False,
                    "selected_answer": None,
                    "correct_answer": [question.get("correct_answer"), *(question.get("multiple_correct_answers") or [])] if question.get("multiple_correct_answers") else question.get("correct_answer"),
                    "explanation": question.get("explanation", ""),
                })
        outcomes.sort(key=lambda item: item["question_index"])
        score = round((correct_count / len(questions)) * 100, 2) if questions else 0
        attempt = QuizAttempt.objects.create(
            quiz=quiz,
            answers=normalized_answers,
            total_questions=len(questions),
            correct_count=correct_count,
            score=score,
        )
        return Response({
            "id": attempt.id,
            "score": score,
            "correct_count": correct_count,
            "total_questions": len(questions),
            "submitted_at": attempt.submitted_at,
            "results": outcomes,
        }, status=status.HTTP_201_CREATED)

class DeckViewSet(viewsets.ModelViewSet): # provides automatic CRUD operations for decks
    serializer_class = DeckSerializer # use deck serializer to convert deck objects to json and vice versa
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = ['title']

    def get_queryset(self): # controls which database records a user can access, in this case only decks that belong to the current user
        return Deck.objects.filter(owner=self.request.user)

    def perform_create(self, serializer): # runs when a new deck is created only
        serializer.save(owner=self.request.user) # ensures users aren't able to create decks for other users

    @action(
        detail=True,
        methods=["post"],
        throttle_classes=[AIGenerateThrottle],
    )
    def generate(self, request, pk=None):
        deck = self.get_object()  # 404 unless this is the user's own deck

        serializer = GenerateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        use_documents = serializer.validated_data["use_documents"]
        documents_dir = None
        if use_documents:
            if not Document.objects.filter(owner=request.user).exists():
                return Response(
                    {"detail": "Upload at least one source document before using document-based generation."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # The directory is derived only from the authenticated Django user.
            documents_dir = (
                settings.MEDIA_ROOT / "private_documents" / str(request.user.pk)
            )

        try:
            cards = generate_cards(
                serializer.validated_data["prompt"],
                serializer.validated_data["count"],
                user_id=request.user.pk,
                use_documents=use_documents,
                documents_dir=documents_dir,
                provider=serializer.validated_data["provider"],
                model=serializer.validated_data["model"],
            )
        except Exception:
            logger.exception("Card generation failed for deck %s", deck.id)
            return Response(
                {"detail": "Couldn't generate cards right now. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({"cards": cards})


class CardViewSet(viewsets.ModelViewSet):
    serializer_class = CardSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Card.objects.filter(deck__owner=self.request.user) # get all cards that belong to decks owned by the current user
        deck_id = self.request.query_params.get('deck') # gets the deck id from the query parameters in the request (e.g. retrieve 1 from /api/cards/?deck=1)
        if deck_id: # if there is a deck id in the query parameters, filter the queryset to only include cards that belong to that deck
            queryset = queryset.filter(deck_id=deck_id)
        return queryset
