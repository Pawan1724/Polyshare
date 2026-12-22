"""Evaluation on labelled samples.

Three numbers, because de-identification QA needs all three:
  * coverage recall: a gold PII span counts as caught only if every one of its
    letters and digits is inside a redaction. A half-redacted name is a leak.
    This is the number a QA target should be set on.
  * precision: a predicted span is correct if it overlaps a gold span.
    False positives cost readability, not privacy.
  * strict F1: exact boundaries and the right type, for tuning recognizers.
Recall is also split by gold type and by *form* (nickname, typo,
transliteration, outsider...), which shows where to work next.
"""
import re
from collections import defaultdict


def _covered(gold, preds, text):
    mask = [False] * (gold["end"] - gold["start"])
    for s, e, _ in preds:
        for i in range(max(s, gold["start"]), min(e, gold["end"])):
            mask[i - gold["start"]] = True
    return all(m or not text[gold["start"] + i].isalnum() for i, m in enumerate(mask))


def score(docs, predictions):
    """predictions: list (one per doc) of [(start, end, type), ...]"""
    by_type = defaultdict(lambda: [0, 0])
    by_form = defaultdict(lambda: [0, 0])
    tp_p = fp = strict_tp = n_gold = n_pred = 0
    fns, fps = [], []
    for doc, preds in zip(docs, predictions):
        text = doc["text"]
        for g in doc["spans"]:
            ok = _covered(g, preds, text)
            n_gold += 1
            for key, bucket in ((g["type"], by_type), (g["form"], by_form)):
                bucket[key][0] += ok
                bucket[key][1] += 1
            if not ok:
                fns.append((doc["source"], g["type"], g["form"], text[g["start"]:g["end"]]))
            if any(s == g["start"] and e == g["end"] and t == g["type"] for s, e, t in preds):
                strict_tp += 1
        for s, e, t in preds:
            n_pred += 1
            if any(s < g["end"] and e > g["start"] for g in doc["spans"]):
                tp_p += 1
            else:
                fp += 1
                lo, hi = max(0, s - 25), min(len(text), e + 25)
                fps.append((doc["source"], t, text[s:e], text[lo:hi].replace("\n", " ")))
    recall = sum(v[0] for v in by_type.values()) / max(1, n_gold)
    precision = tp_p / max(1, n_pred)
    sp, sr = strict_tp / max(1, n_pred), strict_tp / max(1, n_gold)
    return {
        "gold_spans": n_gold, "predicted_spans": n_pred,
        "coverage_recall": recall, "precision": precision,
        "strict_f1": 2 * sp * sr / max(1e-9, sp + sr),
        "recall_by_type": {k: v[0] / v[1] for k, v in sorted(by_type.items())},
        "count_by_type": {k: v[1] for k, v in sorted(by_type.items())},
        "recall_by_form": {k: v[0] / v[1] for k, v in sorted(by_form.items())},
        "count_by_form": {k: v[1] for k, v in sorted(by_form.items())},
        "false_negatives": fns, "false_positives": fps,
    }


def leak_check(docs, anonymized):
    """After anonymisation, look for any gold PII value still in the output.
    Pseudonym pools share no names with the source pools, so any hit is a leak."""
    leaks = []
    for doc, out in zip(docs, anonymized):
        for g in doc["spans"]:
            val = doc["text"][g["start"]:g["end"]]
            parts = [val] + ([w for w in re.split(r"[\s,.]+", val) if len(w) >= 4]
                             if g["type"] == "PERSON" else [])
            for p in parts:
                if re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", out, flags=re.I):
                    leaks.append((doc["id"], g["type"], g["form"], p))
                    break
    return leaks
