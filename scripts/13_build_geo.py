"""Build offline geo assets for the big-screen dashboard.

Outputs (all under data/geo/):
  china.json             全国省级面（简化后的 GeoJSON FeatureCollection，供前端画底图）
  provinces.json         省名 -> {adcode, center, cities[]}
  city_geo.json          城市名 -> {province, lng, lat, adcode}

数据来源：DataV.GeoAtlas 公开边界数据（https://geo.datav.aliyun.com/areas_v3/bound/）。
只用于课程作业展示；脚本可重复执行，已下载的文件会跳过。
"""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "data" / "geo"
DB = ROOT / "data" / "airq.duckdb"
BASE = "https://geo.datav.aliyun.com/areas_v3/bound"

# 34 个省级行政区（不含南海诸岛注记）
PROVINCES = [
    (110000, "北京市"), (120000, "天津市"), (130000, "河北省"), (140000, "山西省"),
    (150000, "内蒙古自治区"), (210000, "辽宁省"), (220000, "吉林省"), (230000, "黑龙江省"),
    (310000, "上海市"), (320000, "江苏省"), (330000, "浙江省"), (340000, "安徽省"),
    (350000, "福建省"), (360000, "江西省"), (370000, "山东省"), (410000, "河南省"),
    (420000, "湖北省"), (430000, "湖南省"), (440000, "广东省"), (450000, "广西壮族自治区"),
    (460000, "海南省"), (500000, "重庆市"), (510000, "四川省"), (520000, "贵州省"),
    (530000, "云南省"), (540000, "西藏自治区"), (610000, "陕西省"), (620000, "甘肃省"),
    (630000, "青海省"), (640000, "宁夏回族自治区"), (650000, "新疆维吾尔自治区"),
    (710000, "台湾省"), (810000, "香港特别行政区"), (820000, "澳门特别行政区"),
]

SUFFIXES = ["特别行政区", "壮族自治区", "回族自治区", "维吾尔自治区", "自治区",
            "自治州", "地区", "林区", "新区", "市辖区", "市", "盟", "县"]

# 数据源城市名与行政区名称不一致时的显式别名
ALIASES = {
    "北京": "北京市", "上海": "上海市", "天津": "天津市", "重庆": "重庆市",
    "香港": "香港特别行政区", "澳门": "澳门特别行政区",
    "台湾": "台湾省",
    "济源": "济源市", "仙桃": "仙桃市", "潜江": "潜江市", "天门": "天门市",
    "石河子": "石河子市", "阿拉尔": "阿拉尔市", "图木舒克": "图木舒克市",
    "五家渠": "五家渠市", "北屯": "北屯市", "铁门关": "铁门关市",
    "双河": "双河市", "可克达拉": "可克达拉市", "昆玉": "昆玉市", "胡杨河": "胡杨河市",
    "新星": "新星市", "白杨": "白杨市",
    "儋州": "儋州市", "东方": "东方市", "五指山": "五指山市", "文昌": "文昌市",
    "琼海": "琼海市", "万宁": "万宁市", "三沙": "三沙市", "琼中": "琼中黎族苗族自治县",
    "保亭": "保亭黎族苗族自治县", "陵水": "陵水黎族自治县", "乐东": "乐东黎族自治县",
    "白沙": "白沙黎族自治县", "昌江": "昌江黎族自治县", "定安": "定安县",
    "屯昌": "屯昌县", "澄迈": "澄迈县", "临高": "临高县",
    "石嘴山": "石嘴山市", "鄂尔多斯": "鄂尔多斯市", "巴彦淖尔": "巴彦淖尔市",
    "呼和浩特": "呼和浩特市", "乌兰察布": "乌兰察布市", "锡林郭勒": "锡林郭勒盟",
    "阿拉善": "阿拉善盟", "兴安盟": "兴安盟", "呼伦贝尔": "呼伦贝尔市",
    "巴音郭楞": "巴音郭楞蒙古自治州", "博尔塔拉": "博尔塔拉蒙古自治州",
    "克孜勒苏柯尔克孜": "克孜勒苏柯尔克孜自治州", "伊犁": "伊犁哈萨克自治州",
    "阿勒泰": "阿勒泰地区", "塔城": "塔城地区", "阿克苏": "阿克苏地区",
    "喀什": "喀什地区", "和田": "和田地区", "吐鲁番": "吐鲁番市", "哈密": "哈密市",
    "昌吉": "昌吉回族自治州", "克拉玛依": "克拉玛依市",
    "大兴安岭": "大兴安岭地区", "五指山市": "五指山市",
    # 撤市设区/新区：按现在的区名匹配
    "临安": "临安区", "富阳": "富阳区", "章丘": "章丘区", "蓬莱": "蓬莱区",
    "文登": "文登区", "金坛": "金坛区", "海门": "海门区", "即墨": "即墨区",
    "胶南": "黄岛区", "吴江": "吴江区",
    "雄安新区": "河北省", "西咸新区": "陕西省", "赣江新区": "江西省",
}


def fetch(name: str) -> dict:
    GEO.mkdir(parents=True, exist_ok=True)
    path = GEO / name
    if path.exists() and path.stat().st_size > 1000:
        return json.loads(path.read_text(encoding="utf-8"))
    url = f"{BASE}/{name}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (course-project)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    path.write_bytes(raw)
    time.sleep(0.6)  # 对公开服务友好
    return json.loads(raw.decode("utf-8"))


def strip(name: str) -> str:
    out = name
    for suf in SUFFIXES:
        if out.endswith(suf) and len(out) > len(suf):
            out = out[: -len(suf)]
            break
    return out


