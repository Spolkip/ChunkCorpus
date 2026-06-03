import csv
import json
import nltk
import string
import os
import sqlite3
import threading
import webbrowser
from flask import Flask, jsonify, request, send_from_directory
import sys
import re
import webview

nltk.download('punkt', quiet=True)
nltk.download('punkt_tab', quiet=True)

app = Flask(__name__, static_folder='web')
DB_FILE = "tagger.db"

# State
current_document_id = None
corpus_text = ""
sentences = []
words_flat = [] 
sentence_bounds = []
current_word_index = 0
current_user_id = 1

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tags (id INTEGER PRIMARY KEY, name TEXT, shortcut TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        filename TEXT, 
        content TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS annotations (
        document_id INTEGER,
        global_index INTEGER,
        user_id INTEGER,
        word TEXT,
        word_m2 TEXT,
        word_m1 TEXT,
        word_p1 TEXT,
        word_p2 TEXT,
        tag TEXT,
        PRIMARY KEY (document_id, global_index, user_id)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS relations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        user_id INTEGER,
        sentence_idx INTEGER,
        from_idx INTEGER,
        to_idx INTEGER,
        relation_type TEXT
    )''')
    c.execute("SELECT count(*) FROM users")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO users (id, name) VALUES (1, 'Annotator A'), (2, 'Annotator B')")
    c.execute("SELECT count(*) FROM tags")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO tags (name, shortcut) VALUES ('O', '1'), ('B-NG', '2'), ('I-NG', '3')")
    conn.commit()
    conn.close()

init_db()

def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def _load_document_to_memory(doc_id):
    global corpus_text, sentences, words_flat, current_word_index, current_document_id, semantic_status, sentence_bounds
    current_document_id = doc_id
    semantic_status = "uninitialized"
    
    conn = get_db()
    doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        return False
        
    corpus_text = doc['content']
    sentences = nltk.sent_tokenize(corpus_text, language='greek')
    words_flat = []
    sentence_bounds = []
    
    word_idx = 0
    for s_idx, sentence in enumerate(sentences):
        words = nltk.word_tokenize(sentence, language='greek')
        start_idx = word_idx
        for w_idx, w in enumerate(words):
            words_flat.append({
                "word": w,
                "sentence_index": s_idx,
                "word_in_sentence": w_idx,
                "global_index": word_idx,
                "sentence_words": words
            })
            word_idx += 1
        sentence_bounds.append((start_idx, word_idx))
            
    # Find current index for this user/doc
    c = conn.cursor()
    c.execute("SELECT MAX(global_index) FROM annotations WHERE user_id=? AND document_id=?", (current_user_id, current_document_id))
    max_idx = c.fetchone()[0]
    if max_idx is not None:
        current_word_index = max_idx + 1
    else:
        current_word_index = 0
        
    return True

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory(app.static_folder, path)

@app.route('/api/get_users', methods=['GET'])
def get_users():
    conn = get_db()
    users = [{"id": r["id"], "name": r["name"]} for r in conn.execute("SELECT * FROM users")]
    return jsonify({"users": users, "current_user_id": current_user_id})

@app.route('/api/set_user', methods=['POST'])
def set_user():
    global current_user_id, current_word_index
    current_user_id = request.json.get('user_id', 1)
    if current_document_id:
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT MAX(global_index) FROM annotations WHERE user_id=? AND document_id=?", (current_user_id, current_document_id))
        max_idx = c.fetchone()[0]
        if max_idx is not None:
            current_word_index = max_idx + 1
        else:
            current_word_index = 0
    return get_current_state()

@app.route('/api/get_schema', methods=['GET'])
def get_schema():
    conn = get_db()
    tags = [{"id": r["id"], "name": r["name"], "shortcut": r["shortcut"]} for r in conn.execute("SELECT * FROM tags")]
    return jsonify({"tags": tags})

@app.route('/api/save_schema', methods=['POST'])
def save_schema():
    tags = request.json.get('tags', [])
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM tags")
    for t in tags:
        c.execute("INSERT INTO tags (name, shortcut) VALUES (?, ?)", (t['name'], t['shortcut']))
    conn.commit()
    return jsonify({"success": True})

@app.route('/api/get_documents', methods=['GET'])
def get_documents():
    conn = get_db()
    docs = [{"id": r["id"], "filename": r["filename"]} for r in conn.execute("SELECT id, filename FROM documents")]
    return jsonify({"documents": docs, "current_document_id": current_document_id})

@app.route('/api/switch_document', methods=['POST'])
def switch_document():
    doc_id = request.json.get('document_id')
    if _load_document_to_memory(doc_id):
        return get_current_state()
    return jsonify({"error": "Document not found"})

@app.route('/api/upload_document', methods=['POST'])
def upload_document():
    try:
        window = webview.windows[0] if webview.windows else None
        if not window:
            return jsonify({"error": "Window not found"})
        
        file_types = ('Text files (*.txt)', 'All files (*.*)')
        result = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=file_types)
        file_path = result[0] if result else None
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

@app.route('/api/get_current_state', methods=['GET'])
def get_current_state():
    if current_document_id is None:
        return jsonify({"error": "No document loaded", "no_document": True})
        
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT tag, COUNT(*) as cnt FROM annotations WHERE user_id=? AND document_id=? GROUP BY tag", (current_user_id, current_document_id))
    stats = {row['tag']: row['cnt'] for row in c.fetchall()}

    if not words_flat or current_word_index >= len(words_flat):
        return jsonify({"finished": True, "total": len(words_flat), "stats": stats})
        
    current_item = words_flat[current_word_index]
    s_idx = current_item["sentence_index"]
    prev_sentence = sentences[s_idx - 1] if s_idx > 0 else ""
    next_sentence = sentences[s_idx + 1] if s_idx < len(sentences) - 1 else ""
    
    c.execute("SELECT id, from_idx, to_idx, relation_type FROM relations WHERE user_id=? AND document_id=? AND sentence_idx=?", (current_user_id, current_document_id, s_idx))
    relations = [{"id": r['id'], "from_idx": r['from_idx'], "to_idx": r['to_idx'], "relation_type": r['relation_type']} for r in c.fetchall()]
    
    return jsonify({
        "finished": False,
        "word": current_item["word"],
        "sentence": current_item["sentence_words"],
        "sentence_index": s_idx,
        "word_index_in_sentence": current_item["word_in_sentence"],
        "prev_sentence": prev_sentence,
        "next_sentence": next_sentence,
        "progress": current_word_index,
        "total": len(words_flat),
        "stats": stats,
        "relations": relations
    })

@app.route('/api/add_relation', methods=['POST'])
def add_relation():
    data = request.json
    conn = get_db()
    conn.execute("INSERT INTO relations (document_id, user_id, sentence_idx, from_idx, to_idx, relation_type) VALUES (?, ?, ?, ?, ?, ?)",
                 (current_document_id, current_user_id, data['sentence_idx'], data['from_idx'], data['to_idx'], data['relation_type']))
    conn.commit()
    return jsonify({"success": True})

@app.route('/api/delete_relation', methods=['POST'])
def delete_relation():
    data = request.json
    conn = get_db()
    conn.execute("DELETE FROM relations WHERE id=? AND user_id=?", (data['id'], current_user_id))
    conn.commit()
    return jsonify({"success": True})

@app.route('/api/get_dashboard_stats', methods=['GET'])
def get_dashboard_stats():
    if not current_document_id: return jsonify({"error": "No document"})
    conn = get_db()
    tags = conn.execute("SELECT tag, COUNT(*) as cnt FROM annotations WHERE user_id=? AND document_id=? GROUP BY tag ORDER BY cnt DESC", (current_user_id, current_document_id)).fetchall()
    tag_counts = {r['tag']: r['cnt'] for r in tags}
    top_words = conn.execute("SELECT word, COUNT(*) as cnt FROM annotations WHERE user_id=? AND document_id=? AND tag != 'O' GROUP BY word ORDER BY cnt DESC LIMIT 10", (current_user_id, current_document_id)).fetchall()
    top_words_list = [{"word": r['word'], "count": r['cnt']} for r in top_words]
    return jsonify({
        "tag_distribution": tag_counts,
        "top_entities": top_words_list,
        "total_tagged": sum(tag_counts.values())
    })

def _save_annotation(idx, tag_value):
    conn = get_db()
    c = conn.cursor()
    item = words_flat[idx]
    word = item["word"]
    if word == ",": word = "COMMA"
    words = item["sentence_words"]
    i = item["word_in_sentence"]
    
    wm2 = words[i - 2] if i >= 2 else 'NULL'
    wm1 = words[i - 1] if i >= 1 else 'NULL'
    wp1 = words[i + 1] if i < len(words) - 1 else 'NULL'
    wp2 = words[i + 2] if i < len(words) - 2 else 'NULL'
    
    c.execute('''INSERT OR REPLACE INTO annotations 
                 (document_id, global_index, user_id, word, word_m2, word_m1, word_p1, word_p2, tag)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
              (current_document_id, idx, current_user_id, word, wm2, wm1, wp1, wp2, tag_value))
    conn.commit()

