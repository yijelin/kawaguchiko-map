#!/usr/bin/env python3
"""從河口湖景點清單.csv 單一資料來源，一鍵同步產生 KML、河口湖地圖預覽.html 與 index.html。

使用方式（在任何有 Python 3 的電腦上，免安裝任何第三方套件）：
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

DEFAULT_REGION_COLORS = {
    "預訂據點（住宿・租車・煙火）": ("#b45309", "ff0953b4", "style-booking"),
    "河口湖周邊": ("#1a73e8", "ffe8731a", "style-kawaguchiko"),
    "西湖・鳴澤區": ("#2e7d32", "ff327d2e", "style-saiko"),
    "富士吉田區": ("#d32f2f", "ff2f2fd3", "style-fujiyoshida"),
    "朝霧高原區": ("#e65100", "ff0051e6", "style-asagiri"),
    "北杜市（遠程）": ("#7b1fa2", "ffa21f7b", "style-hokuto"),
}

FALLBACK_PALETTE = [
    ("#00838f", "ff8f8300"),
    ("#5d4037", "ff37405d"),
    ("#c2185b", "ff5b18c2"),
    ("#455a64", "ff645a45"),
]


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
                    "overlap": overlap,
                }
            )
    return spots


def resolve_region_styles(spots):
    # 依 DEFAULT_REGION_COLORS 固定顯示順序（讓預訂據點排在最上方），其餘自訂區域接在後面
    present = {s["region"] for s in spots}
    styles = {}
    for r, val in DEFAULT_REGION_COLORS.items():
        if r in present:
            styles[r] = val
    fallback_idx = 0
    for s in spots:
        r = s["region"]
        if r in styles:
            continue
        hex_color, kml_color = FALLBACK_PALETTE[fallback_idx % len(FALLBACK_PALETTE)]
        fallback_idx += 1
        styles[r] = (hex_color, kml_color, f"style-custom-{fallback_idx}")
    return styles


def write_kml(spots, region_styles):
    kml = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    doc = ET.SubElement(kml, "Document")
    ET.SubElement(doc, "name").text = "河口湖冬季行程景點地圖（含住宿・租車・煙火）"
    ET.SubElement(doc, "description").text = f"由河口湖景點清單.csv 同步產生的 {len(spots)} 個地點標註（含 1 月下旬冬季適宜度、建議天數與重複取捨說明）。"

    for _, (_, kml_color, style_id) in region_styles.items():
        style = ET.SubElement(doc, "Style", id=style_id)
        icon_style = ET.SubElement(style, "IconStyle")
        ET.SubElement(icon_style, "color").text = kml_color
        ET.SubElement(icon_style, "scale").text = "1.1"
        icon = ET.SubElement(icon_style, "Icon")
        ET.SubElement(icon, "href").text = "http://maps.google.com/mapfiles/kml/pushpin/wht-pushpin.png"

    for s in spots:
        style_id = region_styles[s["region"]][2]
        pm = ET.SubElement(doc, "Placemark")
        ET.SubElement(pm, "name").text = s["name"]
        ET.SubElement(pm, "styleUrl").text = f"#{style_id}"
        desc_parts = [
            f"日文原名：{s['jp']}",
            f"區域：{s['region']}｜分類：{s['category']}",
        ]
        if s["winter"]:
            desc_parts.append(f"1 月冬季適宜度：{s['winter']}")
        if s["dayPlan"]:
            desc_parts.append(f"建議安排：{s['dayPlan']}")
        if s["overlap"]:
            desc_parts.append(f"重複／取捨：{s['overlap']}")
        desc_parts.append(f"備註：{s['note']}")
        desc_parts.append(f"Google Maps：{s['url']}")
        ET.SubElement(pm, "description").text = "\n".join(desc_parts)

        ext = ET.SubElement(pm, "ExtendedData")
        for k, v in [
            ("日文原名", s["jp"]),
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


def update_html(spots, region_styles):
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

    color_map = {r: v[0] for r, v in region_styles.items()}
    color_js = "const REGION_COLORS = " + json.dumps(color_map, ensure_ascii=False, indent=6) + ";"
    spots_js = "const SPOTS = " + json.dumps(spots, ensure_ascii=False, indent=6) + ";"

    html = re.sub(r"const REGION_COLORS = \{[\s\S]*?\};", lambda _: color_js, html, count=1)
    html = re.sub(r"const SPOTS = \[[\s\S]*?\];", lambda _: spots_js, html, count=1)

    PREVIEW_HTML_PATH.write_text(html, encoding="utf-8")
    INDEX_HTML_PATH.write_text(html, encoding="utf-8")


def main():
    spots = load_spots()
    styles = resolve_region_styles(spots)
    write_kml(spots, styles)
    update_html(spots, styles)
    print(f"Synced {len(spots)} spots -> KML, 河口湖地圖預覽.html, index.html")


if __name__ == "__main__":
    main()
