from pathlib import Path
from threading import RLock, Thread

from flask import Flask, g, request, send_from_directory

from annotation import routes
from database import close_db, init_db
from semantic import SemanticIndex
from tokenizer import prepare_tokenizer
from workspace import Workspace


def create_app(database_path="tagger.db", *, semantic_index=None):
    app = Flask(__name__, static_folder=str(Path(__file__).parent / "web"))
    app.config["DATABASE"] = database_path
    init_db(database_path)
    app.extensions["workspace"] = Workspace()
    app.extensions["semantic_index"] = semantic_index if semantic_index is not None else SemanticIndex()
    workspace_lock = RLock()

    @app.before_request
    def lock_workspace():
        if request.blueprint == routes.name:
            workspace_lock.acquire()
            g.workspace_locked = True

    @app.teardown_request
    def unlock_workspace(error):
        if g.pop("workspace_locked", False):
            workspace_lock.release()

    app.teardown_appcontext(close_db)
    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/<path:path>")
    def static_files(path):
        return send_from_directory(app.static_folder, path)

    app.register_blueprint(routes)
    return app


def main():
    import webview

    prepare_tokenizer()
    app = create_app()
    Thread(target=app.run, kwargs={"host": "127.0.0.1", "port": 5000}, daemon=True).start()
    webview.create_window("ChunkCorpus Tagger", "http://127.0.0.1:5000", width=1280, height=800)
    webview.start()


if __name__ == "__main__":
    main()
