# ChunkCorpus

ChunkCorpus is a local desktop tool for annotating Greek text. Import a document, mark the beginning and continuation of noun groups, review the labels for consistency, and export token tags for linguistic analysis or a sequence-labeling experiment.

![ChunkCorpus Tagger with the original Greek sample open, a word selected for tagging, and the label distribution chart](docs/chunkcorpus.jpg)

## Getting started

Use Python 3.10 or later and Git. The core workflow was checked on Windows with Python 3.13. The desktop window also needs a working pywebview renderer on your platform.

```bash
git clone https://github.com/Spolkip/ChunkCorpus.git
cd ChunkCorpus
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Install the core dependencies and launch the app.

```bash
python -m pip install -r requirements.txt
python main.py
```

Run the app from the repository directory. It creates `tagger.db` in the working directory and opens a desktop window backed by Flask at `http://127.0.0.1:5000`. On first launch, the app downloads the Greek Punkt tokenizer if it is missing. The UI also loads Chart.js and a font from external CDNs.

Semantic search is optional. Install `requirements-semantic.txt` in the same environment, then choose **Build AI Index** under **Semantic Search**. The first index build downloads a multilingual Sentence Transformers model if it is missing, then computes sentence embeddings locally. Use an environment supported by PyTorch for this feature.

## Tag a document

1. Use the included [Greek practice text](examples/greek-noun-groups.txt) or save your own Greek text as UTF-8.
2. Choose **Workspace → Import File**. ChunkCorpus stores a local copy of the imported text and uses NLTK to split it into Greek sentences and tokens.
3. Choose an annotator. The default shortcuts are **1** for `O` (outside a noun group), **2** for `B-NG` (beginning of a noun group), and **3** for `I-NG` (continuation of a noun group). In the example, tag `Η` as `B-NG`, `μικρή` and `γάτα` as `I-NG`, and the verb and punctuation as `O`. Use **Schema** to edit the labels and shortcuts.
4. Use **Undo** or **Jump to Word** to revisit a token. Forward jumps add `O` to skipped words that have no label and preserve labels already saved. **Review Past Sentences** supports keyword and tag filters. **Link Mode** lets you add a typed relation between two tokens in the current sentence.
5. Run **Linter** to check tag sequences and **IAA** to compare annotations from the two default annotator profiles. Choose **Export CoNLL** to save the selected document and annotator’s token tags through the current position. The UTF-8 export has a token and a tag separated by a tab, with blank lines between sentences.

## Original Greek sample

The example has three original Greek sentences and 18 tokens. Import the [UTF-8 text file](examples/greek-noun-groups.txt) and compare your labels with the [reference annotations](examples/greek-noun-groups.tsv). The reference uses the same two-column layout as a CoNLL export, with a token and a BIO label separated by a tab and blank lines between sentences.

The sample sentences and labels were written for this repository and are provided for use and redistribution with the project. They contain no real names, contact details, account data, or extracts from existing corpora.

## How it works

| Component | Role |
| --- | --- |
| [main.py](main.py) | Creates the Flask app and launches the pywebview desktop window. |
| [annotation.py](annotation.py) and [workspace.py](workspace.py) | Annotation routes and the active local workspace. |
| [database.py](database.py) | SQLite schema and connection lifecycle. |
| [tokenizer.py](tokenizer.py), [validation.py](validation.py), and [semantic.py](semantic.py) | Greek tokenization, BIO checks, and optional semantic indexing. |
| [web/](web/) | HTML, CSS, and JavaScript for the workspace, tagging controls, and analytics. |
| Local SQLite database | Stores imported document text, annotator profiles, tag definitions, annotations, and relations. Back up this file separately if you need to preserve your work. |
| [requirements.txt](requirements.txt) | Core dependencies for the desktop tagging workflow. |
| [requirements-semantic.txt](requirements-semantic.txt) | Additional dependencies for semantic search. |

## Development tests

The test suite includes an integration check that tokenizes the sample with Greek Punkt and validates the reference labels. Install the core dependencies first, then run the following commands.

```bash
python -m nltk.downloader punkt_tab
python -m unittest discover -s tests -v
```

The tests use temporary databases and a fake semantic model. GitHub Actions runs them on Windows and Linux. The suite can run without opening a desktop window or downloading a model. Run `python examples/file_dialog.py` to manually check native open and save dialogs.

## Dataset provenance and privacy

The original practice sample above is the only dataset in the current repository tree. Earlier Git history contains a Greek product-review text, a 239-row tab-delimited annotation export named `tagged_corpus.csv`, and a workspace database with the review and a short test document. A review of these files found no direct contact details such as email addresses or phone numbers. This review does not establish that the text is free of all personal information.

The legacy text has no documented source or redistribution permission, and a source search did not confirm either. The legacy files remain excluded from the current tree and are still retrievable from older commits.

Before publishing a dataset, document the source and redistribution permission for each input, and review both the original text and the annotation export for personal or confidential information. Token-level exports can reproduce the source text. Keep working corpora, exports, and database files local. Store new input files in the ignored `data/` directory and exports in the ignored `exports/` directory if you keep them inside the checkout.

## License

See [LICENSE](LICENSE) for the software terms. Dataset permissions must be established separately from the software terms.