@app.route('/api/apply_tag', methods=['POST'])
def apply_tag():
    global current_word_index
    if not words_flat or current_word_index >= len(words_flat):
        return get_current_state()
        
    tag_value = request.json.get('tag', 'O')
    _save_annotation(current_word_index, tag_value)
    current_word_index += 1
    return get_current_state()

@app.route('/api/undo_tag', methods=['POST'])
def undo_tag():
    global current_word_index
    if current_word_index > 0:
        current_word_index -= 1
        conn = get_db()
        c = conn.cursor()
        c.execute("DELETE FROM annotations WHERE document_id=? AND global_index=? AND user_id=?", (current_document_id, current_word_index, current_user_id))
        conn.commit()
    return get_current_state()

@app.route('/api/jump_to', methods=['POST'])
def jump_to():
    global current_word_index
    target_index = request.json.get('index', 0)
    if target_index < 0 or target_index >= len(words_flat):
        return jsonify({"error": "Invalid index"})
    if target_index > current_word_index:
        for idx in range(current_word_index, target_index):
            _save_annotation(idx, 'O')
    current_word_index = target_index
    return get_current_state()

@app.route('/api/get_review_data', methods=['GET'])
def get_review_data():
    if not current_document_id: return jsonify({"sentences": []})
    conn = get_db()
    
    c = conn.execute("SELECT DISTINCT global_index FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, current_user_id))
    annotated_indices = [r['global_index'] for r in c.fetchall()]
    
    if not annotated_indices:
        return jsonify({"sentences": []})
        
    all_tags_dict = {r['global_index']: r['tag'] for r in conn.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, current_user_id)).fetchall()}
    
    seen_sentences = set()
    review_sentences = []
    
    for idx in sorted(annotated_indices):
        if idx >= len(words_flat): continue
        s_idx = words_flat[idx]["sentence_index"]
        if s_idx in seen_sentences: continue
        seen_sentences.add(s_idx)
        
        start_idx, end_idx = sentence_bounds[s_idx]
        words = []
        for w in words_flat[start_idx:end_idx]:
            tag = all_tags_dict.get(w['global_index'], 'O')
            words.append({
                "word": w['word'],
                "tag": tag,
                "global_index": w['global_index']
            })
        review_sentences.append(words)
        
    return jsonify({"sentences": review_sentences})

