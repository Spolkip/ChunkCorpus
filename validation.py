def find_annotation_errors(words_flat, all_tags_dict):
    errors = []
    word_tags = {}

    for idx in range(len(words_flat)):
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
            if w not in word_tags:
                word_tags[w] = {}
            word_tags[w][tag] = word_tags[w].get(tag, 0) + 1

    for w, tags in word_tags.items():
        total = sum(tags.values())
        if total >= 3 and len(tags) > 1:
            majority_tag = max(tags, key=tags.get)
            maj_count = tags[majority_tag]
            if (maj_count / total) >= 0.7:
                for idx in range(len(words_flat)):
                    if words_flat[idx]['word'] == w:
                        t = all_tags_dict.get(idx, 'O')
                        if t != 'O' and t != majority_tag:
                            errors.append({
                                "global_index": idx,
                                "word": w,
                                "error": f"Inconsistency: '{w}' is usually tagged '{majority_tag}' ({maj_count}/{total} times), but here it's tagged '{t}'."
                            })
    return errors
