# PII de-identification demo: entity-list matching + Presidio + consistent pseudonyms

A small working version of the pipeline this role describes, built for this
proposal and run end to end on **synthetic data only**. Every name, ID number,
e-mail address and company in this package is generated; any match with a real
one is coincidence.

Full numbers and before/after samples: **[results/RESULTS.md](results/RESULTS.md)**.

## Results at a glance (held-out test split, 6,358 labelled PII spans)

| Configuration | Coverage recall | Precision |
|---|---|---|
| Presidio out of the box + spaCy `en_core_web_sm` | 46.9% | 99.8% |
| Entity list only (Aho-Corasick + fuzzy surnames) | 78.9% | 100.0% |
| **Combined pipeline** | **96.5%** | **100.0%** |

*Coverage recall* counts a span only if every letter and digit in it is redacted.

* Aho-Corasick matching speed is the same for list sizes from 22k to **1,012,403 terms**
  (about 9 MB/s per core). The automaton for 1M terms builds in about 4.5 s.
* The full pipeline ran at 1,669 docs/s (29k words/s) on 14 worker processes, on a laptop
  (Ryzen 7 5800H). spaCy NER takes about 70% of that time, which drives the scaling design below.
* One person keeps one pseudonym across Gmail, Slack, Drive, Calendar, Basecamp and Zoho,
  including misspelled and transliterated forms of their name, so records stay joinable.

## What each part does

| File | Responsibility from the job post |
|---|---|
| `pii/expand.py` | Normalise the entity list and expand variants: full, "Last, First", initials, nicknames, former names, transliterations (Lakshmi/Laxmi, Iyer/Iyar), one-edit typos, e-mail local-parts, handles, org abbreviations, legal suffixes, domains. |
| `pii/matcher.py` | Deterministic **Aho-Corasick** matcher (pyahocorasick, C). It handles word boundaries, possessives, leftmost-longest overlaps and ambiguity (a surface shared by two entities is never given one person's pseudonym). Ambiguous short names match only when Capitalised. Names that are also English words (Will, Pat, Mark) are skipped at the start of a sentence. A **fuzzy surname** index (symmetric delete, edit distance 1) catches typos that were not pre-generated. |
| `pii/pipeline.py` | **Presidio**: the list as a custom `EntityRecognizer`, Aadhaar with Verhoeff checksum validation, PAN, Indian mobile, context words, per-entity thresholds, priority-based merge, NER noise filters for Hinglish chat text, spaCy sm with the parser off, `BatchAnalyzerEngine`, multi-process workers. |
| `pii/pseudonym.py` | **Consistent pseudonyms**. A collision-free vault for listed entities: same fake identity, same shape ("V. Iyer" -> "K. Talwar", "@viyer" -> "@kabir.talwar"). Keyed HMAC-SHA256 for residual PII, so every worker gives the same output with no shared state and no reverse map. |
| `pii/evaluate.py` | Coverage recall, precision, strict F1, recall **by type and by form** (nickname, typo, transliteration, outsider...), and a post-anonymisation **leak check**. |
| `pii/synth.py` | Synthetic entity list and labelled documents shaped like the six export sources, with Hinglish lines and decoys (12-digit invoice numbers that fail the Aadhaar checksum, sentence-initial "Will"/"Mark"). |
| `run_all.py` | Runs everything and writes `results/RESULTS.md` and `results/metrics.json`. |

## How the method works

1. **Dev/test split.** Rules were changed only after error analysis on the dev split. The numbers above are from the held-out test split.
2. **The list goes first, the model goes last.** Known entities are found deterministically: precise, explainable, fast, and with an entity id. Validated patterns come next. spaCy NER runs last and only adds residual names.
3. **Misses are visible.** The report lists what is still missed and why. The main gap is lone first names of people who are not on the list. The next step for that is a first-name gazetteer used with context.
4. **QA in recall terms.** A half-redacted name counts as a leak. The leak check scans the output for every gold value.

## Scaling to 9 TB/day

The list and regex layers are cheap enough to run on every byte. NER is about 300× more expensive per byte, so it runs only on extracted free text:
- skip machine fields (IDs, headers, JSON keys)
- deduplicate quoted e-mail chains and signatures first
- use list and regex only for structured CRM fields

Workers are stateless: they hold the automaton, the vault and the HMAC key, and take file batches from a queue, one process per vCPU. Throughput per source is measured on day 1, and the worker count is set from that. See the sizing table in `results/RESULTS.md`.

## Run it

```bash
python -m venv .venv && .venv/Scripts/activate        # or source .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python run_all.py            # about 1 minute on 8 cores; --quick for a smaller run
```