@app.route('/api/search_annotations', methods=['GET'])
def search_annotations():
    if not current_document_id: return jsonify({"sentences": []})
    q = request.args.get('query', '').lower()
    t = request.args.get('tag', '')
    
    conn = get_db()
    
    all_tags_dict = {r['global_index']: r['tag'] for r in conn.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, current_user_id)).fetchall()}
    
    query = "SELECT global_index, word, tag FROM annotations WHERE document_id=? AND user_id=?"
    params = [current_document_id, current_user_id]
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
        if idx >= len(words_flat): continue
        s_idx = words_flat[idx]["sentence_index"]
        
        if s_idx in seen_sentences:
            continue
            
        seen_sentences.add(s_idx)
        start_idx, end_idx = sentence_bounds[s_idx]
        
        words = []
        for w in words_flat[start_idx:end_idx]:
            tag = all_tags_dict.get(w['global_index'], 'O')
            words.append({
                "word": w['word'],
                "tag": tag,
                "global_index": w['global_index']
            })
        
        if words:
            review_sentences.append(words)
            
    return jsonify({"sentences": review_sentences})

@app.route('/api/lint_dataset', methods=['GET'])
def lint_dataset():
    if not current_document_id: return jsonify({"errors": []})
    conn = get_db()
    all_tags_dict = {r['global_index']: r['tag'] for r in conn.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, current_user_id)).fetchall()}
    
    errors = []
    word_tags = {}
    
    for idx in range(min(current_word_index, len(words_flat))):
        w_obj = words_flat[idx]
        w = w_obj['word']
        tag = all_tags_dict.get(idx, 'O')
        
        if tag.startswith('I-'):
            suffix = tag[2:]
            prev_tag = all_tags_dict.get(idx - 1, 'O') if idx > 0 else 'O'
            curr_s_idx = w_obj['sentence_index']
            prev_s_idx = words_flat[idx - 1]['sentence_index'] if idx > 0 else -1
            
            if curr_s_idx != prev_s_idx or not (prev_tag == f"B-{suffix}" or prev_tag == f"I-{suffix}"):
                errors.append({
                    "global_index": idx,
                    "word": w,
                    "error": f"Invalid BIO format: {tag} must follow B-{suffix} or I-{suffix} in the same sentence."
                })
        
        if tag != 'O':
            if w not in word_tags: word_tags[w] = {}
            word_tags[w][tag] = word_tags[w].get(tag, 0) + 1
            
    for w, tags in word_tags.items():
        total = sum(tags.values())
        if total >= 3 and len(tags) > 1:
            majority_tag = max(tags, key=tags.get)
            maj_count = tags[majority_tag]
            if (maj_count / total) >= 0.7:
                for idx in range(min(current_word_index, len(words_flat))):
                    if words_flat[idx]['word'] == w:
                        t = all_tags_dict.get(idx, 'O')
                        if t != 'O' and t != majority_tag:
                            errors.append({
                                "global_index": idx,
                                "word": w,
                                "error": f"Inconsistency: '{w}' is usually tagged '{majority_tag}' ({maj_count}/{total} times), but here it's tagged '{t}'."
                            })
                            
    return jsonify({"errors": errors})

