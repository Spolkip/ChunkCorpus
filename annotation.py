import os

import webview
from flask import Blueprint, current_app, jsonify, request

from database import get_db
from tokenizer import tokenize_greek
from validation import find_annotation_errors
from workspace import state


routes = Blueprint("annotation", __name__)


def _semantic_index():
    return current_app.extensions["semantic_index"]


def _resume_index(document_id, user_id):
    row = get_db().execute(
        "SELECT MAX(global_index) FROM annotations WHERE document_id=? AND user_id=?",
        (document_id, user_id),
    ).fetchone()
    return row[0] + 1 if row[0] is not None else 0


def _load_document_to_memory(doc_id):
    doc = get_db().execute("SELECT id, content FROM documents WHERE id=?", (doc_id,)).fetchone()
    if doc is None:
        return False

    sentences, words, bounds = tokenize_greek(doc["content"])
    next_word = _resume_index(doc["id"], state.current_user_id)
    _semantic_index().invalidate()
    state.current_document_id = doc["id"]
    state.sentences = sentences
    state.words_flat = words
    state.sentence_bounds = bounds
    state.current_word_index = next_word
    return True


def _annotation_tags():
    rows = get_db().execute(
        "SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?",
        (state.current_document_id, state.current_user_id),
    )
    return {row["global_index"]: row["tag"] for row in rows}


@routes.route('/api/get_users', methods=['GET'])
def get_users():
    conn = get_db()
    users = [{"id": r["id"], "name": r["name"]} for r in conn.execute("SELECT * FROM users")]
    return jsonify({"users": users, "current_user_id": state.current_user_id})

@routes.route('/api/set_user', methods=['POST'])
def set_user():
    state.current_user_id = request.json.get('user_id', 1)
    if state.current_document_id:
        state.current_word_index = _resume_index(state.current_document_id, state.current_user_id)
    return get_current_state()

@routes.route('/api/get_schema', methods=['GET'])
def get_schema():
    conn = get_db()
    tags = [{"id": r["id"], "name": r["name"], "shortcut": r["shortcut"]} for r in conn.execute("SELECT * FROM tags")]
    return jsonify({"tags": tags})

@routes.route('/api/save_schema', methods=['POST'])
def save_schema():
    tags = request.json.get('tags', [])
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM tags")
    for t in tags:
        c.execute("INSERT INTO tags (name, shortcut) VALUES (?, ?)", (t['name'], t['shortcut']))
    conn.commit()
    return jsonify({"success": True})

@routes.route('/api/get_documents', methods=['GET'])
def get_documents():
    conn = get_db()
    docs = [{"id": r["id"], "filename": r["filename"]} for r in conn.execute("SELECT id, filename FROM documents")]
    return jsonify({"documents": docs, "current_document_id": state.current_document_id})

@routes.route('/api/switch_document', methods=['POST'])
def switch_document():
    doc_id = request.json.get('document_id')
    if _load_document_to_memory(doc_id):
        return get_current_state()
    return jsonify({"error": "Document not found"})

@routes.route('/api/upload_document', methods=['POST'])
def upload_document():
    try:
        window = webview.windows[0] if webview.windows else None
        if not window:
            return jsonify({"error": "Window not found"})

        file_types = ('Text files (*.txt)', 'All files (*.*)')
        result = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=file_types)
        file_path = result if isinstance(result, str) else (result[0] if result else None)
    except Exception as e:
        return jsonify({"error": str(e)})

    if not file_path:
        return jsonify({"error": "No file selected"})

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    filename = os.path.basename(file_path)
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO documents (filename, content) VALUES (?, ?)", (filename, content))
    doc_id = c.lastrowid
    conn.commit()

    _load_document_to_memory(doc_id)
    return jsonify({"success": True, "document_id": doc_id})

