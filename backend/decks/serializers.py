# converts the deck, card, and document models to json objects
# validates incoming json objects and converts them into model objects

import ntpath
import os
import re
from pathlib import Path

from rest_framework import serializers

from .models import (
    DOCUMENT_EXTENSIONS,
    Card,
    ChatMessage,
    Conversation,
    Deck,
    Document,
    Quiz,
    QuizAttempt,
    SavedNote,
)
from .model_catalog import is_supported_model


def _default_model_for_provider(provider):
    defaults = {
        "google-groq": "openai/gpt-oss-120b",
        "google-genai": "gemini-3.1-flash-lite",
        "cohere": os.getenv("COHERE_MODEL", "command-a-plus-05-2026"),
        "openrouter": os.getenv("OPENROUTER_MODEL", ""),
        "nvidia": os.getenv("NVIDIA_MODEL", "google/gemma-3-4b-it"),
        "modelscope": os.getenv("MODEL_SCOPE_MODEL", "Qwen/Qwen3.5-27B"),
        "ollama": os.getenv("OLLAMA_MODEL", "qwen3:4b"),
    }
    return defaults[provider]


MAX_DOCUMENT_SIZE = 10 * 1024 * 1024


def safe_document_name(filename):
    """Return a sanitized display basename, handling Windows and POSIX paths."""
    name = ntpath.basename(str(filename).replace("/", "\\"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip(" .")
    if not name:
        return "document"

    # Keep the accepted extension intact when shortening unusually long names.
    suffix = Path(name).suffix
    if len(name) > 255:
        stem = name[:-len(suffix)] if suffix else name
        name = stem[: 255 - len(suffix)] + suffix
    return name

class DeckSerializer(serializers.ModelSerializer):
    card_count = serializers.SerializerMethodField()

    class Meta:
        model = Deck
        fields = ['id', 'title', 'description', 'created_at', 'card_count']
        read_only_fields = ['id', 'created_at']

    def get_card_count(self, obj):
        return obj.cards.count()

class CardSerializer(serializers.ModelSerializer):
    class Meta:
        model = Card
        fields = ['id', 'deck', 'front', 'back', 'created_at']
        read_only_fields = ['id', 'created_at']

    def validate_deck(self, deck):
        if deck.owner != self.context["request"].user:
            raise serializers.ValidationError("You don't own this deck to make changes to it.")
        return deck

class GenerateRequestSerializer(serializers.Serializer):
    prompt = serializers.CharField(max_length=500)
    count = serializers.IntegerField(min_value=1, max_value=20, default=10)
    use_documents = serializers.BooleanField(default=False, required=False)
    provider = serializers.ChoiceField(
        choices=[("google-groq", "Groq"), ("google-genai", "Google Gemini"), ("cohere", "Cohere"), ("openrouter", "OpenRouter"), ("nvidia", "NVIDIA"), ("modelscope", "ModelScope"), ("ollama", "Ollama (local)")],
        default="google-groq",
    )
    model = serializers.CharField(max_length=100, required=False)

    def validate(self, attrs):
        # Resolve defaults as a provider/model pair. A Gemini default paired
        # with the default Groq provider made otherwise valid chat requests fail
        # model validation before the Django view could invoke the RAG pipeline.
        attrs.setdefault("model", _default_model_for_provider(attrs["provider"]))
        if not is_supported_model(attrs["provider"], attrs["model"]):
            raise serializers.ValidationError({
                "model": "Choose a model supported by the selected provider and structured output pipeline."
            })
        return attrs


class ChatRequestSerializer(serializers.Serializer):
    prompt = serializers.CharField(max_length=5000, trim_whitespace=True)
    conversation_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    use_documents = serializers.BooleanField(default=False, required=False)
    provider = serializers.ChoiceField(
        choices=[
            ("google-groq", "Groq"),
            ("google-genai", "Google Gemini"),
            ("cohere", "Cohere"),
            ("openrouter", "OpenRouter"),
            ("nvidia", "NVIDIA"),
            ("modelscope", "ModelScope"),
            ("ollama", "Ollama (local)"),
        ],
        default="google-groq",
    )
    model = serializers.CharField(max_length=100, required=False)

    def validate(self, attrs):
        attrs.setdefault("model", _default_model_for_provider(attrs["provider"]))
        if not is_supported_model(attrs["provider"], attrs["model"]):
            raise serializers.ValidationError({
                "model": "Choose a model supported by the selected provider and structured output pipeline."
            })
        return attrs


class ChatMessageSerializer(serializers.ModelSerializer):
    schema_type = serializers.CharField(read_only=True)
    response = serializers.JSONField(read_only=True)

    class Meta:
        model = ChatMessage
        fields = ["id", "role", "content", "schema_type", "response", "created_at"]
        read_only_fields = fields


class ConversationSerializer(serializers.ModelSerializer):
    message_count = serializers.IntegerField(source="messages.count", read_only=True)

    class Meta:
        model = Conversation
        fields = ["id", "title", "created_at", "updated_at", "message_count"]
        read_only_fields = fields


class ConversationDetailSerializer(ConversationSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta(ConversationSerializer.Meta):
        fields = ConversationSerializer.Meta.fields + ["messages"]


class SavedNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedNote
        fields = ["id", "title", "content", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class QuizSerializer(serializers.ModelSerializer):
    question_count = serializers.SerializerMethodField()
    attempt_count = serializers.SerializerMethodField()
    best_score = serializers.SerializerMethodField()
    last_attempt_at = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = [
            "id", "title", "questions", "question_count", "attempt_count",
            "best_score", "last_attempt_at", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "question_count", "attempt_count", "best_score",
            "last_attempt_at", "created_at", "updated_at",
        ]

    def get_question_count(self, obj):
        return len(obj.questions or [])

    def get_attempt_count(self, obj):
        return obj.attempts.count()

    def get_best_score(self, obj):
        return obj.attempts.order_by("-score").values_list("score", flat=True).first()

    def get_last_attempt_at(self, obj):
        return obj.attempts.order_by("-submitted_at").values_list("submitted_at", flat=True).first()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not self.context.get("include_answers", False):
            data["questions"] = [
                {key: value for key, value in question.items() if key != "correct_answer"}
                for question in data.get("questions", [])
            ]
        return data


class QuizAttemptSerializer(serializers.Serializer):
    answers = serializers.DictField(child=serializers.JSONField(), allow_empty=True)


class DocumentSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="original_name", read_only=True)
    file = serializers.FileField(write_only=True, allow_empty_file=False, max_length=255)

    class Meta:
        model = Document
        fields = ["id", "name", "created_at", "file"]
        read_only_fields = ["id", "name", "created_at"]

    def validate_file(self, uploaded_file):
        display_name = safe_document_name(uploaded_file.name)
        extension = Path(display_name).suffix.lower()
        if extension not in DOCUMENT_EXTENSIONS:
            allowed = ", ".join(sorted(DOCUMENT_EXTENSIONS))
            raise serializers.ValidationError(f"Unsupported file type. Allowed extensions: {allowed}.")
        if uploaded_file.size == 0:
            raise serializers.ValidationError("The uploaded file is empty.")
        if uploaded_file.size > MAX_DOCUMENT_SIZE:
            raise serializers.ValidationError("Files must be 10 MiB or smaller.")
        return uploaded_file

    def create(self, validated_data):
        uploaded_file = validated_data["file"]
        validated_data["original_name"] = safe_document_name(uploaded_file.name)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        uploaded_file = validated_data.get("file")
        previous_name = instance.file.name if uploaded_file and instance.file else None
        previous_storage = instance.file.storage if previous_name else None
        if uploaded_file:
            validated_data["original_name"] = safe_document_name(uploaded_file.name)

        updated = super().update(instance, validated_data)
        if previous_name and previous_storage and previous_name != updated.file.name:
            previous_storage.delete(previous_name)
        return updated
