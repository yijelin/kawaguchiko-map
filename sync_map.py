#!/usr/bin/env python3
"""從河口湖景點清單.csv 單一資料來源，一鍵同步產生 KML、河口湖地圖預覽.html 與 index.html。

依「行程天數」自動配色（D1 藍 / D2 橘 / D3 綠 / D1・D3 共用據點 / 未排入灰色），
讓地圖一眼就能看懂各天動線與未排入點位。

使用方式（免安裝第三方套件）：
    python3 sync_map.py
"""

import csv
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "河口湖景點清單.csv"
KML_PATH = ROOT / "河口湖景點地圖.kml"
PREVIEW_HTML_PATH = ROOT / "河口湖地圖預覽.html"
INDEX_HTML_PATH = ROOT / "index.html"

# 依行程天數分類配色：(HTML Hex, KML aabbggrr, KML styleId, 顯示名稱)
DAY_GROUP_STYLES = {
    "D1":       ("#1a73e8", "ffe8731a", "style-d1",       "Day 1（1/23 六）"),
    "D2":       ("#ea580c", "ff0c58ea", "style-d2",       "Day 2（1/24 日）"),
    "D3":       ("#15803d", "ff3d8015", "style-d3",       "Day 3（1/25 一）"),
    "SHARED":   ("#0284c7", "ffc78402", "style-shared",   "D1・D3 共用據點"),
    "UNPLANNED":("#94a3b8", "ffb8a394", "style-unplanned","未排進行程（排除／順路備案）"),
}


def classify_day_group(day_plan: str, winter: str) -> str:
    dp = (day_plan or "").strip()
    w = (winter or "").strip()
    if "建議排除" in dp or "彈性" in dp or "備案" in dp or "冬天不適合" in w or not dp:
        return "UNPLANNED"
    if "D1" in dp and "D3" in dp:
        return "SHARED"
    if "D1" in dp:
        return "D1"
    if "D2" in dp:
        return "D2"
    if "D3" in dp:
        return "D3"
    return "UNPLANNED"


def load_spots():
    spots = []
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            name = (row.get("名稱") or "").strip()
            if not name:
                continue
            jp = (row.get("日文原名") or name).strip()
            region = (row.get("區域") or "其他區域").strip()
            category = (row.get("分類") or "景點").strip()
            lat = float(row["緯度"])
            lng = float(row["經度"])
            note = (row.get("備註") or "").strip()
            url = (row.get("Google Maps 連結") or "").strip()
            winter = (row.get("冬季適宜度") or "").strip()
            day_plan = (row.get("建議安排") or "").strip()
            overlap = (row.get("重複／取捨說明") or "").strip()
            day_group = classify_day_group(day_plan, winter)
            if not url:
                url = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(jp)
            spots.append(
                {
                    "id": idx,
                    "name": name,
                    "jp": jp,
                    "region": region,
                    "category": category,
                    "lat": lat,
                    "lng": lng,
                    "note": note,
                    "url": url,
                    "winter": winter,
                    "dayPlan": day_plan,
                    "dayGroup": day_group,
                    "overlap": overlap,
                }
            )
    return spots


def write_kml(spots):
    kml = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    doc = ET.SubElement(kml, "Document")
    ET.SubElement(doc, "name").text = "河口湖冬季 3 天 2 夜行程地圖（依天數配色）"
    ET.SubElement(doc, "description").text = (
        f"由河口湖景點清單.csv 同步產生的 {len(spots)} 個地點標註"
        "（D1 藍 / D2 橘 / D3 綠 / 未排入灰色）。"
    )

    for _, (_, kml_color, style_id, _) in DAY_GROUP_STYLES.items():
        style = ET.SubElement(doc, "Style", id=style_id)
        icon_style = ET.SubElement(style, "IconStyle")
        ET.SubElement(icon_style, "color").text = kml_color
        ET.SubElement(icon_style, "scale").text = "1.1"
        icon = ET.SubElement(icon_style, "Icon")
        ET.SubElement(icon, "href").text = "http://maps.google.com/mapfiles/kml/pushpin/wht-pushpin.png"

    for s in spots:
        style_id = DAY_GROUP_STYLES[s["dayGroup"]][2]
        pm = ET.SubElement(doc, "Placemark")
        ET.SubElement(pm, "name").text = s["name"]
        ET.SubElement(pm, "styleUrl").text = f"#{style_id}"
        desc_parts = [
            f"日文原名：{s['jp']}",
            f"行程歸屬：{DAY_GROUP_STYLES[s['dayGroup']][3]}｜區域：{s['region']}｜分類：{s['category']}",
        ]
        if s["winter"]:
            desc_parts.append(f"1 月冬季適宜度：{s['winter']}")
        if s["overlap"]:
            desc_parts.append(f"重複／取捨：{s['overlap']}")
        desc_parts.append(f"備註：{s['note']}")
        desc_parts.append(f"Google Maps：{s['url']}")
        ET.SubElement(pm, "description").text = "\n".join(desc_parts)

        ext = ET.SubElement(pm, "ExtendedData")
        for k, v in [
            ("日文原名", s["jp"]),
            ("行程天數", DAY_GROUP_STYLES[s["dayGroup"]][3]),
            ("區域", s["region"]),
            ("分類", s["category"]),
            ("冬季適宜度", s["winter"]),
            ("建議安排", s["dayPlan"]),
            ("重複／取捨說明", s["overlap"]),
            ("備註", s["note"]),
            ("Google Maps 連結", s["url"]),
        ]:
            data = ET.SubElement(ext, "Data", name=k)
            ET.SubElement(data, "value").text = v
        point = ET.SubElement(pm, "Point")
        ET.SubElement(point, "coordinates").text = f"{s['lng']:.6f},{s['lat']:.6f},0"

    ET.indent(kml, space="  ")
    ET.ElementTree(kml).write(KML_PATH, encoding="utf-8", xml_declaration=True)


def update_html(spots):
    html = PREVIEW_HTML_PATH.read_text(encoding="utf-8")
    total = len(spots)
    core = sum(1 for s in spots if s["region"] != "北杜市（遠程）")

    html = re.sub(r"<h1>河口湖[^<]*（\d+ 點）</h1>", f"<h1>河口湖冬季行程地圖（{total} 點）</h1>", html)
    html = re.sub(
        r'(<button id="btn-core"[^>]*>)[^<]+(</button>)',
        rf"\g<1>河口湖＆朝霧（{core} 點）\g<2>",
        html,
    )
    html = re.sub(
        r'(<button id="btn-all"[^>]*>)[^<]+(</button>)',
        rf"\g<1>全部含海蒂村（{total} 點）\g<2>",
        html,
    )

    day_meta = {
        k: {"color": v[0], "label": v[3]}
        for k, v in DAY_GROUP_STYLES.items()
    }
    meta_js = "const DAY_META = " + json.dumps(day_meta, ensure_ascii=False, indent=6) + ";"
    spots_js = "const SPOTS = " + json.dumps(spots, ensure_ascii=False, indent=6) + ";"

    html = re.sub(r"const DAY_META = \{[\s\S]*?\};", lambda _: meta_js, html, count=1)
    html = re.sub(r"const SPOTS = \[[\s\S]*?\];", lambda _: spots_js, html, count=1)

    PREVIEW_HTML_PATH.write_text(html, encoding="utf-8")
    INDEX_HTML_PATH.write_text(html, encoding="utf-8")


def main():
    spots = load_spots()
    write_kml(spots)
    update_html(spots)
    print(f"Synced {len(spots)} spots (day-colored) -> KML, 河口湖地圖預覽.html, index.html")


if __name__ == "__main__":
    main()