@app.route('/api/get_agreement', methods=['GET'])
def get_agreement():
    if not current_document_id: return jsonify({"error": "No document loaded"})
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, name FROM users")
    users = {r['id']: r['name'] for r in c.fetchall()}
    if len(users) < 2:
        return jsonify({"error": "Need at least two users for agreement calculation"})
        
    user_annots = {}
    user_progress = {}
    for uid in users.keys():
        c.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, uid))
        user_annots[uid] = {r['global_index']: r['tag'] for r in c.fetchall()}
        
        c.execute("SELECT MAX(global_index) FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, uid))
        max_idx = c.fetchone()[0]
        user_progress[uid] = max_idx if max_idx is not None else -1
        
    uids = list(users.keys())
    u1, u2 = uids[0], uids[1]
    
    max_shared_progress = min(user_progress[u1], user_progress[u2])
    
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

@app.route('/api/export_conll', methods=['POST'])
def export_conll():
    if not current_document_id: return jsonify({"error": "No document loaded"})
    try:
        window = webview.windows[0] if webview.windows else None
        if not window:
            return jsonify({"error": "Window not found"})
            
        file_types = ('CoNLL files (*.conll)', 'All files (*.*)')
        result = window.create_file_dialog(webview.FileDialog.SAVE, save_filename='export.conll', file_types=file_types)
        conll_path = result if isinstance(result, str) else (result[0] if result else None)
        
        if not conll_path:
            return jsonify({"error": "No file selected"})
            
        conn = get_db()
        all_tags_dict = {r['global_index']: r['tag'] for r in conn.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, current_user_id)).fetchall()}
        
        with open(conll_path, 'w', encoding='utf-8') as f:
            last_sentence_idx = -1
            for idx in range(min(current_word_index, len(words_flat))):
                w_obj = words_flat[idx]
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

