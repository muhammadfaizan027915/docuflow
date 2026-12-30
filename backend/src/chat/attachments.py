import base64

from fastapi import HTTPException, UploadFile


class Attachment:
    """A file the user adds to one chat message. It is not stored."""

    MIME_TYPES = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
        "txt": "text/plain",
        "md": "text/plain",
        "html": "text/plain",
        "csv": "text/plain",
    }

    def __init__(self, file: UploadFile):
        self.file = file

    def to_page(self) -> dict:
        """As base64, for the page to send with the next message."""
        return {
            "filename": self.file.filename,
            "mime_type": self._mime_type(),
            "base64": base64.b64encode(self.file.file.read()).decode("utf-8"),
        }

    def _mime_type(self) -> str:
        extension = self.file.filename.split(".")[-1].lower()
        if extension not in self.MIME_TYPES:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {extension}")

        return self.MIME_TYPES[extension]
