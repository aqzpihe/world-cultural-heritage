#!/usr/bin/env python3
"""世界遺產簡介 / 票價與參觀資訊資料庫 CLI。

資料存在 heritage.csv（可直接用 Excel 開啟編輯），編輯後會自動產生
descriptions.js 與 tickets.js 給網頁使用。

  python heritage.py init                建立 heritage.csv（依 unesco.js 填入 1162 列）
  python heritage.py set 252 --price "INR 1,100" --official https://tajmahal.gov.in/
  python heritage.py get 252             顯示某 ID
  python heritage.py build               手動把 CSV 重新產生 descriptions.js 與 tickets.js
  python heritage.py check               自我測試（CSV 逗號/引號/換行處理）

欄位：
  id, name_zh, name_en, country_zh, country_en,
  ticket_price, ticket_notes, official_website, unesco_url, ticket_updated_date, ticket_source,
  intro, image, youtube
"""
import csv, json, re, sys, argparse, io
from pathlib import Path

HERE = Path(__file__).parent
CSV_PATH = HERE / "heritage.csv"
UNESCO_JS = HERE / "unesco.js"
DESC_JS = HERE / "descriptions.js"
TICKETS_JS = HERE / "tickets.js"
COLS = [
    "id", "name_zh", "name_en", "country_zh", "country_en",
    "ticket_price", "ticket_notes", "official_website", "unesco_url",
    "ticket_updated_date", "ticket_source",
    "intro", "image", "youtube",
]
URL_SPLIT_RE = re.compile(r"\s*(?:;|；|\||\n)\s*")


def split_urls(val):
    v = (val or "").strip()
    if not v or v == "資料不完整":
        return []
    return [p.strip() for p in URL_SPLIT_RE.split(v) if p.strip()]


def load_unesco():
    s = UNESCO_JS.read_text(encoding="utf-8")
    return json.loads(s[s.index("=") + 1: s.rindex(";")])


def read_rows():
    if not CSV_PATH.exists():
        return {}
    with CSV_PATH.open(encoding="utf-8-sig", newline="") as f:
        return {r["id"]: {c: r.get(c, "") for c in COLS} for r in csv.DictReader(f)}


def write_rows(rows):
    ordered = sorted(rows.values(), key=lambda r: int(r["id"]))
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(ordered)


