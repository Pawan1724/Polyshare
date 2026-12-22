"""Presidio analyzer with custom recognizers, merge rules and batch processing.

Detection layers, from highest to lowest priority when spans overlap:
  0  e-mail addresses (list or Presidio), so a domain hit never splits an e-mail
  1  EntityListRecognizer: the Aho-Corasick client list, score 1.0, entity id
  2  pattern recognizers with validation: Aadhaar (Verhoeff), PAN, Indian
     mobile numbers, plus Presidio's built-ins (phone, card, IBAN, IP...)
  3  spaCy NER (en_core_web_sm), for names that are not on the list

Production uses spaCy sm, not transformers: sm is cheap enough for this
volume, and the list layer gives the recall on known people. Parser is
disabled; NER, tagger and lemmatizer stay on because Presidio's context words
match on lemmas.

Speed notes measured on this machine (see results/RESULTS.md):
  * thinc's BLIS kernels in the Windows wheel ran at 21 GFLOP/s against 300
    for numpy, so spaCy is switched to numpy ops: 1.6x more words per second.
  * one BLAS thread per worker process; parallelism comes from processes.
  * the phonenumbers library is the second-biggest cost: regions limited
    to the ones the data needs (IN, US, GB).
"""
import logging
import os
import warnings

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

from thinc.api import NumpyOps, set_current_ops  # noqa: E402

set_current_ops(NumpyOps(use_blis=False))

from presidio_analyzer import (AnalyzerEngine, BatchAnalyzerEngine, EntityRecognizer,  # noqa: E402
                               Pattern, PatternRecognizer, RecognizerResult)
from presidio_analyzer.nlp_engine import NlpEngineProvider  # noqa: E402
from presidio_analyzer.predefined_recognizers import PhoneRecognizer  # noqa: E402

from .indian_ids import aadhaar_valid  # noqa: E402
from .names import NER_STOPWORDS  # noqa: E402

warnings.filterwarnings("ignore")
logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)

TARGET_ENTITIES = ["PERSON", "ORGANIZATION", "EMAIL_ADDRESS", "USERNAME", "PHONE_NUMBER",
                   "IN_PAN", "IN_AADHAAR", "CREDIT_CARD", "IBAN_CODE", "IP_ADDRESS"]

# Per-entity score thresholds. Changed only after error analysis on the dev split.
THRESHOLDS = {"PERSON": 0.6, "ORGANIZATION": 0.9, "PHONE_NUMBER": 0.4, "IN_PAN": 0.5,
              "IN_AADHAAR": 0.5, "EMAIL_ADDRESS": 0.5, "USERNAME": 0.5}
# spaCy sm's ORG label is too noisy on chat text ("Q3", "KYC", "Mobile"); ORGs
# on the client list are caught by the list layer instead.
DROP_NER_TYPES = {"ORGANIZATION"}


class EntityListRecognizer(EntityRecognizer):
    """Client list (Aho-Corasick) plus fuzzy surnames, as one Presidio recognizer.
    Exact and fuzzy hits may overlap; merge() keeps the longer one."""

    def __init__(self, matcher, fuzzy=None):
        self.matcher, self.fuzzy = matcher, fuzzy
        super().__init__(supported_entities=["PERSON", "ORGANIZATION", "EMAIL_ADDRESS", "USERNAME"],
                         name="EntityListRecognizer", supported_language="en")

    def load(self):
        pass

    def analyze(self, text, entities, nlp_artifacts=None):
        return [RecognizerResult(h.etype, h.start, h.end, 1.0, recognition_metadata={
                    RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
                    RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                    "entity_id": h.entity_id, "form": h.form})
                for h in list_hits(text, self.matcher, self.fuzzy) if h.etype in entities]


def list_hits(text, matcher, fuzzy=None):
    hits = matcher.find(text)
    if fuzzy is not None:
        hits += fuzzy.find(text, [])
    return hits


class AadhaarRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(supported_entity="IN_AADHAAR", name="AadhaarVerhoeff",
                         patterns=[Pattern("aadhaar", r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)", 0.5)],
                         context=["aadhaar", "aadhar", "uidai", "uid", "kyc"])

    def validate_result(self, pattern_text):
        return aadhaar_valid(pattern_text)       # False -> dropped, True -> score 1.0


def in_pan_recognizer():
    return PatternRecognizer(
        supported_entity="IN_PAN", name="IndianPAN",
        patterns=[Pattern("pan_person", r"\b[A-Z]{3}P[A-Z]\d{4}[A-Z]\b", 0.6),
                  Pattern("pan_other", r"\b[A-Z]{3}[ABCFGHJLT][A-Z]\d{4}[A-Z]\b", 0.4)],
        context=["pan", "permanent account", "income tax", "kyc"])


def in_mobile_recognizer():
    return PatternRecognizer(
        supported_entity="PHONE_NUMBER", name="IndianMobile",
        patterns=[Pattern("in_mobile", r"(?<![\d+])(?:\+91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\d)", 0.5)],
        context=["mobile", "phone", "call", "number", "whatsapp", "contact"])


def build_analyzer(matcher=None, fuzzy=None, use_ner=True, use_patterns=True,
                   custom_patterns=True) -> AnalyzerEngine:
    nlp_engine = NlpEngineProvider(nlp_configuration={
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
    }).create_engine()
    nlp = nlp_engine.nlp["en"]
    if "parser" in nlp.pipe_names:
        nlp.disable_pipe("parser")
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
    reg = analyzer.registry
    if not use_ner:
        reg.remove_recognizer("SpacyRecognizer")
    if not use_patterns:
        for r in list(reg.recognizers):
            if r.name != "SpacyRecognizer":
                reg.remove_recognizer(r.name)
    elif custom_patterns:
        reg.remove_recognizer("PhoneRecognizer")
        reg.add_recognizer(PhoneRecognizer(supported_regions=("IN", "US", "GB")))
        reg.add_recognizer(AadhaarRecognizer())
        reg.add_recognizer(in_pan_recognizer())
        reg.add_recognizer(in_mobile_recognizer())
    if matcher is not None:
        reg.add_recognizer(EntityListRecognizer(matcher, fuzzy))
    return analyzer


def _rank(r: RecognizerResult) -> float:
    meta = r.recognition_metadata or {}
    from_list = meta.get(RecognizerResult.RECOGNIZER_NAME_KEY) == "EntityListRecognizer"
    if r.entity_type == "EMAIL_ADDRESS":
        return 0.0 if from_list else 0.5
    if from_list:
        return 1.0
    if meta.get(RecognizerResult.RECOGNIZER_NAME_KEY) == "SpacyRecognizer":
        return 3.0
    return 2.0


def ner_noise(text: str, r) -> bool:
    """spaCy sm false positives seen in the dev-split error analysis:
    Hinglish chat words ("kal ka", "ho gaya hai") are lower-case, field
    labels ("Aadhaar", "Owner") and English words ("Mark this...") are on a
    stoplist, and "Customer ID 7120..." contains digits."""
    span = text[r.start:r.end]
    words = span.replace("'s", "").split()
    if r.entity_type in DROP_NER_TYPES:
        return True
    if r.entity_type != "PERSON":
        return False
    return (any(ch.isdigit() for ch in span) or not any(w[:1].isupper() for w in words)
            or all(w.lower().strip(".,:;") in NER_STOPWORDS for w in words))


def merge(results, text=""):
    """Thresholds and noise filters, then one non-overlapping set of spans in
    priority order."""
    keep = []
    for r in results:
        is_ner = (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "SpacyRecognizer"
        if is_ner and ner_noise(text, r):
            continue
        if r.score < THRESHOLDS.get(r.entity_type, 0.5):
            continue
        keep.append(r)
    keep.sort(key=lambda r: (_rank(r), -(r.end - r.start), r.start))
    taken, out = [], []
    for r in keep:
        if all(r.end <= a or r.start >= b for a, b in taken):
            taken.append((r.start, r.end))
            out.append(r)
    return sorted(out, key=lambda r: r.start)


def analyze_batch(analyzer, texts, batch_size=64):
    batch = BatchAnalyzerEngine(analyzer_engine=analyzer)
    raw = batch.analyze_iterator(texts, language="en", entities=TARGET_ENTITIES, batch_size=batch_size)
    return [merge(rs, t) for rs, t in zip(raw, texts)]


def anonymize(text, results, pseudo):
    out, last = [], 0
    for r in results:
        meta = r.recognition_metadata or {}
        out.append(text[last:r.start])
        out.append(pseudo.replace(text[r.start:r.end], r.entity_type, meta.get("form"), meta.get("entity_id")))
        last = r.end
    out.append(text[last:])
    return "".join(out)


# ------------------------------------------------------ parallel workers
_W = {}


def _init_worker(entities_path, key, typos):
    from .expand import build_matcher
    from .matcher import FuzzyNameIndex
    from .pseudonym import Pseudonymizer
    from .synth import read_jsonl
    rows = read_jsonl(entities_path)
    people = [r for r in rows if r["type"] == "PERSON"]
    orgs = [r for r in rows if r["type"] == "ORGANIZATION"]
    m = build_matcher(people, orgs, typos)
    _W["analyzer"] = build_analyzer(m, FuzzyNameIndex(people))
    _W["pseudo"] = Pseudonymizer(key, people, orgs)


def _work(texts):
    res = analyze_batch(_W["analyzer"], texts)
    return [anonymize(t, r, _W["pseudo"]) for t, r in zip(texts, res)]


def run_parallel(texts, entities_path, key, workers, chunk=256, typos=True):
    """Each worker loads spaCy and the automaton once, then takes chunks of docs.
    In production the same function sits behind a queue of export files,
    one process per vCPU, on as many VMs as the daily target needs."""
    import multiprocessing as mp
    chunks = [texts[i:i + chunk] for i in range(0, len(texts), chunk)]
    with mp.get_context("spawn").Pool(workers, initializer=_init_worker,
                                      initargs=(entities_path, key, typos)) as pool:
        pool.map(_work, [chunks[0]] * workers, chunksize=1)    # warm-up: models loaded
        import time
        t0 = time.perf_counter()
        out = [t for part in pool.imap(_work, chunks) for t in part]
        return out, time.perf_counter() - t0