@routes.route('/api/get_current_state', methods=['GET'])
def get_current_state():
    if state.current_document_id is None:
        return jsonify({"error": "No document loaded", "no_document": True})

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT tag, COUNT(*) as cnt FROM annotations WHERE user_id=? AND document_id=? GROUP BY tag", (state.current_user_id, state.current_document_id))
    stats = {row['tag']: row['cnt'] for row in c.fetchall()}

    if not state.words_flat or state.current_word_index >= len(state.words_flat):
        return jsonify({"finished": True, "total": len(state.words_flat), "stats": stats})

    current_item = state.words_flat[state.current_word_index]
    s_idx = current_item["sentence_index"]
    prev_sentence = state.sentences[s_idx - 1] if s_idx > 0 else ""
    next_sentence = state.sentences[s_idx + 1] if s_idx < len(state.sentences) - 1 else ""

    c.execute("SELECT id, from_idx, to_idx, relation_type FROM relations WHERE user_id=? AND document_id=? AND sentence_idx=?", (state.current_user_id, state.current_document_id, s_idx))
    relations = [{"id": r['id'], "from_idx": r['from_idx'], "to_idx": r['to_idx'], "relation_type": r['relation_type']} for r in c.fetchall()]

    return jsonify({
        "finished": False,
        "word": current_item["word"],
        "sentence": current_item["sentence_words"],
        "sentence_index": s_idx,
        "word_index_in_sentence": current_item["word_in_sentence"],
        "prev_sentence": prev_sentence,
        "next_sentence": next_sentence,
        "progress": state.current_word_index,
        "total": len(state.words_flat),
        "stats": stats,
        "relations": relations
    })

@routes.route('/api/add_relation', methods=['POST'])
def add_relation():
    data = request.json
    conn = get_db()
    conn.execute("INSERT INTO relations (document_id, user_id, sentence_idx, from_idx, to_idx, relation_type) VALUES (?, ?, ?, ?, ?, ?)",
                 (state.current_document_id, state.current_user_id, data['sentence_idx'], data['from_idx'], data['to_idx'], data['relation_type']))
    conn.commit()
    return jsonify({"success": True})

@routes.route('/api/delete_relation', methods=['POST'])
def delete_relation():
    data = request.json
    conn = get_db()
    conn.execute("DELETE FROM relations WHERE id=? AND user_id=?", (data['id'], state.current_user_id))
    conn.commit()
    return jsonify({"success": True})

@routes.route('/api/get_dashboard_stats', methods=['GET'])
def get_dashboard_stats():
    if not state.current_document_id: return jsonify({"error": "No document"})
    conn = get_db()
    tags = conn.execute("SELECT tag, COUNT(*) as cnt FROM annotations WHERE user_id=? AND document_id=? GROUP BY tag ORDER BY cnt DESC", (state.current_user_id, state.current_document_id)).fetchall()
    tag_counts = {r['tag']: r['cnt'] for r in tags}
    top_words = conn.execute("SELECT word, COUNT(*) as cnt FROM annotations WHERE user_id=? AND document_id=? AND tag != 'O' GROUP BY word ORDER BY cnt DESC LIMIT 10", (state.current_user_id, state.current_document_id)).fetchall()
    top_words_list = [{"word": r['word'], "count": r['cnt']} for r in top_words]
    return jsonify({
        "tag_distribution": tag_counts,
        "top_entities": top_words_list,
        "total_tagged": sum(tag_counts.values())
    })

def _save_annotation(conn, idx, tag_value, *, preserve_existing=False):
    item = state.words_flat[idx]
    word = "COMMA" if item["word"] == "," else item["word"]
    words = item["sentence_words"]
    i = item["word_in_sentence"]
    context = [words[j] if 0 <= j < len(words) else "NULL" for j in (i - 2, i - 1, i + 1, i + 2)]
    sql = """
        INSERT INTO annotations
        (document_id, global_index, user_id, word, word_m2, word_m1, word_p1, word_p2, tag)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(document_id, global_index, user_id)
    """
    sql += " DO NOTHING" if preserve_existing else " DO UPDATE SET tag = excluded.tag"
    conn.execute(sql, (state.current_document_id, idx, state.current_user_id, word, *context, tag_value))


