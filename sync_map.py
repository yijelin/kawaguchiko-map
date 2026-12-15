#!/usr/bin/env python3
"""從各行程階段的 CSV 單一資料來源，一鍵同步產生各段 KML、河口湖地圖預覽.html 與 index.html。

支援多行程階段切換（目前包含：東京前 3 天、河口湖 3 天 2 夜，未來可輕鬆擴充松本／栂池等階段），
依「行程天數」自動配色（D1 藍 / D2 橘 / D3 綠 / 共用據點 / 備用灰色），
並將「餐廳／甜點」以獨立白底彩框圖釘區隔，避免與景點混淆。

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
PREVIEW_HTML_PATH = ROOT / "河口湖地圖預覽.html"
INDEX_HTML_PATH = ROOT / "index.html"

# 統一的各天配色（HTML Hex, KML aabbggrr, KML styleId）
BASE_COLORS = {
    "D1":        ("#1a73e8", "ffe8731a", "style-d1"),
    "D2":        ("#ea580c", "ff0c58ea", "style-d2"),
    "D3":        ("#15803d", "ff3d8015", "style-d3"),
    "D4":        ("#7c3aed", "ffed3a7c", "style-d4"),
    "SHARED":    ("#0284c7", "ffc78402", "style-shared"),
    "UNPLANNED": ("#94a3b8", "ffb8a394", "style-unplanned"),
}

# 多階段行程設定（未來新增松本／栂池等行程只需在此擴充一個項目與對應 CSV）
LEG_CONFIGS = [
    {
        "id": "tokyo",
        "tabLabel": "🗼 東京 (1/20–22)",
        "title": "東京前 3 天行程地圖",
        "subtitle": "依天數配色：🔵 D1 新宿/東京站 ｜ 🟠 D2 江之島/鎌倉 ｜ 🟢 D3 淺草/台場 ｜ ⚪ 備用 ｜ 🍽️ 餐廳",
        "csv": "東京景點清單.csv",
        "kml": "東京景點地圖.kml",
        "remoteRegion": "成田機場（遠程）",
        "coreBtnPrefix": "市區＆江之島",
        "allBtnPrefix": "全部含成田機場",
        "routeBtnLabel": "🚆 動線",
        "itinTabLabel": "📅 東京 3 天行程",
        "dayLabels": {
            "D1": "Day 1（1/20 三）",
            "D2": "Day 2（1/21 四）",
            "D3": "Day 3（1/22 五）",
            "SHARED": "D1–D3 住宿據點",
            "UNPLANNED": "備用景點／餐廳（最右欄備案）",
        },
        "dayFilters": [
            {"mode": "all", "label": "全部"},
            {"mode": "D1", "label": "D1 (1/20)", "dot": "#1a73e8"},
            {"mode": "D2", "label": "D2 (1/21)", "dot": "#ea580c"},
            {"mode": "D3", "label": "D3 (1/22)", "dot": "#15803d"},
            {"mode": "food_only", "label": "🍽️ 只看餐廳"},
        ],
        "legendRows": [
            {"dotStyle": "background:#1a73e8;", "strong": "Day 1（1/20 三）", "text": "成田・新宿・東京車站夜景"},
            {"dotStyle": "background:#ea580c;", "strong": "Day 2（1/21 四）", "text": "江之島・鎌倉長谷寺・大佛"},
            {"dotStyle": "background:#15803d;", "strong": "Day 3（1/22 五）", "text": "明治神宮・淺草・水上巴士・台場"},
            {"dotClass": "sq", "dotStyle": "background:linear-gradient(135deg,#1a73e8 50%,#15803d 50%);", "strong": "住宿據點", "text": "NY Hotel 1 Shinjuku"},
            {"dotClass": "dashed", "dotStyle": "background:#94a3b8;", "strong": "", "text": "備用景點（增上寺・鐵塔・皇居）", "muted": True},
            {"dotClass": "food", "dotStyle": "background:#ffffff;border:2px solid #ea580c;", "strong": "🍽️ / 🍡 餐廳甜點", "text": "白底彩框（框色＝該日）"},
        ],
        "routes": [
            {
                "day": "D1", "fromName": "成田國際機場 第2航廈", "toName": "NY Hotel 1 Shinjuku（新宿住宿）",
                "label": "🚆 Skyliner/N'EX", "time": "電車約 75–90 分鐘", "distance": "約 75 公里",
                "detail": "【Day 1】14:00 搭 Skyliner 或 N'EX 前往新宿住宿放行李（新宿三丁目 E1 出口最近）。",
                "color": "#1a73e8", "mode": "transit",
            },
            {
                "day": "D1", "fromName": "NY Hotel 1 Shinjuku（新宿住宿）", "toName": "花園神社",
                "label": "🚶 步行 4分", "time": "步行約 4 分鐘", "distance": "約 0.3 公里",
                "detail": "【Day 1】從民宿步行 4 分鐘即達花園神社（新宿三丁目 E2 出口旁）。",
                "color": "#1a73e8", "mode": "walking",
            },
            {
                "day": "D1", "fromName": "NY Hotel 1 Shinjuku（新宿住宿）", "toName": "東京車站・丸之內冬季燈飾",
                "label": "🚆 丸之內線 18分", "time": "地鐵約 18 分鐘", "distance": "約 7 公里",
                "detail": "【Day 1】17:00 前往東京車站晚餐，18:30–19:30 逛 KITTE／新丸之內大廈看車站夜景＋行幸通冬季點燈。",
                "color": "#1a73e8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "NY Hotel 1 Shinjuku（新宿住宿）", "toName": "增上寺",
                "label": "🚆 大江戶線 25分", "time": "大江戶線約 25 分鐘", "distance": "約 6.5 公里",
                "detail": "【Day 1 備選】新宿西口搭都營大江戶線至大門站步行 5 分→增上寺＋芝公園＋東京鐵塔。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "增上寺", "toName": "東京車站・丸之內冬季燈飾",
                "label": "🚗/🚆 12-15分", "time": "計程車／JR 約 12–15 分鐘", "distance": "約 3.5 公里",
                "detail": "【備選比較】增上寺距東京車站約 3.5 公里，若想從東京車站轉往港區夜景也很近。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "增上寺", "toName": "東京鐵塔（FootTown 2F 餐廳）",
                "label": "🚶 步行 7分", "time": "步行約 7 分鐘", "distance": "約 0.5 公里",
                "detail": "【備選串聯】增上寺穿過芝公園步行約 7 分即達東京鐵塔。",
                "color": "#94a3b8", "mode": "walking",
            },
            {
                "day": "UNPLANNED", "fromName": "芝公園", "toName": "東京鐵塔（FootTown 2F 餐廳）",
                "label": "🚶 步行 5分", "time": "步行約 5 分鐘", "distance": "約 0.4 公里",
                "detail": "【備選串聯】芝公園就在東京鐵塔旁，步行約 5 分鐘。",
                "color": "#94a3b8", "mode": "walking",
            },
            {
                "day": "UNPLANNED", "fromName": "芝公園", "toName": "NY Hotel 1 Shinjuku（新宿住宿）",
                "label": "🚆 地鐵 25分", "time": "地鐵約 25 分鐘", "distance": "約 6.5 公里",
                "detail": "【備選交通】芝公園／大門站搭都營大江戶線直回新宿西口。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "東京鐵塔（FootTown 2F 餐廳）", "toName": "NY Hotel 1 Shinjuku（新宿住宿）",
                "label": "🚆 大江戶線 25分", "time": "大江戶線約 25 分鐘", "distance": "約 6.5 公里",
                "detail": "【備選交通】赤羽橋站搭都營大江戶線可直回新宿／東新宿方向。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "東京鐵塔（FootTown 2F 餐廳）", "toName": "野田岩 麻布飯倉本店",
                "label": "🚶 步行 7分", "time": "步行約 7 分鐘", "distance": "約 0.5 公里",
                "detail": "【備選晚餐】東京鐵塔步行約 7 分鐘可達野田岩鰻魚飯本店。",
                "color": "#94a3b8", "mode": "walking",
            },
            {
                "day": "UNPLANNED", "fromName": "皇居（D3 上午備案）", "toName": "NY Hotel 1 Shinjuku（新宿住宿）",
                "label": "🚆 丸之內線 18分", "time": "丸之內線約 18 分鐘", "distance": "約 6.0 公里",
                "detail": "【D3 備案】新宿三丁目搭丸之內線至東京／大手町站步行即達皇居。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "皇居（D3 上午備案）", "toName": "東京車站・丸之內冬季燈飾",
                "label": "🚶 步行 10分", "time": "步行約 10 分鐘", "distance": "約 1.1 公里",
                "detail": "【D3 備案】皇居與東京車站丸之內側步行約 10 分鐘。",
                "color": "#94a3b8", "mode": "walking",
            },
            {
                "day": "UNPLANNED", "fromName": "皇居（D3 上午備案）", "toName": "淺草寺（雷門・仲見世通・本堂・五重塔）＆淺草神社",
                "label": "🚆 地鐵 22分", "time": "地鐵約 22 分鐘", "distance": "約 6.5 公里",
                "detail": "【D3 備案】皇居逛完可從日本橋／神田轉銀座線或都營淺草線直達淺草。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "D2", "fromName": "NY Hotel 1 Shinjuku（新宿住宿）", "toName": "江之島弁天橋＆仲見世商店街",
                "label": "🚆 JR+單軌 75分", "time": "約 75 分鐘（JR 50分＋單軌 14分）", "distance": "約 55 公里",
                "detail": "【Day 2】新宿搭 JR 湘南新宿線（08:24 或 08:41）至大船站（¥918），轉湘南懸吊式單軌電車至江之島。",
                "color": "#ea580c", "mode": "transit",
            },
            {
                "day": "D2", "fromName": "江之島弁天橋＆仲見世商店街", "toName": "江島神社（邊津宮・中津宮・奧津宮）＆手扶梯",
                "label": "🚶 步行 6分", "time": "步行約 6 分鐘", "distance": "約 0.4 公里",
                "detail": "【Day 2】過弁天橋沿仲見世商店街步行約 6 分即達江島神社與 Escar 手扶梯入口。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D2", "fromName": "江島神社（邊津宮・中津宮・奧津宮）＆手扶梯", "toName": "江之島 Sea Candle 展望燈塔＆龍戀之鐘",
                "label": "🚶 手扶梯 6分", "time": "搭手扶梯＋步行約 6 分鐘", "distance": "約 0.35 公里",
                "detail": "【Day 2】搭 Escar 手扶梯輕鬆上山頂科金花園與 Sea Candle 燈塔。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D2", "fromName": "江之島 Sea Candle 展望燈塔＆龍戀之鐘", "toName": "江之島岩屋洞窟＆稚兒之淵",
                "label": "🚶 步行 10分", "time": "步行約 10 分鐘", "distance": "約 0.65 公里",
                "detail": "【Day 2】沿山頂步道經奧津宮、龍戀之鐘下階梯至稚兒之淵與岩屋洞窟。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D2", "fromName": "江之島弁天橋＆仲見世商店街", "toName": "鎌倉高校前站（江之電）",
                "label": "🚆 江之電 5分", "time": "江之電約 5 分鐘", "distance": "約 2 公里",
                "detail": "【Day 2】午餐後搭江之電沿海岸線前往鎌倉高校前站。",
                "color": "#ea580c", "mode": "transit",
            },
            {
                "day": "D2", "fromName": "鎌倉高校前站（江之電）", "toName": "長谷寺",
                "label": "🚆 江之電 10分", "time": "江之電約 10 分鐘（長谷站步行 5 分）", "distance": "約 3.5 公里",
                "detail": "【Day 2】14:00 抵達長谷站步行赴長谷寺（參觀約 1 小時）。",
                "color": "#ea580c", "mode": "transit",
            },
            {
                "day": "D2", "fromName": "長谷寺", "toName": "高德院（鎌倉大佛）",
                "label": "🚶 步行 8分", "time": "步行約 8 分鐘", "distance": "約 0.6 公里",
                "detail": "【Day 2】15:30 參觀鎌倉大佛（約 30 分），隨後赴鎌倉站搭 16:29 JR 返回新宿。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D3", "fromName": "NY Hotel 1 Shinjuku（新宿住宿）", "toName": "明治神宮",
                "label": "🚆 副都心線 10分", "time": "地鐵約 10 分鐘", "distance": "約 2.8 公里",
                "detail": "【Day 3】09:00 出發，新宿三丁目搭東京 Metro 副都心線直達明治神宮前〈原宿〉站。",
                "color": "#15803d", "mode": "transit",
            },
            {
                "day": "D3", "fromName": "明治神宮", "toName": "淺草寺（雷門・仲見世通・本堂・五重塔）＆淺草神社",
                "label": "🚆 JR+銀座線 35分", "time": "電車約 30–35 分鐘", "distance": "約 11 公里",
                "detail": "【Day 3】10:30 原宿搭 JR 山手線轉神田→東京 Metro 銀座線直達淺草站，11:30 淺草午餐。",
                "color": "#15803d", "mode": "transit",
            },
            {
                "day": "D3", "fromName": "淺草寺（雷門・仲見世通・本堂・五重塔）＆淺草神社", "toName": "隅田公園＆吾妻橋水上巴士乘船處",
                "label": "🚶 步行 7分", "time": "步行約 7 分鐘", "distance": "約 0.55 公里",
                "detail": "【Day 3】逛完淺草寺步行 7 分鐘至吾妻橋碼頭，準備搭 14:10 水上巴士。",
                "color": "#15803d", "mode": "walking",
            },
            {
                "day": "D3", "fromName": "隅田公園＆吾妻橋水上巴士乘船處", "toName": "東京晴空塔",
                "label": "🚶 步行 15分", "time": "步行約 15 分鐘（跨吾妻橋）", "distance": "約 1.1 公里",
                "detail": "【Day 3】隔隅田川相望，在隅田公園即可遠拍晴空塔；步行過去約 15 分鐘。",
                "color": "#15803d", "mode": "walking",
            },
            {
                "day": "D3", "fromName": "隅田公園＆吾妻橋水上巴士乘船處", "toName": "台場海濱公園・彩虹大橋＆自由女神像",
                "label": "🚢 水上巴士 50分", "time": "搭船約 50–60 分鐘", "distance": "約 10 公里",
                "detail": "【Day 3】14:10 吾妻橋搭水上巴士沿隅田川直航台場海濱公園，15:10 抵達台場。",
                "color": "#15803d", "mode": "transit",
            },
            {
                "day": "D3", "fromName": "台場海濱公園・彩虹大橋＆自由女神像", "toName": "AQUA CiTY 台場",
                "label": "🚶 步行 4分", "time": "步行約 4 分鐘", "distance": "約 0.3 公里",
                "detail": "【Day 3】海濱公園拍完自由女神與彩虹大橋，步行 4 分即進 AQUA CiTY 逛街用餐。",
                "color": "#15803d", "mode": "walking",
            },
            {
                "day": "D3", "fromName": "AQUA CiTY 台場", "toName": "DiverCity Tokyo Plaza（獨角獸鋼彈＆哆啦A夢未來百貨）",
                "label": "🚶 步行 7分", "time": "步行約 7 分鐘", "distance": "約 0.55 公里",
                "detail": "【Day 3】沿天橋步行約 7 分鐘可達 DiverCity 看獨角獸鋼彈與哆啦A夢未來百貨。",
                "color": "#15803d", "mode": "walking",
            },
            {
                "day": "D3", "fromName": "AQUA CiTY 台場", "toName": "NY Hotel 1 Shinjuku（新宿住宿）",
                "label": "🚆 回新宿 30-45分", "time": "臨海線直通約 30 分／百合海鷗轉車約 45 分", "distance": "約 13 公里",
                "detail": "【Day 3】19:00 回程：可搭百合海鷗號轉銀座線＋丸之內線直達新宿三丁目，或走至東京 Teleport 站搭臨海線直通 JR 埼京線至新宿。",
                "color": "#15803d", "mode": "transit",
            },
        ],
    },
    {
        "id": "kawaguchiko",
        "tabLabel": "🗻 河口湖 (1/23–25)",
        "title": "河口湖冬季行程地圖",
        "subtitle": "依天數配色：🔵 Day 1 ｜ 🟠 Day 2 ｜ 🟢 Day 3 ｜ ⚪ 未排進行程",
        "csv": "河口湖景點清單.csv",
        "kml": "河口湖景點地圖.kml",
        "remoteRegion": "新宿（遠程）",
        "coreBtnPrefix": "河口湖＆朝霧",
        "allBtnPrefix": "全部含海蒂村",
        "routeBtnLabel": "🚗 車程",
        "itinTabLabel": "📅 河口湖 3 天行程",
        "dayLabels": {
            "D1": "Day 1（1/23 六）",
            "D2": "Day 2（1/24 日）",
            "D3": "Day 3（1/25 一）",
            "SHARED": "D1・D3 共用據點",
            "UNPLANNED": "未排進行程（排除／順路備案）",
        },
        "dayFilters": [
            {"mode": "all", "label": "全部"},
            {"mode": "D1", "label": "D1 (1/23)", "dot": "#1a73e8"},
            {"mode": "D2", "label": "D2 (1/24)", "dot": "#ea580c"},
            {"mode": "D3", "label": "D3 (1/25)", "dot": "#15803d"},
            {"mode": "food_only", "label": "🍽️ 只看餐廳"},
        ],
        "legendRows": [
            {"dotStyle": "background:#1a73e8;", "strong": "Day 1（1/23 六）", "text": "湖畔・美術館・冬花火"},
            {"dotStyle": "background:#ea580c;", "strong": "Day 2（1/24 日）", "text": "朝霧採草莓・風穴・西湖"},
            {"dotStyle": "background:#15803d;", "strong": "Day 3（1/25 一）", "text": "富士吉田順光・還車"},
            {"dotClass": "sq", "dotStyle": "background:linear-gradient(135deg,#1a73e8 50%,#15803d 50%);", "strong": "D1・D3 共用", "text": "河口湖站／租還車"},
            {"dotClass": "dashed", "dotStyle": "background:#94a3b8;", "strong": "", "text": "未排進行程（排除／順路備案）", "muted": True},
            {"dotClass": "food", "dotStyle": "background:#ffffff;border:2px solid #1a73e8;", "strong": "🍽️ D1 晚餐選項", "text": "白底藍框（內用／外帶）"},
        ],
        "routes": [
            {"day": "D1", "fromName": "JR 新宿站（富士回遊 3 號起點）", "to": 3, "label": "🚆 富士回遊3 1h58m", "labelRatio": 0.86, "time": "07:30 → 09:28（1 小時 58 分）", "distance": "約 110 公里", "detail": "【Day 1 1/23 去程交通】06:55 從新宿 NY Hotel 搭計程車 5 分至 JR 新宿站南口，搭 07:30 富士回遊 3 號（FUJI EXCURSION 3）09:28 直達河口湖站！⚠ 訂票提醒：12/23（三）台灣時間 09:00 準時搶票（全車指定席僅 3 節車廂）。", "color": "#1a73e8", "mode": "transit"},
            {"day": "D1", "from": 17, "to": 4, "label": "8-10分", "time": "約 8–10 分鐘", "distance": "約 4.5 公里", "detail": "【Day 1】14:00 ニッポンレンタカー取車後沿湖岸往北至河口湖音樂與森林美術館。", "color": "#1a73e8", "mode": "driving"},
            {"day": "D1", "from": 4, "to": 18, "label": "6-8分", "time": "約 6–8 分鐘", "distance": "約 3.2 公里", "detail": "【Day 1】16:45 離開美術館前往富士晴 House B棟入住（旁有大超市補給）。", "color": "#1a73e8", "mode": "driving"},
            {"day": "D1", "from": 18, "to": 19, "label": "5分", "time": "約 5 分鐘（步行約 15 分）", "distance": "約 1.8 公里", "detail": "【Day 1】20:00–20:20 冬季花火主會場（建議 19:30 出發）。", "color": "#1a73e8", "mode": "driving"},
            {"day": "D2", "from": 18, "to": 13, "label": "35-40分", "time": "約 35–40 分鐘", "distance": "約 26 公里", "detail": "【Day 2】08:20 富士晴 House 退房南下國道 139 號往道の駅 朝霧高原（09:00–09:20 只停 20 分）。", "color": "#ea580c", "mode": "driving"},
            {"day": "D2", "from": 13, "to": 15, "label": "10-15分", "time": "約 10–15 分鐘", "distance": "約 7.5 公里", "detail": "【Day 2】09:20 離開道之驛，09:35 抵達富士牛奶樂園商店報到結帳（10:00 第一場採草莓）。", "color": "#ea580c", "mode": "driving"},
            {"day": "D2", "from": 15, "to": 9, "label": "45分", "time": "約 45 分鐘", "distance": "約 22 公里", "detail": "【Day 2】12:50 前離開牧場北返富岳風穴（13:35–14:15 參觀冰柱，洞內約 3°C）。", "color": "#ea580c", "mode": "driving"},
            {"day": "D2", "from": 9, "to": 7, "label": "5-6分", "time": "約 5–6 分鐘", "distance": "約 3.5 公里", "detail": "【Day 2】14:15 離開富岳風穴往西湖療癒之里根場（14:25–15:45 參觀，最後入場 16:00）。", "color": "#ea580c", "mode": "driving"},
            {"day": "D2", "from": 7, "to": 20, "label": "30分", "time": "約 30 分鐘", "distance": "約 15 公里", "detail": "【Day 2】15:45 離開西湖根場，約 16:15 抵達ホテル美富士園入住泡湯。", "color": "#ea580c", "mode": "driving"},
            {"day": "UNPLANNED", "from": 15, "to": 14, "label": "3分", "time": "車程約 3 分鐘", "distance": "約 1.5 公里", "detail": "【備案距離參考】まかいの牧場距富士牛奶樂園僅 3 分鐘，性質重複僅當備案。", "color": "#94a3b8", "mode": "driving"},
            {"day": "D3", "from": 20, "to": 11, "label": "10分", "time": "約 10 分鐘", "distance": "約 4.8 公里", "detail": "【Day 3】08:45 從美富士園出發往東前往新倉山淺間公園（週一上午順光）。", "color": "#15803d", "mode": "driving"},
            {"day": "D3", "from": 11, "to": 12, "label": "8-10分", "time": "約 8–10 分鐘", "distance": "約 3.5 公里", "detail": "【Day 3】富士吉田市內往南順遊北口本宮冨士淺間神社。", "color": "#15803d", "mode": "driving"},
            {"day": "D3", "from": 12, "to": 5, "label": "10分", "time": "約 10 分鐘", "distance": "約 3.8 公里", "detail": "【Day 3】回河口湖方向順遊富士山世界遺產中心（山梨館），再往北 5 分即回車站還車。", "color": "#15803d", "mode": "driving"},
            {"day": "UNPLANNED", "from": 3, "to": 16, "label": "45-60分", "time": "高速約 45–60 分鐘（一般道約 1.5 小時）", "distance": "約 60 公里", "detail": "【未排入】海蒂村位於北杜市，單程需 1 小時且 1 月非花季，不建議在還車前來回拉車。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 13, "to": 16, "label": "55-65分", "time": "約 55–65 分鐘", "distance": "約 48 公里", "detail": "【備用距離參考】若從朝霧高原北上北杜市海蒂村約需 1 小時。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 6, "to": 19, "label": "3分", "time": "車程約 3 分鐘", "distance": "約 1.2 公里", "detail": "【備用距離參考】八木崎公園與冬花火主會場大池公園僅隔 3 分鐘車程。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 6, "to": 18, "label": "3-4分", "time": "車程約 3–4 分鐘", "distance": "約 1.3 公里", "detail": "【備用距離參考】距第 1 晚住宿富士晴 House 約 3–4 分鐘車程。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 6, "to": 4, "label": "6分", "time": "車程約 6 分鐘", "distance": "約 2.6 公里", "detail": "【備用距離參考】距河口湖音樂與森林美術館約 6 分鐘車程。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 8, "to": 9, "label": "3分", "time": "車程約 3 分鐘", "distance": "約 1.1 公里", "detail": "【備用距離參考】鳴澤冰穴與富岳風穴僅隔 3 分鐘車程（本行程改走較平緩的風穴）。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 8, "to": 7, "label": "7分", "time": "車程約 7 分鐘", "distance": "約 4.2 公里", "detail": "【備用距離參考】距西湖療癒之里根場約 7 分鐘車程。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 8, "to": 10, "label": "4分", "time": "車程約 4 分鐘", "distance": "約 2.5 公里", "detail": "【備用距離參考】距鳴澤道之驛約 4 分鐘車程。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 10, "to": 9, "label": "5分", "time": "車程約 5 分鐘", "distance": "約 3.3 公里", "detail": "【順路補給參考】富岳風穴往東 5 分鐘可達鳴澤道之驛。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 10, "to": 13, "label": "15分", "time": "車程約 15 分鐘", "distance": "約 12 公里", "detail": "【順路補給參考】從朝霧高原道之驛返程約 15 分鐘經鳴澤道之驛。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 10, "to": 20, "label": "15分", "time": "車程約 15 分鐘", "distance": "約 9.5 公里", "detail": "【順路補給參考】從鳴澤道之驛開回美富士園約 15 分鐘。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 21, "to": 12, "label": "10-12分", "time": "車程約 10–12 分鐘", "distance": "約 5.0 公里", "detail": "【D3 預備順遊】從北口本宮冨士淺間神社往東開約 10–12 分即達忍野八海。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 21, "to": 11, "label": "15分", "time": "車程約 15 分鐘", "distance": "約 7.5 公里", "detail": "【D3 預備順遊】距新倉山淺間公園約 15 分鐘車程。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 21, "to": 5, "label": "15-18分", "time": "車程約 15–18 分鐘", "distance": "約 8.5 公里", "detail": "【D3 預備順遊】忍野八海開往富士山世界遺產中心約 15–18 分鐘。", "color": "#94a3b8", "mode": "driving"},
            {"day": "UNPLANNED", "from": 21, "to": 17, "label": "18-20分", "time": "車程約 18–20 分鐘", "distance": "約 9.0 公里", "detail": "【還車時間提醒】忍野八海開回河口湖站前還車處約 18–20 分鐘，建議最晚 13:20 出發。", "color": "#94a3b8", "mode": "driving"},
        ],
    },
    {
        "id": "nagano_ski",
        "tabLabel": "🎿 松本・栂池 (1/25–28)",
        "title": "清里・松本・栂池滑雪行程地圖",
        "subtitle": "🔵 D1 清里→松本 ｜ 🟠 D2 松本/安曇野→栂池 ｜ 🟢 D3 滑雪Day1 ｜ 🟣 D4 滑雪→長野還車",
        "csv": "松本栂池景點清單.csv",
        "kml": "松本栂池景點地圖.kml",
        "remoteRegion": "",
        "coreBtnPrefix": "全程",
        "allBtnPrefix": "全程",
        "routeBtnLabel": "🚗 車程",
        "itinTabLabel": "📅 松本・栂池 4 天行程",
        "dayLabels": {
            "D1": "Day 1（1/25 一）清里→松本",
            "D2": "Day 2（1/26 二）松本・安曇野→栂池",
            "D3": "Day 3（1/27 三）栂池滑雪 Day 1",
            "D4": "Day 4（1/28 四）滑雪→長野還車",
            "UNPLANNED": "未排進行程（順路備案）",
        },
        "dayFilters": [
            {"mode": "all", "label": "全部"},
            {"mode": "D1", "label": "D1 (1/25)", "dot": "#1a73e8"},
            {"mode": "D2", "label": "D2 (1/26)", "dot": "#ea580c"},
            {"mode": "D3", "label": "D3 (1/27)", "dot": "#15803d"},
            {"mode": "D4", "label": "D4 (1/28)", "dot": "#7c3aed"},
            {"mode": "food_only", "label": "🍽️ 只看餐廳"},
        ],
        "legendRows": [
            {"dotStyle": "background:#1a73e8;", "strong": "Day 1（1/25 一）", "text": "清里 ROCK・萌木の村→松本"},
            {"dotStyle": "background:#ea580c;", "strong": "Day 2（1/26 二）", "text": "松本城・安曇野採買→栂池"},
            {"dotStyle": "background:#15803d;", "strong": "Day 3（1/27 三）", "text": "栂池高原滑雪 Day 1（6hr 課）"},
            {"dotStyle": "background:#7c3aed;", "strong": "Day 4（1/28 四）", "text": "初雪 3hr→長野 20:00 還車"},
            {"dotClass": "dashed", "dotStyle": "background:#94a3b8;", "strong": "", "text": "備案（海蒂村・休息站・安曇野蕎麥麵體驗）", "muted": True},
            {"dotClass": "food", "dotStyle": "background:#ffffff;border:2px solid #ea580c;", "strong": "🍽️ 午餐選項", "text": "松本市區午餐"},
        ],
        "routes": [
            {
                "day": "D1", "fromName": "萌木の村", "toName": "清泉寮",
                "label": "5分", "time": "車程約 5 分鐘", "distance": "約 2.5 公里",
                "detail": "【Day 1】萌木の村吃完 ROCK 午餐後往北 5 分鐘即達清泉寮吃霜淇淋看雪山。",
                "color": "#1a73e8", "mode": "driving",
            },
            {
                "day": "D1", "fromName": "清泉寮", "toName": "松本里士滿飯店（1/25 住宿）",
                "label": "直達 75-85分", "labelRatio": 0.45, "time": "高速直達約 75–85 分鐘", "distance": "約 80 公里",
                "detail": "【Day 1 直達方案】自清泉寮經中央道／長野道直達松本里士滿飯店（預約 18:00 報到）。",
                "color": "#1a73e8", "mode": "driving",
            },
            {
                "day": "D1", "fromName": "清泉寮", "toName": "Montbell 諏訪店（諏訪ステーションパーク）",
                "label": "35-40分", "time": "車程約 35–40 分鐘", "distance": "約 37 公里",
                "detail": "【Day 1 順停 Montbell 諏訪店】從清泉寮往諏訪 IC 旁諏訪ステーションパーク約 35–40 分鐘（10:00–20:00）。",
                "color": "#0284c7", "mode": "driving",
            },
            {
                "day": "D1", "fromName": "Montbell 諏訪店（諏訪ステーションパーク）", "toName": "松本里士滿飯店（1/25 住宿）",
                "label": "40-45分", "time": "高速約 40–45 分鐘", "distance": "約 39 公里",
                "detail": "【Day 1 諏訪→松本】從諏訪 IC 上中央道／長野道往松本里士滿飯店約 40–45 分鐘（幾乎不繞路！）。",
                "color": "#0284c7", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "海蒂村（Heidi's Village）", "toName": "萌木の村",
                "label": "25分", "time": "車程約 25 分鐘", "distance": "約 18 公里",
                "detail": "【D1 順路備案】海蒂村在河口湖往清里順路上，距萌木の村約 25 分鐘車程。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "D2", "fromName": "松本城", "toName": "ムラサキスポーツ（AEON Mall 松本店）",
                "label": "5-8分", "time": "車程約 5–8 分（步行 15 分）", "distance": "約 1.5 公里",
                "detail": "【Day 2】上午逛完松本城／繩手通／美術館，順遊 AEON Mall 採買滑雪護具。",
                "color": "#ea580c", "mode": "driving",
            },
            {
                "day": "D2", "fromName": "ムラサキスポーツ（AEON Mall 松本店）", "toName": "Montbell 安曇野店",
                "label": "20分", "time": "車程約 20 分鐘", "distance": "約 12 公里",
                "detail": "【Day 2】離開松本市區往北開 20 分順路逛 Montbell 安曇野店（11:00–20:00）。",
                "color": "#ea580c", "mode": "driving",
            },
            {
                "day": "D2", "fromName": "Montbell 安曇野店", "toName": "松ノ木亭（栂池 D2–D3 連住）",
                "label": "75-90分", "time": "冬季雪地車程約 75–90 分鐘", "distance": "約 62 公里",
                "detail": "【Day 2】沿國道 147／148 號北上白馬・栂池高原，建議 14:00 後先去 Woody 領雪具再入住松ノ木亭（21:00 後須聯絡）。",
                "color": "#ea580c", "mode": "driving",
            },
            {
                "day": "D4", "fromName": "栂池高原滑雪場（D4 初雪 3hr＋自由滑）", "toName": "ニッポンレンタカー 長野駅東口（還車處）",
                "label": "70-80分", "time": "冬季車程約 70–80 分鐘", "distance": "約 52 公里",
                "detail": "【Day 4】1/28 下午滑完還完雪具，經白馬長野收費道路往長野站東口，最晚 20:00 前加滿油還車！",
                "color": "#7c3aed", "mode": "driving",
            },
            {
                "day": "D4", "fromName": "ニッポンレンタカー 長野駅東口（還車處）", "toName": "東橫INN 長野站東口（1/28 住宿）",
                "label": "🚶 步行 5分", "time": "步行約 5 分鐘", "distance": "約 0.4 公里",
                "detail": "【Day 4】於ニッポンレンタカー長野駅東口還車後，往南經長野駅東口公園步行約 5 分即達東橫INN。",
                "color": "#7c3aed", "mode": "walking",
            },
            {
                "day": "UNPLANNED", "fromName": "道の駅 安曇野松川（寄って停まつかわ）", "toName": "Montbell 安曇野店",
                "label": "20分", "time": "車程約 20 分鐘", "distance": "約 16 公里",
                "detail": "【D2 中段休息參考】從 Montbell 安曇野店北上約 20 分抵達道の駅 安曇野松川（距松本市區約 35–40 分）。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "道の駅 安曇野松川（寄って停まつかわ）", "toName": "松ノ木亭（栂池 D2–D3 連住）",
                "label": "55-65分", "time": "雪地車程約 55–65 分鐘", "distance": "約 46 公里",
                "detail": "【D2 中段休息參考】從道の駅 安曇野松川續行北上至栂池松ノ木亭約 55–65 分鐘。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "道の駅 白馬", "toName": "道の駅 安曇野松川（寄って停まつかわ）",
                "label": "35-40分", "time": "車程約 35–40 分鐘", "distance": "約 30 公里",
                "detail": "【D2 休息站間距】從道の駅 安曇野松川往北開約 35–40 分即達道の駅 白馬。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "道の駅 白馬", "toName": "松ノ木亭（栂池 D2–D3 連住）",
                "label": "18-22分", "time": "雪地車程約 18–22 分鐘", "distance": "約 15 公里",
                "detail": "【D2 後段休息參考】道の駅 白馬距栂池高原松ノ木亭僅剩約 18–22 分鐘車程。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "Vif穂高 ふれあい体験館（こねこねハウス・蕎麥麵體驗）", "toName": "松本城",
                "label": "30-35分", "time": "車程約 30–35 分鐘", "distance": "約 21 公里",
                "detail": "【D2 蕎麥麵參考】從松本城往北開約 30–35 分即達 Vif穂高（1/26 週二有開，冬季僅電話預約）。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "Vif穂高 ふれあい体験館（こねこねハウス・蕎麥麵體驗）", "toName": "Montbell 安曇野店",
                "label": "15分", "time": "車程約 15 分鐘", "distance": "約 10 公里",
                "detail": "【D2 蕎麥麵參考】Vif穂高距 Montbell 安曇野店約 15 分鐘，體驗完吃飽剛好順路去採買再北上栂池。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "Vif穂高 ふれあい体験館（こねこねハウス・蕎麥麵體驗）", "toName": "松ノ木亭（栂池 D2–D3 連住）",
                "label": "70-80分", "time": "雪地車程約 70–80 分鐘", "distance": "約 55 公里",
                "detail": "【D2 蕎麥麵參考】從 Vif穂高直接北上栂池松ノ木亭約 70–80 分鐘（途中經道の駅安曇野松川／白馬）。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "体験倶楽部 道祖神（手打二八蕎麥麵＋現磨生山葵）", "toName": "松本城",
                "label": "25-30分", "time": "車程約 25–30 分鐘", "distance": "約 16 公里",
                "detail": "【D2 蕎麥麵參考】從松本城開往体験倶楽部 道祖神約 25–30 分鐘（1/26 可線上預約）。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "体験倶楽部 道祖神（手打二八蕎麥麵＋現磨生山葵）", "toName": "Montbell 安曇野店",
                "label": "10分", "time": "車程約 10 分鐘", "distance": "約 6.5 公里",
                "detail": "【D2 蕎麥麵參考】体験倶楽部 道祖神距 Montbell 安曇野店僅約 10 分鐘車程，非常順路。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "体験倶楽部 道祖神（手打二八蕎麥麵＋現磨生山葵）", "toName": "松ノ木亭（栂池 D2–D3 連住）",
                "label": "75-85分", "time": "雪地車程約 75–85 分鐘", "distance": "約 58 公里",
                "detail": "【D2 蕎麥麵參考】從体験倶楽部 道祖神北上栂池松ノ木亭約 75–85 分鐘。",
                "color": "#94a3b8", "mode": "driving",
            },
            {
                "day": "UNPLANNED", "fromName": "信州たかぎ（松本城旁蕎麥麵體驗）", "toName": "松本城",
                "label": "🚶 步行 3分", "time": "步行約 3 分鐘", "distance": "約 0.25 公里",
                "detail": "【備案參考】信州たかぎ就在松本城旁步行 3 分（⚠ 1/26 週二公休，僅 1/25 週一傍晚可排）。",
                "color": "#94a3b8", "mode": "walking",
            },
        ],
    },
    {
        "id": "nagano_ueno",
        "tabLabel": "🚅 長野・上野 (1/29–31)",
        "title": "長野・上野返程行程地圖",
        "subtitle": "🔵 D1 善光寺→新幹線返上野 ｜ 🟠 D2 上野公園・HARBS・採買 ｜ 🟢 D3 Skyliner 返台 ｜ ⚪ 備案",
        "csv": "長野上野景點清單.csv",
        "kml": "長野上野景點地圖.kml",
        "remoteRegion": "",
        "coreBtnPrefix": "全程",
        "allBtnPrefix": "全程",
        "routeBtnLabel": "🚆 動線",
        "itinTabLabel": "📅 長野・上野 3 天行程",
        "dayLabels": {
            "D1": "Day 1（1/29 五）善光寺→北陸新幹線返上野",
            "D2": "Day 2（1/30 六）上野公園・HARBS・採買",
            "D3": "Day 3（1/31 日）Skyliner→成田 15:40 返台",
            "UNPLANNED": "備案景點／美食（較遠或早出發備選）",
        },
        "dayFilters": [
            {"mode": "all", "label": "全部"},
            {"mode": "D1", "label": "D1 (1/29)", "dot": "#1a73e8"},
            {"mode": "D2", "label": "D2 (1/30)", "dot": "#ea580c"},
            {"mode": "D3", "label": "D3 (1/31)", "dot": "#15803d"},
            {"mode": "food_only", "label": "🍽️ 只看餐廳"},
        ],
        "legendRows": [
            {"dotStyle": "background:#1a73e8;", "strong": "Day 1（1/29 五）", "text": "善光寺・城山動物園→新幹線上野"},
            {"dotStyle": "background:#ea580c;", "strong": "Day 2（1/30 六）", "text": "科博館・阿美橫丁・HARBS・秋葉原"},
            {"dotStyle": "background:#15803d;", "strong": "Day 3（1/31 日）", "text": "12:30 出發→Skyliner 成田返台"},
            {"dotClass": "dashed", "dotStyle": "background:#94a3b8;", "strong": "", "text": "備案（松代・茶臼山・西武園・成田鰻魚）", "muted": True},
            {"dotClass": "food", "dotStyle": "background:#ffffff;border:2px solid #1a73e8;", "strong": "🍽️ 餐廳選項", "text": "ねぎし牛舌／成田川豐（備案）"},
        ],
        "routes": [
            {
                "day": "D1", "fromName": "東橫INN 長野站東口（1/29 退房出發）", "toName": "JR 長野站（北陸新幹線→上野）",
                "label": "🚶 步行 7分", "time": "步行約 7 分鐘（約 450 公尺）", "distance": "約 0.45 公里",
                "detail": "【Day 1】東橫INN 退房後沿長野駅東口公園步行約 7 分（450 公尺）即達 JR 長野站東口／善光寺口巴士站。",
                "color": "#1a73e8", "mode": "walking",
            },
            {
                "day": "D1", "fromName": "JR 長野站（北陸新幹線→上野）", "toName": "善光寺＆戒壇巡禮（仲見世通）",
                "label": "🚌 巴士 15分", "time": "巴士約 15 分鐘", "distance": "約 2.2 公里",
                "detail": "【Day 1】長野站善光寺口搭 Alpico 巴士約 15 分直達善光寺大門。",
                "color": "#1a73e8", "mode": "transit",
            },
            {
                "day": "D1", "fromName": "善光寺＆戒壇巡禮（仲見世通）", "toName": "城山動物園",
                "label": "🚶 步行 8分", "time": "步行約 8 分鐘", "distance": "約 0.65 公里",
                "detail": "【Day 1】逛完善光寺與戒壇巡禮，往東步行約 8 分即達免費入園的城山動物園。",
                "color": "#1a73e8", "mode": "walking",
            },
            {
                "day": "D1", "fromName": "JR 長野站（北陸新幹線→上野）", "toName": "MYSTAYS 上野入谷口酒店（1/29–31 連住兩晚）",
                "label": "🚅 新幹線 1h25m", "labelRatio": 0.48, "time": "北陸新幹線約 1 小時 25 分", "distance": "約 220 公里",
                "detail": "【Day 1 1/29 北陸新幹線】建議搭 16:11 或 16:20 かがやき（全車指定席）18:00 前抵上野！大人 ¥8,240／兒童 ¥4,120；⚠ 12/29–30 開放訂票。",
                "color": "#1a73e8", "mode": "transit",
            },
            {
                "day": "D2", "fromName": "MYSTAYS 上野入谷口酒店（1/29–31 連住兩晚）", "toName": "上野恩賜公園＆國立科學博物館",
                "label": "🚶 步行 10分", "time": "步行約 10 分鐘", "distance": "約 0.75 公里",
                "detail": "【Day 2】09:00 從飯店輕鬆散步至上野恩賜公園＆國立科學博物館（室內恐龍展）。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D2", "fromName": "上野恩賜公園＆國立科學博物館", "toName": "阿美橫丁＆多慶屋（伴手禮・藥妝採買）",
                "label": "🚶 步行 8分", "time": "步行約 8 分鐘", "distance": "約 0.75 公里",
                "detail": "【Day 2】中午往南走至阿美橫丁用餐，順逛二木菓子與多慶屋（紫大樓）一次補貨。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D2", "fromName": "阿美橫丁＆多慶屋（伴手禮・藥妝採買）", "toName": "PARCO_ya 上野（HARBS 上野店）",
                "label": "🚶 步行 4分", "time": "步行約 4 分鐘", "distance": "約 0.35 公里",
                "detail": "【Day 2】阿美橫丁步行 4 分至 PARCO_ya 上野 2F 吃 HARBS 水果千層蛋糕。",
                "color": "#ea580c", "mode": "walking",
            },
            {
                "day": "D2", "fromName": "PARCO_ya 上野（HARBS 上野店）", "toName": "秋葉原 Yodobashi（電器・扭蛋・玩具模型）",
                "label": "🚆 山手線 4分", "time": "JR 山手線 1 站約 2–4 分（步行 12 分）", "distance": "約 1.0 公里",
                "detail": "【Day 2】傍晚從御徒町搭 JR 山手線 1 站至秋葉原 Yodobashi 逛 6F 玩具扭蛋與 8F 美食街晚餐。",
                "color": "#ea580c", "mode": "transit",
            },
            {
                "day": "D3", "fromName": "MYSTAYS 上野入谷口酒店（1/29–31 連住兩晚）", "toName": "京成上野站（Skyliner 乘車處）",
                "label": "🚶 步15分/車5分", "time": "步行約 15 分鐘（帶行李叫計程車約 5 分）", "distance": "約 0.9 公里",
                "detail": "【Day 3】12:30 準時從 MYSTAYS 上野入谷口出發往京成上野站搭 Skyliner。",
                "color": "#15803d", "mode": "walking",
            },
            {
                "day": "D3", "fromName": "京成上野站（Skyliner 乘車處）", "toName": "成田國際機場 第2航廈（15:40 返台）",
                "label": "🚆 Skyliner 41分", "labelRatio": 0.56, "time": "Skyliner 直達 41 分鐘（飯店到機場抓 1 小時）", "distance": "約 63 公里",
                "detail": "【Day 3 1/31 返台】搭京成 Skyliner 直達成田第 2 航廈，約 13:30 報到、15:40 起飛（訂位代號 EUGUDK）。",
                "color": "#15803d", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "松代象山地下壕", "toName": "JR 長野站（北陸新幹線→上野）",
                "label": "🚌 巴士/車 30分", "time": "巴士／車程約 30 分鐘", "distance": "約 12 公里",
                "detail": "【D1 較遠備案】松代象山地下壕距長野站約 12 公里，無租車搭公車往返較耗時。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "茶臼山動物園", "toName": "JR 長野站（北陸新幹線→上野）",
                "label": "🚗/🚌 25-30分", "time": "車程約 25–30 分（公車轉乘約 45 分）", "distance": "約 11 公里",
                "detail": "【D1 較遠備案】茶臼山動物園距長野站較遠，無車時建議優先選善光寺旁的城山動物園。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "西武園遊樂園（D2 全日備案）", "toName": "MYSTAYS 上野入谷口酒店（1/29–31 連住兩晚）",
                "label": "🚆 電車 65-75分", "time": "電車轉乘約 65–75 分鐘", "distance": "約 33 公里",
                "detail": "【D2 全日備案】上野出發至西武園遊樂園單程約 1 小時 10 分，適合體力充沛想改去主題樂園時使用。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "川豐本店（成田鰻魚飯・D3 早出發備案）", "toName": "成田國際機場 第2航廈（15:40 返台）",
                "label": "🚆 京成 10分", "time": "京成成田→機場第2航廈 1 站約 10 分", "distance": "約 7.5 公里",
                "detail": "【D3 早出發備案】成田山表參道川豐本店吃完鰻魚飯，從京成成田站搭 1 站即達成田第 2 航廈。",
                "color": "#94a3b8", "mode": "transit",
            },
            {
                "day": "UNPLANNED", "fromName": "川豐本店（成田鰻魚飯・D3 早出發備案）", "toName": "京成上野站（Skyliner 乘車處）",
                "label": "🚆 京成 65分", "time": "京成特急約 65 分鐘（至京成成田步行 10 分）", "distance": "約 56 公里",
                "detail": "【D3 早出發備案】若要吃川豐鰻魚飯，須於 09:30 前離開上野才趕得上 10:00 開門場次。",
                "color": "#94a3b8", "mode": "transit",
            },
        ],
    },
]


def classify_day_group(day_plan: str, winter: str) -> str:
    dp = (day_plan or "").strip()
    w = (winter or "").strip()
    if "建議排除" in dp or "彈性" in dp or "備案" in dp or "備選" in dp or "冬天不適合" in w or not dp:
        return "UNPLANNED"
    if "共用" in dp or ("D1" in dp and "D3" in dp):
        return "SHARED"
    if "D1" in dp:
        return "D1"
    if "D2" in dp:
        return "D2"
    if "D3" in dp:
        return "D3"
    if "D4" in dp:
        return "D4"
    return "UNPLANNED"


def detect_item_type(row: dict) -> str:
    raw = (row.get("類型") or "").strip().lower()
    if raw in ("spot", "food", "anchor"):
        return raw
    region = (row.get("區域") or "").strip()
    if region.startswith("預訂據點") or "住宿據點" in region:
        return "anchor"
    return "spot"


def load_leg_spots(cfg: dict):
    csv_path = ROOT / cfg["csv"]
    spots = []
    spot_num = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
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
            item_type = detect_item_type(row)
            if not url:
                url = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(jp)

            display_num = None
            if item_type != "food":
                spot_num += 1
                display_num = spot_num

            spots.append(
                {
                    "id": idx,
                    "displayNum": display_num,
                    "itemType": item_type,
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


def resolve_routes(cfg: dict, spots: list):
    by_name = {s["name"]: s["id"] for s in spots}
    resolved = []
    for r in cfg.get("routes", []):
        fr = r.get("from") or by_name.get(r.get("fromName", ""))
        to = r.get("to") or by_name.get(r.get("toName", ""))
        if not fr or not to:
            continue
        resolved.append(
            {
                "day": r["day"],
                "from": fr,
                "to": to,
                "label": r["label"],
                "time": r["time"],
                "distance": r["distance"],
                "detail": r["detail"],
                "color": r["color"],
                "mode": r.get("mode", "driving"),
                "labelRatio": r.get("labelRatio", 0.5),
            }
        )
    return resolved


def write_kml(cfg: dict, spots: list):
    kml_path = ROOT / cfg["kml"]
    kml = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    doc = ET.SubElement(kml, "Document")
    ET.SubElement(doc, "name").text = f"{cfg['title']}（依天數配色）"
    ET.SubElement(doc, "description").text = (
        f"由 {cfg['csv']} 同步產生的 {len(spots)} 個地點標註。"
    )

    for key, (_, kml_color, style_id) in BASE_COLORS.items():
        style = ET.SubElement(doc, "Style", id=style_id)
        icon_style = ET.SubElement(style, "IconStyle")
        ET.SubElement(icon_style, "color").text = kml_color
        ET.SubElement(icon_style, "scale").text = "1.1"
        icon = ET.SubElement(icon_style, "Icon")
        ET.SubElement(icon, "href").text = "http://maps.google.com/mapfiles/kml/pushpin/wht-pushpin.png"

    for s in spots:
        style_id = BASE_COLORS[s["dayGroup"]][2]
        pm = ET.SubElement(doc, "Placemark")
        prefix = "🍽️ " if s["itemType"] == "food" else ""
        ET.SubElement(pm, "name").text = f"{prefix}{s['name']}"
        ET.SubElement(pm, "styleUrl").text = f"#{style_id}"
        day_label = cfg["dayLabels"][s["dayGroup"]]
        desc_parts = [
            f"日文原名：{s['jp']}",
            f"類型：{s['itemType']}｜行程歸屬：{day_label}｜區域：{s['region']}｜分類：{s['category']}",
        ]
        if s["winter"]:
            desc_parts.append(f"標籤：{s['winter']}")
        if s["overlap"]:
            desc_parts.append(f"說明：{s['overlap']}")
        desc_parts.append(f"備註：{s['note']}")
        desc_parts.append(f"Google Maps：{s['url']}")
        ET.SubElement(pm, "description").text = "\n".join(desc_parts)

        ext = ET.SubElement(pm, "ExtendedData")
        for k, v in [
            ("日文原名", s["jp"]),
            ("類型", s["itemType"]),
            ("行程天數", day_label),
            ("區域", s["region"]),
            ("分類", s["category"]),
            ("備註", s["note"]),
            ("Google Maps 連結", s["url"]),
        ]:
            data = ET.SubElement(ext, "Data", name=k)
            ET.SubElement(data, "value").text = v
        point = ET.SubElement(pm, "Point")
        ET.SubElement(point, "coordinates").text = f"{s['lng']:.6f},{s['lat']:.6f},0"

    ET.indent(kml, space="  ")
    ET.ElementTree(kml).write(kml_path, encoding="utf-8", xml_declaration=True)


def build_legs_data():
    legs = {}
    for cfg in LEG_CONFIGS:
        spots = load_leg_spots(cfg)
        if cfg["id"] == "kawaguchiko":
            spots = [s for s in spots if s["region"] != "北杜市（遠程）"]
        write_kml(cfg, spots)
        routes = resolve_routes(cfg, spots)
        total = len(spots)
        food_count = sum(1 for s in spots if s["itemType"] == "food")
        spot_count = total - food_count
        core_count = sum(1 for s in spots if s["region"] != cfg["remoteRegion"])
        day_meta = {
            k: {"color": BASE_COLORS[k][0], "label": cfg["dayLabels"][k]}
            for k in BASE_COLORS
            if k in cfg["dayLabels"]
        }
        legs[cfg["id"]] = {
            "id": cfg["id"],
            "tabLabel": cfg["tabLabel"],
            "title": cfg["title"],
            "subtitle": cfg["subtitle"],
            "remoteRegion": cfg["remoteRegion"],
            "coreLabel": f"{cfg['coreBtnPrefix']}（{core_count}）",
            "allLabel": f"{cfg['allBtnPrefix']}（{total}）",
            "routeBtnLabel": cfg["routeBtnLabel"],
            "itinTabLabel": cfg["itinTabLabel"],
            "hasFood": food_count > 0,
            "spotCount": spot_count,
            "foodCount": food_count,
            "totalCount": total,
            "dayMeta": day_meta,
            "dayFilters": cfg["dayFilters"],
            "legendRows": cfg["legendRows"],
            "spots": spots,
            "routes": routes,
        }
    return legs


def update_html(legs_data: dict):
    html = PREVIEW_HTML_PATH.read_text(encoding="utf-8")
    legs_js = "const LEGS_DATA = " + json.dumps(legs_data, ensure_ascii=False, indent=2) + ";"
    pattern = r"/\* __LEGS_DATA_START__ \*/[\s\S]*?/\* __LEGS_DATA_END__ \*/"
    replacement = f"/* __LEGS_DATA_START__ */\n    {legs_js}\n    /* __LEGS_DATA_END__ */"
    if not re.search(pattern, html):
        raise RuntimeError("Missing /* __LEGS_DATA_START__ */ marker in 河口湖地圖預覽.html")
    html = re.sub(pattern, lambda _: replacement, html, count=1)
    PREVIEW_HTML_PATH.write_text(html, encoding="utf-8")
    INDEX_HTML_PATH.write_text(html, encoding="utf-8")


def main():
    legs_data = build_legs_data()
    update_html(legs_data)
    summary = ", ".join(
        f"{k}: {v['spotCount']} 景點 + {v['foodCount']} 餐廳" for k, v in legs_data.items()
    )
    print(f"Synced multi-leg map ({summary}) -> KMLs, 河口湖地圖預覽.html, index.html")


if __name__ == "__main__":
    main()
