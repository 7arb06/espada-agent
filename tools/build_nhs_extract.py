"""Builds data/open/nhs_scmd_3_biologics.csv from official NHSBSA open data.

Source: NHS Business Services Authority, Finalised Secondary Care Medicines Data (SCMD)
with indicative price. Contains public sector information licensed under the
Open Government Licence v3.0.

Downloads 12 monthly CSVs (~36 MB each) one at a time, keeps only 3 biologic
products, sums them per month, and deletes each raw file after reading it.

  uv run --no-project --python 3.11 tools/build_nhs_extract.py
"""
import csv, io, json, os, sys, tempfile, urllib.request

PKG = "https://opendata.nhsbsa.net/api/3/action/package_show?id=finalised-secondary-care-medicines-data-scmd-with-indicative-price"
MONTHS = [f"2025{m:02d}" for m in range(4, 13)] + [f"2026{m:02d}" for m in range(1, 4)]
PRODUCTS = {
    "Adalimumab 40mg/0.4ml solution for injection pre-filled disposable devices": "Adalimumab 40mg pen",
    "Infliximab 100mg powder for solution for infusion vials": "Infliximab 100mg vial",
    "Etanercept 50mg/1ml solution for injection pre-filled disposable devices": "Etanercept 50mg pen",
}
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "open", "nhs_scmd_3_biologics.csv")
OUT_ORG = os.path.join(os.path.dirname(__file__), "..", "data", "open", "nhs_scmd_3_biologics_by_org.csv")


def fetch(url, path=None):
    req = urllib.request.Request(url, headers={"User-Agent": "espada-agent-data-builder"})
    with urllib.request.urlopen(req, timeout=300) as r:
        if path is None:
            return r.read()
        with open(path, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)


def main():
    resources = json.loads(fetch(PKG))["result"]["resources"]
    urls = {r["name"][-6:]: (r["url"], int(r["size"] or 0)) for r in resources if r["name"].startswith("SCMD_FINAL_")}
    rows, org_rows = [], []
    for ym in MONTHS:
        url, size = urls[ym]
        tmp = os.path.join(tempfile.gettempdir(), f"scmd_{ym}.csv")
        fetch(url, tmp)
        if size and os.path.getsize(tmp) != size:
            sys.exit(f"{ym}: size mismatch, aborting")
        totals = {v: 0.0 for v in PRODUCTS.values()}
        orgs = {v: set() for v in PRODUCTS.values()}
        by_org = {}
        with open(tmp, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = PRODUCTS.get(r["VMP_PRODUCT_NAME"])
                if name:
                    qty = float(r["TOTAL_QUANITY_IN_VMP_UNIT"] or 0)
                    totals[name] += qty
                    orgs[name].add(r["ODS_CODE"])
                    by_org[(r["ODS_CODE"], name)] = by_org.get((r["ODS_CODE"], name), 0.0) + qty
        os.remove(tmp)
        org_rows += [{"year_month": ym, "ods_code": o, "product": n, "quantity": round(q, 2)} for (o, n), q in sorted(by_org.items())]
        for name in PRODUCTS.values():
            rows.append({"year_month": ym, "product": name, "total_quantity": round(totals[name], 2), "organisations": len(orgs[name])})
        print(ym, "done", flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(OUT_ORG, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(org_rows[0]))
        w.writeheader()
        w.writerows(org_rows)
    print("wrote", OUT, len(rows), "rows and", OUT_ORG, len(org_rows), "rows")


if __name__ == "__main__":
    main()