def simplify(geometry: dict, digits: int = 2) -> dict:
    """坐标保留两位小数（约 1km），并把连续重复点去掉，体积通常降到 1/4。"""
    def ring(pts):
        out = []
        for x, y in pts:
            p = [round(x, digits), round(y, digits)]
            if not out or (abs(out[-1][0] - p[0]) > 1e-9 or abs(out[-1][1] - p[1]) > 1e-9):
                out.append(p)
        return out

    kind = geometry["type"]
    coords = geometry["coordinates"]
    if kind == "Polygon":
        coords = [ring(r) for r in coords if len(r) >= 4]
    elif kind == "MultiPolygon":
        coords = [[ring(r) for r in poly if len(r) >= 4] for poly in coords]
    else:
        return geometry
    return {"type": kind, "coordinates": coords}


def main() -> int:
    national = fetch("100000_full.json")
    features = []
    provinces: dict[str, dict] = {}
    city_geo: dict[str, dict] = {}
    province_center: dict[str, list] = {}
    for f in national["features"]:
        p = f.get("properties", {})
        c = p.get("center") or p.get("centroid")
        if p.get("name") and c:
            province_center[p["name"]] = [round(c[0], 4), round(c[1], 4)]

    for adcode, pname in PROVINCES:
        if adcode in (710000, 810000, 820000):
            continue
        try:
            data = fetch(f"{adcode}_full.json")
        except Exception as exc:  # noqa: BLE001
            print(f"[geo] 跳过 {pname}: {exc}")
            continue
        feats = data.get("features", [])
        entries = []
        for f in feats:
            props = f.get("properties", {})
            name = props.get("name") or ""
            center = props.get("center") or props.get("centroid")
            if not name or not center:
                continue
            entries.append({"name": name, "lng": round(center[0], 4), "lat": round(center[1], 4)})
            for key in (name, strip(name)):
                city_geo.setdefault(key, {"province": pname, "lng": round(center[0], 4), "lat": round(center[1], 4)})
            # 直辖市：把"市辖区"换成市名本身
            if name in ("市辖区", "县"):
                city_geo.setdefault(strip(pname), {"province": pname, "lng": round(center[0], 4), "lat": round(center[1], 4)})
        provinces[pname] = {
            "adcode": adcode,
            "center": entries[0] if entries else None,
            "cities": entries,
        }
        print(f"[geo] {pname}: {len(entries)} 个下级区划")

    # 全国底图：用省级 feature（保持拓扑顺序），简化坐标
    for f in national["features"]:
        name = f["properties"]["name"]
        if name in ("南海诸岛",):
            continue
        features.append({
            "type": "Feature",
            "properties": {"name": name, "adcode": f["properties"]["adcode"]},
            "geometry": simplify(f["geometry"]),
        })
    (GEO / "china.json").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # 区县级兜底：pcas-code.json 里有"省-市-区县"三级名称与编码
    district: dict[str, tuple[str, str, str]] = {}
    try:
        pcas_path = GEO / "pcas-code.json"
        if not pcas_path.exists():
            req = urllib.request.Request(
                "https://raw.githubusercontent.com/modood/Administrative-divisions-of-China/master/dist/pcas-code.json",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            pcas_path.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        for prov in json.loads(pcas_path.read_text(encoding="utf-8")):
            for city_node in prov.get("children", []):
                for dist in city_node.get("children", []):
                    for key in (dist["name"], strip(dist["name"])):
                        district.setdefault(key, (prov["name"], city_node["name"], dist["code"]))
    except Exception as exc:  # noqa: BLE001
        print(f"[geo] 区县表加载失败（忽略）: {exc}")

    def county_center(code: str):
        try:
            data = fetch(f"{code}.json")
            f0 = data["features"][0]
            c = f0["properties"].get("center") or f0["properties"].get("centroid")
            return [round(c[0], 4), round(c[1], 4)] if c else None
        except Exception:  # noqa: BLE001
            return None

    # 用数据库里的真实城市名做覆盖检查
    con = duckdb.connect(str(DB), read_only=True)
    cities = [r[0] for r in con.execute("SELECT DISTINCT city FROM daily").fetchall()]
    con.close()

    matched, unmatched = {}, []
    for city in cities:
        cand = ALIASES.get(city) or city
        hit = city_geo.get(cand) or city_geo.get(strip(cand))
        if not hit:
            # "黔西南州""克州"这类缩写：去掉末尾"州"再按前缀找自治州全名
            base = cand[:-1] if cand.endswith("州") else cand
            for key, val in city_geo.items():
                if len(key) >= 3 and key.startswith(base):
                    hit = val
                    break
        if not hit:
            # 宽松匹配：包含关系（如"克孜勒苏柯尔克孜"）
            for key, val in city_geo.items():
                if len(key) >= 3 and (key.startswith(strip(cand)) or strip(cand).startswith(key)):
                    hit = val
                    break
        if not hit:
            # 区县级城市（昆山、义乌、荣成……）用 pcas 编码再取一次中心点
            info = district.get(cand) or district.get(strip(cand))
            if info:
                center = county_center(info[2])
                if center:
                    hit = {"province": info[0], "lng": center[0], "lat": center[1]}
        if not hit and cand in province_center:
            c = province_center[cand]
            hit = {"province": cand, "lng": c[0], "lat": c[1]}
        if hit:
            matched[city] = hit
        else:
            unmatched.append(city)

    (GEO / "provinces.json").write_text(json.dumps(provinces, ensure_ascii=False), encoding="utf-8")
    (GEO / "city_geo.json").write_text(json.dumps(matched, ensure_ascii=False), encoding="utf-8")
    print(f"[geo] 城市匹配 {len(matched)}/{len(cities)}，未匹配 {len(unmatched)} 个：{unmatched[:30]}")
    print(f"[geo] 体积：china.json {((GEO / 'china.json').stat().st_size/1e6):.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