@routes.route('/api/apply_tag', methods=['POST'])
def apply_tag():
    if not state.words_flat or state.current_word_index >= len(state.words_flat):
        return get_current_state()

    tag_value = request.json.get('tag', 'O')
    with get_db() as conn:
        _save_annotation(conn, state.current_word_index, tag_value)
    state.current_word_index += 1
    return get_current_state()

@routes.route('/api/undo_tag', methods=['POST'])
def undo_tag():
    if state.current_word_index > 0:
        previous_index = state.current_word_index - 1
        with get_db() as conn:
            conn.execute(
                "DELETE FROM annotations WHERE document_id=? AND global_index=? AND user_id=?",
                (state.current_document_id, previous_index, state.current_user_id),
            )
        state.current_word_index = previous_index
    return get_current_state()

@routes.route('/api/jump_to', methods=['POST'])
def jump_to():
    target_index = request.json.get('index', 0)
    if type(target_index) is not int or not 0 <= target_index < len(state.words_flat):
        return jsonify({"error": "Invalid index"})
    if target_index > state.current_word_index:
        with get_db() as conn:
            for idx in range(state.current_word_index, target_index):
                _save_annotation(conn, idx, 'O', preserve_existing=True)
    state.current_word_index = target_index
    return get_current_state()

@routes.route('/api/get_review_data', methods=['GET'])
def get_review_data():
    if not state.current_document_id: return jsonify({"sentences": []})

    all_tags_dict = _annotation_tags()
    annotated_indices = all_tags_dict.keys()

    seen_sentences = set()
    review_sentences = []

    for idx in sorted(annotated_indices):
        if idx >= len(state.words_flat): continue
        s_idx = state.words_flat[idx]["sentence_index"]
        if s_idx in seen_sentences: continue
        seen_sentences.add(s_idx)

        start_idx, end_idx = state.sentence_bounds[s_idx]
        words = []
        for w in state.words_flat[start_idx:end_idx]:
            tag = all_tags_dict.get(w['global_index'], 'O')
            words.append({
                "word": w['word'],
                "tag": tag,
                "global_index": w['global_index']
            })
        review_sentences.append(words)

    return jsonify({"sentences": review_sentences})

@routes.route('/api/search_annotations', methods=['GET'])
def search_annotations():
    if not state.current_document_id: return jsonify({"sentences": []})
    q = request.args.get('query', '').lower()
    t = request.args.get('tag', '')

    conn = get_db()

    all_tags_dict = _annotation_tags()

    query = "SELECT global_index, word, tag FROM annotations WHERE document_id=? AND user_id=?"
    params = [state.current_document_id, state.current_user_id]
    if q:
        query += " AND LOWER(word) LIKE ?"
        params.append(f"%{q}%")
    if t:
        query += " AND tag = ?"
        params.append(t)
    query += " ORDER BY global_index ASC"

    annots = conn.execute(query, tuple(params)).fetchall()
    review_sentences = []
    seen_sentences = set()

    for r in annots:
        idx = r['global_index']
        if idx >= len(state.words_flat): continue
        s_idx = state.words_flat[idx]["sentence_index"]

        if s_idx in seen_sentences:
            continue

        seen_sentences.add(s_idx)
        start_idx, end_idx = state.sentence_bounds[s_idx]

        words = []
        for w in state.words_flat[start_idx:end_idx]:
            tag = all_tags_dict.get(w['global_index'], 'O')
            words.append({
                "word": w['word'],
                "tag": tag,
                "global_index": w['global_index']
            })

        if words:
            review_sentences.append(words)

    return jsonify({"sentences": review_sentences})

@routes.route('/api/lint_dataset', methods=['GET'])
def lint_dataset():
    if state.current_document_id is None:
        return jsonify({"errors": []})
    errors = find_annotation_errors(state.words_flat[:state.current_word_index], _annotation_tags())
    return jsonify({"errors": errors})