# Semantic Search Engine
semantic_model = None
sentence_embeddings = None
semantic_status = "uninitialized"
semantic_document_id = None

@app.route('/api/semantic_status', methods=['GET'])
def get_semantic_status():
    global semantic_status, semantic_document_id
    if semantic_document_id != current_document_id:
        semantic_status = "uninitialized"
    return jsonify({"status": semantic_status})

@app.route('/api/build_semantic_index', methods=['POST'])
def build_semantic_index():
    global semantic_status, semantic_document_id
    if not current_document_id: return jsonify({"error": "No document loaded"})
    if semantic_status in ["building", "ready"] and semantic_document_id == current_document_id:
        return jsonify({"status": semantic_status})
        
    semantic_status = "building"
    semantic_document_id = current_document_id
    
    def build_task():
        global semantic_model, sentence_embeddings, semantic_status
        try:
            from sentence_transformers import SentenceTransformer # type: ignore
            if not semantic_model:
                semantic_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
            sentence_embeddings = semantic_model.encode(sentences, convert_to_tensor=True)
            semantic_status = "ready"
        except Exception as e:
            semantic_status = f"error: {str(e)}"
            
    threading.Thread(target=build_task, daemon=True).start()
    return jsonify({"status": semantic_status})

@app.route('/api/semantic_search', methods=['GET'])
def semantic_search():
    global semantic_model, sentence_embeddings, semantic_status
    if not current_document_id: return jsonify({"sentences": []})
    if semantic_status != "ready" or semantic_document_id != current_document_id:
        return jsonify({"error": "Index not built for this document"})
        
    query = request.args.get('query', '')
    if not query:
        return jsonify({"sentences": []})
        
    try:
        import torch # type: ignore
        from sentence_transformers import util # type: ignore
    except ImportError:
        return jsonify({"error": "Semantic search dependencies not installed (torch, sentence_transformers)"})
    
    query_embedding = semantic_model.encode(query, convert_to_tensor=True)
    cos_scores = util.cos_sim(query_embedding, sentence_embeddings)[0]
    
    k = min(10, len(sentences))
    top_results = torch.topk(cos_scores, k=k)
    
    conn = get_db()
    all_tags_dict = {r['global_index']: r['tag'] for r in conn.execute("SELECT global_index, tag FROM annotations WHERE document_id=? AND user_id=?", (current_document_id, current_user_id)).fetchall()}
    review_sentences = []
    
    for score, s_idx in zip(top_results[0], top_results[1]):
        s_idx = s_idx.item()
        score_val = score.item()
        
        start_idx, end_idx = sentence_bounds[s_idx]
        words = []
        for w in words_flat[start_idx:end_idx]:
            tag = all_tags_dict.get(w['global_index'], 'O')
            words.append({
                "word": w['word'],
                "tag": tag,
                "global_index": w['global_index'],
                "similarity": round(score_val * 100, 1)
            })
        
        if words:
            review_sentences.append(words)
            
    return jsonify({"sentences": review_sentences})

if __name__ == '__main__':
    print("Starting native PC app...")
    def start_server():
        app.run(host='127.0.0.1', port=5000)
        
    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()
    
    webview.create_window("ChunkCorpus Tagger", "http://127.0.0.1:5000", width=1280, height=800)
    webview.start()
