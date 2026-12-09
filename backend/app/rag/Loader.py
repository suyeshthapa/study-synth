from pathlib import Path

import pypdf
from docx import Document as WordDocument
from .Document import *
from .VectorDB import VectorDB




def load_files(files: list[str | Path], search_root = Path(__file__).resolve().parents[2]) -> list[Document]:

    lines = []

    for file_path in files:
        input_path = Path(file_path).expanduser()
        if input_path.is_file():
            file_loc = [input_path]
        elif input_path.is_absolute():
            file_loc = []
        else:
            file_loc = search_root.rglob(str(file_path))

        for path in file_loc:
            if path.is_file():
                text = extract_text(path)
                stripped_txt = text.strip()

                if stripped_txt:

                    lines.append(
                        Document(text=stripped_txt, file_name=path.name, title=path.stem, doc_id = generate_hash(path.name), doc_text_id = generate_hash(stripped_txt) )
                    )
    return lines

def load(file_path) -> Document:
    documents = load_files([file_path])
    if not documents:
        raise FileNotFoundError(f"No readable document found at: {file_path}")
    return documents[0]


def extract_text(file_path_obj: Path):

    file_suffix = file_path_obj.suffix.lower()

    if file_suffix == ".pdf":

        pdf = pypdf.PdfReader(file_path_obj)

        return "\n\n".join(
            text for page in pdf.pages if (text := (page.extract_text() or "").strip())
        )


    elif file_suffix == ".docx":

        doc = WordDocument(file_path_obj)

        return "\n\n".join([
            para.text.strip() for para in doc.paragraphs if para.text.strip()
        ])

    elif file_suffix in {".txt", ".md"}:

        with open(file_path_obj, mode = 'r', encoding = 'utf-8',) as file:

            lst = []

            for line in file:

                q = line.strip()

                if (q):

                    lst.append(q)

            return "\n\n".join(lst)

    elif file_suffix in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        try:
            import pytesseract
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise RuntimeError("Image text extraction is unavailable. Install the image OCR dependencies.") from exc
        try:
            with Image.open(file_path_obj) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                text = pytesseract.image_to_string(image).strip()
        except pytesseract.TesseractNotFoundError as exc:
            raise RuntimeError("Image text extraction is unavailable because the Tesseract OCR engine is not installed.") from exc
        except Exception as exc:
            raise RuntimeError(f"Could not read text from image '{file_path_obj.name}'. Ensure it is a valid image.") from exc
        if not text:
            raise RuntimeError(f"No readable text was found in image '{file_path_obj.name}'.")
        return text

    else:

        raise RuntimeError("Unsupported file type. Upload PDF, TXT, DOCX, MD, or a supported image file.")
    












        