@routes.route('/api/get_agreement', methods=['GET'])
def get_agreement():
    if not state.current_document_id: return jsonify({"error": "No document loaded"})
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, name FROM users")
    users = {r['id']: r['name'] for r in c.fetchall()}
    if len(users) < 2:
        return jsonify({"error": "Need at least two users for agreement calculation"})

    user_annots = {}
    for uid in users.keys():
        c.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (state.current_document_id, uid))
        user_annots[uid] = {r['global_index']: r['tag'] for r in c.fetchall()}


    uids = list(users.keys())
    u1, u2 = uids[0], uids[1]

    max_shared_progress = min(max(user_annots[u1], default=-1), max(user_annots[u2], default=-1))

    if max_shared_progress < 0:
        return jsonify({"message": "No overlapping annotated regions found in this document."})

    agree = 0
    total = max_shared_progress + 1

    for idx in range(total):
        t1 = user_annots[u1].get(idx, 'O')
        t2 = user_annots[u2].get(idx, 'O')
        if t1 == t2:
            agree += 1

    perc = (agree / total) * 100
    return jsonify({
        "message": f"Agreement between {users[u1]} and {users[u2]}: {perc:.2f}% ({agree}/{total} words matching in overlapping progress)"
    })

@routes.route('/api/export_conll', methods=['POST'])
def export_conll():
    if not state.current_document_id: return jsonify({"error": "No document loaded"})
    try:
        window = webview.windows[0] if webview.windows else None
        if not window:
            return jsonify({"error": "Window not found"})

        file_types = ('CoNLL files (*.conll)', 'All files (*.*)')
        result = window.create_file_dialog(webview.FileDialog.SAVE, save_filename='export.conll', file_types=file_types)
        conll_path = result if isinstance(result, str) else (result[0] if result else None)

        if not conll_path:
            return jsonify({"error": "No file selected"})

        all_tags_dict = _annotation_tags()

        with open(conll_path, 'w', encoding='utf-8') as f:
            last_sentence_idx = -1
            for idx in range(min(state.current_word_index, len(state.words_flat))):
                w_obj = state.words_flat[idx]
                tag = all_tags_dict.get(idx, 'O')
                s_idx = w_obj["sentence_index"]

                if s_idx != last_sentence_idx and last_sentence_idx != -1:
                    f.write("\n")
                last_sentence_idx = s_idx

                word = w_obj['word']
                if word == ",": word = "COMMA"
                f.write(f"{word}\t{tag}\n")

        return jsonify({"success": True, "path": os.path.abspath(conll_path)})
    except Exception as e:
        return jsonify({"error": str(e)})


@routes.route('/api/semantic_status', methods=['GET'])
def get_semantic_status():
    return jsonify({"status": _semantic_index().status})


@routes.route('/api/build_semantic_index', methods=['POST'])
def build_semantic_index():
    if not state.current_document_id:
        return jsonify({"error": "No document loaded"})
    if not state.sentences:
        return jsonify({"error": "No sentences to index"})
    return jsonify({"status": _semantic_index().start(state.sentences)})


@routes.route('/api/semantic_search', methods=['GET'])
def semantic_search():
    if not state.current_document_id:
        return jsonify({"sentences": []})
    index = _semantic_index()
    if index.status != "ready":
        return jsonify({"error": "Index not built for this document"})

    query = request.args.get("query", "")
    if not query:
        return jsonify({"sentences": []})
    try:
        ranked = index.rank(query, len(state.sentences))
    except ImportError:
        return jsonify({"error": "Semantic search dependencies not installed (torch, sentence_transformers)"})

    tags = _annotation_tags()
    results = []
    for sentence_index, score in ranked:
        start, end = state.sentence_bounds[sentence_index]
        results.append([
            {
                "word": token["word"],
                "tag": tags.get(token["global_index"], "O"),
                "global_index": token["global_index"],
                "similarity": round(score * 100, 1),
            }
            for token in state.words_flat[start:end]
        ])
    return jsonify({"sentences": results})
