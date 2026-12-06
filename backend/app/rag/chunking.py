"""Resume -> small chunks for retrieval.

A resume is a list of bullets, and each bullet is one piece of evidence. So one bullet = one chunk
(long bullets are split further). Retrieval for "REST APIs with FastAPI" then returns the exact
line that proves it, not a whole section, and the judge's quote can be checked against it."""

import re

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

MAX_CHARS = 320
_splitter = RecursiveCharacterTextSplitter(chunk_size=MAX_CHARS, chunk_overlap=40, separators=["; ", ". ", ", ", " "])
_HEADING = re.compile(r"^[A-Za-z][A-Za-z &/]{2,40}:?$")
_BULLET = re.compile(r"^\s*([-•*·▪]|\d+[.)])\s+")


def _is_heading(line: str) -> bool:
    s = line.strip()
    return bool(_HEADING.match(s)) and (s.isupper() or (s.endswith(":") and len(s.split()) <= 3))


def chunk_resume(resume: str, resume_id: str) -> list[Document]:
    docs: list[Document] = []
    section = "Header"
    for raw in resume.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if len(line) < 3:
            continue
        if _is_heading(line):
            section = line.rstrip(":").title()
            continue
        text = _BULLET.sub("", line)
        for piece in _splitter.split_text(text) if len(text) > MAX_CHARS else [text]:
            docs.append(Document(page_content=piece, metadata={"resume_id": resume_id, "section": section, "n": len(docs)}))
    return docs
