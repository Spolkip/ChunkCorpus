from threading import Lock, Thread


def load_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")


class SemanticIndex:
    def __init__(self, model_loader=load_model):
        self._model_loader = model_loader
        self._model = None
        self._lock = Lock()
        self._model_lock = Lock()
        self.invalidate()

    def invalidate(self):
        with self._lock:
            self._generation = object()
            self._status = "uninitialized"
            self._embeddings = None

    @property
    def status(self):
        with self._lock:
            return self._status

    def start(self, sentences):
        with self._lock:
            if self._status in ("building", "ready"):
                return self._status
            if not sentences:
                return self._status
            generation = self._generation
            snapshot = tuple(sentences)
            self._status = "building"
            try:
                Thread(target=self._build, args=(generation, snapshot), daemon=True).start()
            except RuntimeError as error:
                self._status = f"error: {error}"
            return self._status

    def _build(self, generation, sentences):
        try:
            with self._model_lock:
                with self._lock:
                    if generation is not self._generation:
                        return
                if self._model is None:
                    self._model = self._model_loader()
                embeddings = self._model.encode(list(sentences), convert_to_tensor=True)
            status = "ready"
        except Exception as error:
            embeddings = None
            status = f"error: {error}"
        with self._lock:
            if generation is self._generation:
                self._embeddings = embeddings
                self._status = status

    def rank(self, query, sentence_count):
        import torch
        from sentence_transformers import util

        with self._lock:
            embeddings = self._embeddings
        with self._model_lock:
            query_embedding = self._model.encode(query, convert_to_tensor=True)
        scores = util.cos_sim(query_embedding, embeddings)[0]
        scores, indices = torch.topk(scores, k=min(10, sentence_count))
        return [(index.item(), score.item()) for score, index in zip(scores, indices)]
