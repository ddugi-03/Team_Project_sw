"""Shared embedding input contract, independent of generation and HTTP clients."""

EMBEDDING_MODEL_NAME = "bge-m3"
EMBEDDING_MAX_CHARS = 500
EMBEDDING_FORMAT_VERSION = "title-description-labels-500-v2"


def format_embedding_text(title: str, description: str) -> str:
    combined = f"제목: {title.strip()}\n설명: {description.strip()}"
    return combined[:EMBEDDING_MAX_CHARS]