def build():
    """CSV -> descriptions.js 與 tickets.js（保留既有多語 i18n 欄位）。"""
    existing = {}
    if DESC_JS.exists():
        raw = DESC_JS.read_text(encoding="utf-8").strip()
        if "=" in raw:
            body = raw[raw.index("=") + 1:].rstrip().rstrip(";")
            try:
                existing = {str(k): v for k, v in json.loads(body).items()}
            except Exception:
                existing = {}
    desc = {}
    for k, v in existing.items():
        if isinstance(v, dict) and v.get("i18n"):
            desc[k] = dict(v)

    tickets = {}
    rows = read_rows()
    for rid_int in sorted(int(k) for k in rows.keys()):
        rid = str(rid_int)
        r = rows[rid]

        entry = dict(desc.get(rid, {}))
        if r.get("intro"):   entry["intro"] = r["intro"]
        if r.get("image"):   entry["img"] = r["image"]
        if r.get("youtube"): entry["yt"] = r["youtube"]
        if entry:
            desc[rid] = entry

        tk = {}
        price = (r.get("ticket_price") or "").strip()
        notes = (r.get("ticket_notes") or "").strip()
        if price and price != "資料不完整":
            tk["p"] = price
        if notes and notes != "資料不完整":
            tk["n"] = notes
        srcs = split_urls(r.get("ticket_source"))
        if srcs:
            tk["s"] = srcs
        offs = split_urls(r.get("official_website"))
        if offs:
            tk["o"] = offs
        u_url = (r.get("unesco_url") or "").strip()
        default_u = f"https://whc.unesco.org/en/list/{rid}"
        if u_url and u_url != "資料不完整" and u_url != default_u:
            tk["u"] = u_url
        tickets[rid] = tk

    DESC_JS.write_text("window.DESC = " + json.dumps(desc, ensure_ascii=False, indent=2) + ";\n", encoding="utf-8")
    TICKETS_JS.write_text("window.TICKETS=" + json.dumps(tickets, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"已產生 descriptions.js（{len(desc)} 筆）與 tickets.js（{len(tickets)} 筆）")


def cmd_init(args):
    if CSV_PATH.exists() and not args.force:
        sys.exit("heritage.csv 已存在。加 --force 會覆寫並清空你已填的內容。")
    rows = {str(s["id"]): {
        "id": str(s["id"]),
        "name_zh": s.get("zh", ""), "name_en": s.get("en", ""),
        "country_zh": s.get("cZh", ""), "country_en": s.get("cEn", ""),
        "ticket_price": "資料不完整", "ticket_notes": "資料不完整",
        "official_website": "資料不完整",
        "unesco_url": f"https://whc.unesco.org/en/list/{s['id']}",
        "ticket_updated_date": "資料不完整", "ticket_source": "資料不完整",
        "intro": "", "image": "", "youtube": "",
    } for s in load_unesco()}
    write_rows(rows)
    print(f"已建立 heritage.csv，共 {len(rows)} 列。")
    build()


def cmd_set(args):
    rows = read_rows()
    if not rows:
        sys.exit("找不到 heritage.csv，請先執行：python heritage.py init")
    rid = str(args.id)
    row = rows.get(rid) or {**{c: "" for c in COLS}, "id": rid}
    rows[rid] = row
    for field, val in [("intro", args.intro), ("image", args.image), ("youtube", args.youtube),
                       ("name_zh", args.zh), ("name_en", args.en),
                       ("country_zh", args.cz), ("country_en", args.ce),
                       ("ticket_price", args.price), ("ticket_notes", args.notes),
                       ("official_website", args.official), ("unesco_url", args.unesco),
                       ("ticket_updated_date", args.updated), ("ticket_source", args.source)]:
        if val is not None:
            row[field] = val
    write_rows(rows)
    print(f"已更新 #{rid} {row['name_zh'] or row['name_en']}")
    build()


def cmd_get(args):
    row = read_rows().get(str(args.id))
    if not row:
        sys.exit(f"查無 #{args.id}")
    for c in COLS:
        print(f"  {c:20} {row[c]}")


def cmd_build(args):
    build()


def cmd_check(args):
    nasty = '有逗號, 有"引號" 也有\n換行'
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLS)
    w.writeheader()
    w.writerow({**{c: "" for c in COLS}, "id": "999", "intro": nasty})
    buf.seek(0)
    got = list(csv.DictReader(buf))[0]["intro"]
    assert got == nasty, f"round-trip 失敗: {got!r} != {nasty!r}"
    print("selfcheck OK：CSV 正確處理逗號 / 引號 / 換行")


def main():
    p = argparse.ArgumentParser(description="世界遺產簡介/票價資料庫")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init", help="從 unesco.js 建立 heritage.csv")
    pi.add_argument("--force", action="store_true", help="覆寫既有檔案")
    pi.set_defaults(func=cmd_init)

    ps = sub.add_parser("set", help="依 ID 新增/修改")
    ps.add_argument("id")
    ps.add_argument("--intro"); ps.add_argument("--image"); ps.add_argument("--youtube")
    ps.add_argument("--zh"); ps.add_argument("--en"); ps.add_argument("--cz"); ps.add_argument("--ce")
    ps.add_argument("--price"); ps.add_argument("--notes"); ps.add_argument("--official")
    ps.add_argument("--unesco"); ps.add_argument("--updated"); ps.add_argument("--source")
    ps.set_defaults(func=cmd_set)

    pg = sub.add_parser("get", help="顯示某 ID"); pg.add_argument("id"); pg.set_defaults(func=cmd_get)
    sub.add_parser("build", help="CSV -> descriptions.js & tickets.js").set_defaults(func=cmd_build)
    sub.add_parser("check", help="自我測試").set_defaults(func=cmd_check)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
