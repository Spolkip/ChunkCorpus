import nltk


def prepare_tokenizer():
    try:
        nltk.data.find("tokenizers/punkt_tab/greek/")
    except LookupError:
        nltk.download("punkt_tab", raise_on_error=True)


def tokenize_greek(text):
    sentences = nltk.sent_tokenize(text, language="greek")
    tokens = []
    bounds = []
    for sentence_index, sentence in enumerate(sentences):
        words = nltk.word_tokenize(sentence, language="greek")
        start = len(tokens)
        for word_index, word in enumerate(words):
            tokens.append({
                "word": word,
                "sentence_index": sentence_index,
                "word_in_sentence": word_index,
                "global_index": len(tokens),
                "sentence_words": words,
            })
        bounds.append((start, len(tokens)))
    return sentences, tokens, bounds
