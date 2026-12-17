from dataclasses import dataclass, field

from flask import current_app
from werkzeug.local import LocalProxy


@dataclass
class Workspace:
    current_document_id: int | None = None
    current_user_id: int = 1
    current_word_index: int = 0
    sentences: list[str] = field(default_factory=list)
    words_flat: list[dict] = field(default_factory=list)
    sentence_bounds: list[tuple[int, int]] = field(default_factory=list)


state = LocalProxy(lambda: current_app.extensions["workspace"])
