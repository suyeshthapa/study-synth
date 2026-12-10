
from pathlib import Path
from collections.abc import Iterator

SUPPORTED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".docx", ".md", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


def loop_through_dir(directory: str | Path) -> Iterator[Path]:
    """Yield supported source files from one file or a document directory."""
    path = Path(directory).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"Source document path does not exist: {path}")

    if path.is_file():
        if path.suffix.lower() not in SUPPORTED_DOCUMENT_EXTENSIONS:
            raise ValueError(f"Unsupported source document type: {path.suffix or '[no extension]'}")
        yield path
        return

    if not path.is_dir():
        raise NotADirectoryError(f"Source document path is not a file or directory: {path}")

    for file in sorted(path.rglob("*")):
        if file.is_file() and file.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS:
            yield file



