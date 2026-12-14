"""External tool: RxNav, the public drug-name service of the US National Library of Medicine.

Role: member 1 (agent). The reader knows our three products and their common brands. A brand it does not
know (a new biosimilar, a misspelling) is kept as written, which splits one product into two in the
forecast. The agent asks RxNav for the active ingredient of each unknown name. No key is needed and only
the drug name is sent, never patient data. https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html
"""
import difflib, json, re, time, urllib.parse, urllib.request

BASE = "https://rxnav.nlm.nih.gov/REST/"
LINK = "https://mor.nlm.nih.gov/RxNav/search?searchBy=RXCUI&searchTerm="


class LookupError_(Exception):
    pass


def _get(path, timeout, attempts=3):
    req = urllib.request.Request(BASE + path, headers={"Accept": "application/json", "User-Agent": "espada-agent"})
    for k in range(attempts):  # a passing network error should not skip the check
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:  # network down, timeout, bad JSON: reported to the agent, never guessed
            if k == attempts - 1:
                raise LookupError_(f"تعذر الوصول إلى RxNav: {type(e).__name__}") from e
            time.sleep(1.5 * (k + 1))


def _brand(name):
    """'Hadlima 40mg pen' -> 'hadlima'. The dose and form are not part of the name RxNav knows."""
    return re.sub(r"[^a-z]", "", re.split(r"\d", str(name).lower())[0])


def lookup(name, timeout=15):
    """Returns {"query", "matched", "rxcui", "ingredients", "link"} for a confident match, or {"query", "found": False}.
    A match must look like the name asked for, so an unrelated best guess is never accepted."""
    term = re.sub(r"\s+", " ", str(name)).strip()
    want, best = _brand(term), None
    for q in dict.fromkeys([term, re.split(r"\d", term)[0].strip()]):  # full text first, then the brand alone
        if not q:
            continue
        cands = _get("approximateTerm.json?maxEntries=4&term=" + urllib.parse.quote(q), timeout)
        cands = [c for c in cands.get("approximateGroup", {}).get("candidate", []) if c.get("name") and c.get("rxcui")]
        best = next((c for c in cands if want and difflib.SequenceMatcher(None, want, _brand(c["name"])).ratio() >= 0.75), None)
        if best:
            break
    if not best:
        return {"query": term, "found": False}
    rel = _get(f"rxcui/{best['rxcui']}/related.json?tty=IN", timeout)
    ins = sorted({p["name"].lower() for g in rel.get("relatedGroup", {}).get("conceptGroup", []) or []
                  for p in g.get("conceptProperties", []) or []})
    if not ins:
        return {"query": term, "found": False}
    return {"query": term, "found": True, "matched": best["name"], "rxcui": best["rxcui"], "ingredients": ins,
            "link": LINK + best["rxcui"]}
