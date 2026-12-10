# -*- coding: utf-8 -*-
"""读取导出的 JSON，生成一个单文件、可离线打开的数据地图 HTML。"""
import json, re, os

BASE = "C:/Users/martin.wei/Desktop/CreatiLab/大数据能力梳理"
SRC = os.path.join(BASE, "数据地图源数据.json")
OUT = os.path.join(BASE, "index.html")

# 对外分享模式：隐藏「请求参数」「接口与归属」两个 Tab，并从内嵌数据中剥离对应敏感字段。
# 源数据 JSON 保持完整；设为 False 重新生成即可恢复完整版。
HIDE_SENSITIVE = True
SENSITIVE_KEYS = ("输入", "调用建议", "路由地址", "对应数仓接口", "现有数仓能力是否满足",
                  "依据文档/接口/表", "是否有采集能力", "是否有可替代的采集能力",
                  "接口文档", "是否有对应接口文档")

with open(SRC, "r", encoding="utf-8") as f:
    data = json.load(f)

# ---------- 从「输出 / 支持功能」里解析字段清单 ----------
TYPE_MAP = {
    "string[]": "string[]", "boolean": "boolean", "布尔值": "boolean", "bool": "boolean",
    "integer": "integer", "int": "integer", "long": "long", "float": "float", "number": "number",
    "string": "string", "array": "array", "object": "object", "list": "array", "dict": "object",
}
FIELD_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.\[\]]*)\s*[:：]\s*(.+)$")
HEAD_RE = re.compile(r"^#{1,4}\s*(.+)$")

# 源数据未给含义时，按字段名补全中文释义（字段本身来自原文，非推断新字段）
FIELD_LABELS = {
    # 通用返回结构
    "code": "状态码", "message": "返回消息 / 错误提示", "data": "数据主体",
    "requestid": "请求 ID", "request_id": "请求 ID", "success": "是否成功",
    "msg": "返回消息", "result": "结果数据", "results": "结果列表",
    "id": "ID", "name": "名称", "description": "描述", "position": "排名 / 位置",
    "total": "总数", "total_count": "总数", "keyword": "关键词", "keywordch": "关键词（中文）",
    "page": "页码", "page_size": "每页条数",
    # 商品 / 店铺
    "brand": "品牌", "price": "价格", "price_value": "价格数值", "rating": "评分",
    "reviews": "评论数", "sales": "销量", "shopid": "店铺 ID", "shopname": "店铺名称",
    "cpc": "单次点击成本", "currentpage": "当前页", "totalpage": "总页数",
    # 内容 / 视频 / 素材
    "title": "标题", "url": "链接", "display_url": "展示链接", "author": "作者 / 发布者",
    "caption": "文案", "subtitle": "副标题", "category": "类目", "catepath": "类目路径",
    "video_url": "视频链接", "thumbnail_url": "封面图链接", "imageurl": "图片链接",
    "video_duration": "视频时长", "play_count": "播放量", "like_count": "点赞数",
    "likes_count": "点赞数", "comments_count": "评论数", "dates": "日期列表",
    "search_information": "搜索信息",
}

def _add_field(fields, seen, level, name, desc, inferred=False):
    name = name.strip().rstrip("、,，")
    if not name or len(name) > 40 or name in seen:
        return
    # 字段名合法性：至少含字母或中文，且不像一句话
    if not re.search(r"[A-Za-z\u4e00-\u9fa5]", name) or len(re.findall(r"\s+", name)) > 3:
        return
    if re.match(r"^(返回|包含|每条|顶层|支持|用于|其中|主要)", name):
        return
    seen.add(name)
    typ, note = "—", ""
    m = re.search(r"[（(]([^）)]*)[）)]", desc)
    if m:
        inner = m.group(1)
        for k, v in TYPE_MAP.items():
            if re.search(r"(?<![A-Za-z])" + re.escape(k) + r"(?![A-Za-z])", inner, re.I):
                typ = v
                break
        if typ == "—":
            note = inner
    label = re.sub(r"[（(][^）)]*[）)]", "", desc).strip()
    label = re.split(r"[，,]", label)[0].strip()[:30]
    if name.lower() == "code" and re.match(r"^\d+\s*为成功", label):
        note = (label + ("；" + note if note else "")).strip("；")
        label = "状态码"
    if not label:
        label = FIELD_LABELS.get(name.lower().rstrip("[]"), "")
        if label:
            note = (note + "；含义按字段名补全").strip("；")
        elif "..." in name:
            label, note = "字段名截断", "源数据字段名截断，含义以实际响应为准"
        else:
            label, note = "含义未给出", "源数据未提供含义，以实际响应为准"
    fields.append({"level": level, "name": name, "type": typ, "label": label,
                   "note": note[:40], "inferred": inferred})

def parse_fields(text):
    """从『输出/支持功能』原文提取字段清单，绝不臆造。"""
    fields, seen, level = [], set(), "顶层"
    lines = (text or "").split("\n")
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        hm = HEAD_RE.match(line)
        if hm:
            level = hm.group(1).strip().strip("：:")
            continue
        # 格式1：字段名: 说明（字段名可能含 a/b/c 多字段）
        fm = FIELD_RE.match(line)
        if fm:
            names = [n.strip() for n in re.split(r"[/、]", fm.group(1))]
            desc = fm.group(2).strip()
            for i, n in enumerate(names):
                # 中文说明按 / 或 、 对齐拆给多个字段，拆不齐时用整体
                parts = re.split(r"[/、]", desc)
                d = parts[i].strip() if len(parts) == len(names) else desc
                _add_field(fields, seen, level, n, d)
            continue
        # 格式2：顶层返回 code（0 为成功）、message、data、requestid
        m = re.match(r"^(?:顶层返回|返回|包含|每条含|单项含|每个商品包含|每条包含)\s*(.+)$", line)
        if m:
            body = m.group(1).rstrip("。").rstrip("）)").lstrip("（(")
            # 用顿号/逗号切分候选项
            for cand in re.split(r"[、,，]", body):
                cand = cand.strip()
                if not cand:
                    continue
                nm = re.match(r"^([A-Za-z_][A-Za-z0-9_.\[\]]*)\s*[（(]([^）)]*)[）)]", cand)
                if nm:
                    _add_field(fields, seen, level, nm.group(1), nm.group(2))
                elif re.match(r"^[A-Za-z_][A-Za-z0-9_.\[\]]*$", cand):
                    _add_field(fields, seen, level, cand, "")
            continue
    return fields

# ---------- 无字段描述时，基于工具描述+数据域推断预期字段（明确标注） ----------
# 规则：关键词 -> [(字段名, 中文含义, 类型)]
INFER_RULES = [
    (r"bsr|畅销|榜单|排行榜|热销", [("rank", "榜单排名", "integer"), ("category", "类目/榜单名称", "string")]),
    (r"评论|review", [("review_id", "评论ID", "string"), ("rating", "评分", "integer"), ("content", "评论内容", "string")]),
    (r"关键词搜索热度|搜索兴趣|trends|趋势", [("keyword", "关键词", "string"), ("interest", "搜索热度指数(0-100)", "integer"), ("date", "日期", "string")]),
    (r"实时热搜|热搜", [("keyword", "热搜关键词", "string"), ("rank", "热度排名", "integer"), ("volume", "搜索量", "integer")]),
    (r"地区分布|国家级别|城市级别|geo", [("geo", "地区/国家", "string"), ("value", "该地区热度值", "integer")]),
    (r"相关查询|拓展关键词", [("query", "相关搜索词", "string"), ("value", "热度/关联度", "integer")]),
    (r"搜索量|供需比|竞争度|keyword", [("keyword", "关键词", "string"), ("search_volume", "搜索量", "integer"), ("competition", "竞争度", "number")]),
    (r"网页|完整内容|抓取", [("url", "页面链接", "string"), ("title", "标题", "string"), ("content", "正文内容", "string")]),
    (r"应用|app", [("app_id", "应用ID", "string"), ("app_name", "应用名称", "string"), ("rating", "评分", "number"), ("downloads", "下载量", "integer")]),
    (r"商品|产品|product|asin", [("asin", "商品ASIN", "string"), ("title", "商品标题", "string"), ("price", "价格", "number"), ("rating", "评分", "number"), ("url", "商品链接", "string")]),
    (r"广告|ad_|投放", [("ad_id", "广告ID", "string"), ("spend", "花费", "number"), ("impressions", "展示量", "integer"), ("ctr", "点击率", "number")]),
    (r"达人|influencer|creator", [("creator_id", "达人ID", "string"), ("followers", "粉丝数", "integer"), ("engagement", "互动率", "number")]),
    (r"视频|video|reel", [("video_id", "视频ID", "string"), ("views", "播放量", "integer"), ("likes", "点赞数", "integer"), ("url", "视频链接", "string")]),
    (r"政策|规则|知识库|法案", [("title", "政策/知识标题", "string"), ("content", "正文内容", "string"), ("source", "来源", "string")]),
    (r"基准|benchmark|cpm|ctr|cpc", [("country", "国家/地区", "string"), ("platform", "平台", "string"), ("cpm", "千次展示成本", "number"), ("ctr", "点击率", "number"), ("cpc", "单次点击成本", "number")]),
    (r"流量|traffic|自然搜索", [("organic_traffic", "自然搜索流量", "integer"), ("paid_traffic", "付费搜索流量", "integer"), ("traffic_value", "流量价值估算", "number")]),
    (r"卖家|店铺|seller|shop", [("seller_id", "卖家ID", "string"), ("shop_name", "店铺名称", "string"), ("rating", "店铺评分", "number")]),
    (r"促销|优惠|deal|折扣", [("deal_id", "活动ID", "string"), ("discount", "折扣力度", "string"), ("price", "活动价", "number")]),
    (r"素材|creative|创意", [("creative_id", "素材ID", "string"), ("type", "素材类型", "string"), ("url", "素材链接", "string")]),
]

def infer_fields(item):
    text = " ".join(str(item.get(k) or "") for k in ("工具定位", "场景描述", "支持功能", "输入"))
    fields, seen = [], set()
    # 按规则匹配内容字段（不把输入参数当输出字段，输入在「需要输入什么」区块单独展示）
    for pattern, specs in INFER_RULES:
        if re.search(pattern, text, re.I):
            for name, label, typ in specs:
                if name not in seen:
                    seen.add(name)
                    fields.append({"level": "预期输出", "name": name, "type": typ,
                                   "label": label, "note": "", "inferred": True})
            break
    if not fields:
        # 兜底：按数据域给通用预期字段
        domains = " ".join(item.get("_domains") or [item.get("数据域") or ""])
        if "商品" in domains:
            specs = [("item_id", "商品/内容ID", "string"), ("title", "标题", "string"),
                     ("url", "链接", "string"), ("metrics", "表现指标（销量/评分等）", "object")]
        elif "广告" in domains:
            specs = [("ad_id", "广告/素材ID", "string"), ("platform", "平台", "string"),
                     ("spend", "花费", "number"), ("impressions", "展示量", "integer")]
        elif "素材" in domains:
            specs = [("content_id", "内容ID", "string"), ("url", "内容链接", "string"),
                     ("views", "播放/浏览量", "integer"), ("engagement", "互动数据", "object")]
        elif "达人" in domains:
            specs = [("creator_id", "达人ID", "string"), ("name", "达人名称", "string"),
                     ("followers", "粉丝数", "integer")]
        else:
            specs = [("data", "结果数据", "object"), ("total", "结果总数", "integer")]
        for name, label, typ in specs:
            fields.append({"level": "预期输出", "name": name, "type": typ,
                           "label": label, "note": "", "inferred": True})
    return fields[:12]  # 限制数量，避免冗长

for item in data:
    parsed = parse_fields((item.get("输出") or "") + "\n" + (item.get("支持功能") or ""))
    item["_fields"] = parsed
    item["_inferred"] = False
    if not parsed:
        item["_fields"] = infer_fields(item)
        item["_inferred"] = bool(item["_fields"])
    dom = item.get("数据域") or ""
    parts = [p.strip() for p in re.split(r"[/、,，]", dom) if p.strip()]
    item["_domains"] = parts or ["其他"]
    item["_scope"] = "私域" if item.get("类型分类") in ("数仓数据", "算法") else "公域"
    item["_media"] = item.get("MCP名称") or "其他"
    if HIDE_SENSITIVE:
        for k in SENSITIVE_KEYS:
            item.pop(k, None)

DOMAIN_ORDER = ["商品", "广告", "素材", "达人", "短剧"]
all_domains = []
for it in data:
    for d in it["_domains"]:
        if d not in all_domains:
            all_domains.append(d)
for d in DOMAIN_ORDER:
    if d in all_domains:
        all_domains.remove(d)
        all_domains.insert(0, d)
DOMAIN_ORDER = [d for d in DOMAIN_ORDER if d in all_domains] + [d for d in all_domains if d not in DOMAIN_ORDER]

media_list = sorted({it["_media"] for it in data})
n_public = sum(1 for it in data if it["_scope"] == "公域")
n_private = len(data) - n_public

payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>数据能力地图 · MCP 数据获取能力全景</title>
<style>
:root{
  --navy:#0e2a5c; --navy2:#153b7a; --blue:#2563eb; --blue-soft:#eff5ff;
  --bg:#f4f7fb; --card:#ffffff; --ink:#1f2a44; --muted:#6b7891; --line:#e4eaf3;
  --public:#0f766e; --public-bg:#e6fffa; --private:#6b46c1; --private-bg:#f3ebff;
  --mix:#b45309; --mix-bg:#fff7e6; --shadow:0 6px 20px rgba(18,45,90,.07);
}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
  background:var(--bg);color:var(--ink);font-size:14px;line-height:1.6;-webkit-font-smoothing:antialiased}
a{color:var(--blue);text-decoration:none}
button{font-family:inherit;cursor:pointer}

/* 顶部导航 */
.topbar{height:60px;background:linear-gradient(90deg,var(--navy),var(--navy2));
  display:flex;align-items:center;gap:30px;padding:0 32px;color:#fff;position:sticky;top:0;z-index:50;
  box-shadow:0 2px 12px rgba(9,28,64,.25)}
.logo{display:flex;align-items:center;gap:10px;font-size:18px;font-weight:700;white-space:nowrap}
.logo .mark{width:28px;height:28px;border-radius:7px;background:linear-gradient(135deg,#4f8cff,#7c6bff);
  display:flex;align-items:center;justify-content:center;font-size:15px}
.nav{display:flex;gap:4px;height:100%;align-items:center}
.nav a{color:#cbd9f2;padding:8px 14px;border-radius:6px;font-size:14px}
.nav a.on,.nav a:hover{background:rgba(255,255,255,.13);color:#fff}
.topbar .spacer{flex:1}
.top-stat{font-size:12px;color:#bcd0f2;display:flex;gap:18px}
.top-stat b{color:#fff;font-size:15px}

/* Hero */
.hero{background:linear-gradient(135deg,#f7faff 0%,#eaf2ff 55%,#f3f0ff 100%);
  border-bottom:1px solid var(--line);padding:38px 32px 30px;text-align:center;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;inset:0;pointer-events:none;
  background-image:radial-gradient(#c9d8f5 1px,transparent 1px);background-size:22px 22px;opacity:.35}
.hero>*{position:relative;z-index:1}
.hero h1{font-size:28px;letter-spacing:.5px;color:var(--navy);margin-bottom:20px}
.searchbox{max-width:640px;margin:0 auto;display:flex;gap:8px}
.searchbox input{flex:1;height:46px;border:1px solid #cbd8ee;border-radius:8px;padding:0 16px;
  font-size:14px;background:#fff;outline:none;box-shadow:var(--shadow)}
.searchbox input:focus{border-color:var(--blue);box-shadow:0 0 0 3px rgba(37,99,235,.12)}
.searchbox button{height:46px;padding:0 26px;background:var(--blue);color:#fff;border:none;border-radius:8px;font-weight:600}
.searchbox button:hover{background:#1d4fd7}
.quick{margin-top:12px;color:var(--muted);font-size:12px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap}
.quick span{background:#fff;border:1px solid var(--line);padding:3px 10px;border-radius:20px;cursor:pointer}
.quick span:hover{border-color:var(--blue);color:var(--blue)}
.hero-stats{display:flex;gap:36px;justify-content:center;margin-top:24px}
.hero-stats div{min-width:70px}
.hero-stats b{display:block;font-size:24px;color:var(--navy)}
.hero-stats small{color:var(--muted);font-size:12px}

/* 说明：默认隐藏，hover 问号显示 */
.note-wrap{max-width:1440px;margin:14px auto 0;height:20px;position:relative;z-index:30}
.help-icon{position:absolute;right:34px;top:0;width:20px;height:20px;border-radius:50%;background:#dce6f6;
  color:#5b6b86;font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center;cursor:help}
.help-icon:hover{background:var(--blue);color:#fff}
.help-pop{display:none;position:absolute;right:0;top:28px;width:470px;background:#fff;border:1px solid var(--line);
  border-radius:10px;padding:16px 18px;box-shadow:0 10px 30px rgba(18,45,90,.16);color:var(--muted);font-size:12px;
  line-height:1.9;flex-direction:column;gap:4px}
.help-icon:hover .help-pop{display:flex}
.help-pop b{color:var(--ink);font-size:13px;margin-bottom:4px}

/* 布局 */
.wrap{max-width:1440px;margin:0 auto;padding:20px 32px 60px;display:flex;gap:22px;align-items:flex-start}
.side{width:224px;flex:none;background:var(--card);border:1px solid var(--line);border-radius:10px;
  padding:18px;position:sticky;top:78px;box-shadow:var(--shadow)}
.side h3{font-size:13px;color:var(--ink);margin-bottom:10px;display:flex;justify-content:space-between;align-items:center}
.side h3 button{background:none;border:none;color:var(--blue);font-size:12px}
.fgroup{margin-bottom:20px;padding-bottom:18px;border-bottom:1px dashed var(--line)}
.fgroup:last-child{border-bottom:none;margin-bottom:0;padding-bottom:0}
.fgroup .lbl{font-size:12px;color:var(--muted);margin-bottom:9px;font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{border:1px solid var(--line);background:#fff;color:var(--muted);padding:4px 11px;border-radius:18px;font-size:12px}
.chip.on{background:var(--blue-soft);border-color:var(--blue);color:var(--blue);font-weight:600}
.chip:hover{border-color:var(--blue)}
.side select{width:100%;height:34px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink);padding:0 8px;font-size:12px}
.main{flex:1;min-width:0}
.bar{display:flex;align-items:center;gap:10px;margin-bottom:16px}
.bar .tabs{display:flex;background:#fff;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.bar .tabs button{border:none;background:#fff;color:var(--muted);padding:8px 18px;font-size:13px}
.bar .tabs button.on{background:var(--navy);color:#fff;font-weight:600}
.bar .count{margin-left:auto;color:var(--muted);font-size:12px}

/* 地图视图 */
.domain{margin-bottom:26px}
.domain-hd{display:flex;align-items:center;gap:12px;margin-bottom:12px}
.domain-hd .bar-i{width:5px;height:22px;border-radius:3px;background:var(--blue)}
.domain-hd h2{font-size:18px;color:var(--navy)}
.domain-hd .num{background:var(--blue-soft);color:var(--blue);border-radius:14px;padding:2px 10px;font-size:12px;font-weight:600}
.domain-hd .desc{color:var(--muted);font-size:12px}
.media-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.mcard{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;
  box-shadow:var(--shadow);cursor:pointer;transition:.18s;position:relative;overflow:hidden;border-top:3px solid var(--blue)}
.mcard:hover{transform:translateY(-3px);box-shadow:0 12px 26px rgba(18,45,90,.13);border-color:#b9cdf0}
.mcard.private{border-top-color:var(--private)}
.mcard.mix{border-top-color:var(--mix)}
.mcard h4{font-size:16px;display:flex;align-items:center;gap:9px;color:var(--ink)}
.mcard .ave{width:30px;height:30px;border-radius:8px;color:#fff;display:flex;align-items:center;justify-content:center;
  font-size:12px;font-weight:700;flex:none}
.mcard .cnt{margin-left:auto;font-size:12px;color:var(--muted)}
.tags{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 10px}
.tag{font-size:11px;padding:2px 8px;border-radius:12px;background:#f1f5fa;color:#52627d}
.tag.public{background:var(--public-bg);color:var(--public)}
.tag.private{background:var(--private-bg);color:var(--private)}
.tag.mix{background:var(--mix-bg);color:var(--mix)}
.mcard .tools{font-size:12px;color:var(--muted);border-top:1px dashed var(--line);padding-top:9px}
.mcard .tools div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:3px}
.mcard .go{position:absolute;right:14px;bottom:12px;color:var(--blue);font-size:11px;opacity:0;transition:.18s}
.mcard:hover .go{opacity:1}

/* 列表视图 */
.table-wrap{background:#fff;border:1px solid var(--line);border-radius:10px;overflow-x:auto;box-shadow:var(--shadow)}
table{width:100%;border-collapse:collapse}
th{background:#f7f9fd;color:var(--muted);font-size:12px;text-align:left;padding:12px 14px;font-weight:600;white-space:nowrap}
td{padding:12px 14px;border-top:1px solid var(--line);font-size:13px;vertical-align:top}
#viewList td:nth-child(3),#viewList td:nth-child(4),#viewList td:nth-child(5){white-space:nowrap}
tr.row:hover{background:#f8fbff;cursor:pointer}
td .ttl{font-weight:600;color:var(--ink);margin-bottom:4px}
td .sc{color:var(--muted);font-size:12px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}

/* 详情子页面 */
.detail-page{min-height:100vh;background:var(--bg)}
.dp-head{background:linear-gradient(135deg,var(--navy),var(--navy2));color:#fff;padding:22px 32px 26px}
.dp-head-inner,.dp-inner{max-width:1240px;margin:0 auto}
.crumb{font-size:12px;color:#bcd0f2;margin-bottom:11px;height:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.crumb a{color:#bcd0f2;cursor:pointer}
.crumb a:hover{color:#fff;text-decoration:underline}
.dp-title-row{display:flex;gap:18px;align-items:flex-start}
.dp-title-row h1{font-size:23px;flex:1;line-height:1.45;font-weight:700;
  height:67px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.back-btn{background:rgba(255,255,255,.15);border:1px solid rgba(255,255,255,.35);color:#fff;
  padding:9px 15px;border-radius:7px;font-size:13px;white-space:nowrap}
.back-btn:hover{background:rgba(255,255,255,.28)}
.dp-head .meta{display:flex;gap:8px;flex-wrap:nowrap;margin-top:14px;height:25px;overflow:hidden}
.dp-head .meta span{background:rgba(255,255,255,.14);padding:4px 11px;border-radius:14px;font-size:12px}
/* 详情页左侧工具目录 */
.dp-layout{display:flex;gap:20px;align-items:flex-start}
.tool-nav{width:288px;flex:none;background:#fff;border:1px solid var(--line);border-radius:10px;
  padding:12px;position:sticky;top:116px;max-height:calc(100vh - 136px);overflow:auto;box-shadow:var(--shadow)}
.tool-nav .nav-title{font-size:12px;color:var(--muted);font-weight:600;padding:3px 5px 10px;
  border-bottom:1px solid var(--line);margin-bottom:9px;display:flex;justify-content:space-between}
.tool-nav button{display:block;width:100%;text-align:left;border:1px solid transparent;background:#f6f9fd;
  border-radius:7px;padding:9px 10px;font-size:12px;color:#52627d;margin-bottom:6px;line-height:1.5}
.tool-nav button b{color:var(--blue);margin-right:5px}
.tool-nav button .tt{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tool-nav button.on{background:var(--blue-soft);border-color:var(--blue);color:var(--blue);font-weight:600}
.tool-nav button.on b{color:var(--navy)}
.tool-nav button:hover:not(.on){background:#eaf1fc}
.dp-content{flex:1;min-width:0}
/* 详情页固定内容 Tab（放在右侧内容区顶部，只控制右侧内容） */
.dp-tabs{position:sticky;top:60px;z-index:40;background:#fff;border:1px solid var(--line);
  border-radius:9px 9px 0 0;box-shadow:0 3px 10px rgba(18,45,90,.06);margin-bottom:14px}
.dp-tabs .inner{display:flex;gap:6px;padding:9px 14px}
.dp-tabs button{border:1px solid transparent;background:#f4f7fb;color:#5b6b86;border-radius:7px;
  padding:7px 16px;font-size:13px}
.dp-tabs button.on{background:var(--navy);color:#fff;font-weight:600;border-color:var(--navy)}
.dp-tabs button:hover:not(.on){background:#e7eefb;color:var(--blue)}
.dw-pills{display:flex;gap:6px;flex-wrap:wrap}
.dw-pills button{border:1px solid var(--line);background:#fff;border-radius:16px;padding:5px 12px;font-size:12px;color:var(--muted)}
.dw-pills button.on{background:var(--blue);border-color:var(--blue);color:#fff;font-weight:600}
.dp-body{padding:24px 32px 60px}
.dp-body .block{padding:22px 24px}
.block{background:#fff;border:1px solid var(--line);border-radius:10px;padding:18px;margin-bottom:16px;box-shadow:var(--shadow)}
.block h3{font-size:15px;margin-bottom:12px;display:flex;align-items:center;gap:9px}
.block h3 i{width:4px;height:16px;border-radius:2px;display:inline-block;background:var(--blue)}
.block.data h3 i{background:var(--blue)}
.block.input h3 i{background:#0f9d58}
.block.route h3 i{background:#8b5cf6}
.block p{color:#3d4a63;font-size:13px;white-space:pre-wrap;word-break:break-word}
.args{display:flex;flex-direction:column;gap:10px}
.arg{border:1px solid var(--line);border-radius:8px;padding:10px 12px;background:#fbfdff}
.arg .n{font-weight:700;color:var(--ink);font-size:13px}
.arg .req{font-size:11px;padding:1px 7px;border-radius:10px;margin-left:8px}
.arg .req.y{background:#ffe8e8;color:#c0392b}
.arg .req.n{background:#eef2f7;color:#7a879c}
.arg .mt{font-size:11px;color:#8b5cf6;margin-left:6px}
.arg .d{color:#52627d;font-size:12px;margin-top:5px;white-space:pre-wrap}
.kv{display:grid;grid-template-columns:120px 1fr;gap:8px 12px;font-size:12px}
.kv .k{color:var(--muted)}
.kv .v{color:var(--ink);word-break:break-word}
.linkbtn{display:inline-flex;align-items:center;gap:5px;background:var(--blue-soft);color:var(--blue);
  padding:6px 12px;border-radius:6px;font-size:12px;border:1px solid #d5e4ff}
.linkbtn:hover{background:#dfeaff}
/* 字段表格 */
.ftbl{width:100%;border-collapse:collapse;font-size:12px;margin-top:6px}
.ftbl th{background:#eef3fb;color:#5b6b86;padding:8px 10px;text-align:left;font-weight:600;border:1px solid #dfe7f2;white-space:nowrap}
.ftbl td{padding:7px 10px;border:1px solid #e6ecf5;vertical-align:top;color:#3d4a63}
.ftbl tr:nth-child(even) td{background:#fafcff}
.ftbl code{background:#f0f4fa;color:#1d4ed8;padding:1px 5px;border-radius:4px;font-size:11px}
.ftbl .lvl{color:#8b5cf6;font-size:11px;white-space:nowrap}
.ftbl .typ{color:#0f766e;font-size:11px;font-weight:600;white-space:nowrap}
.ftbl .note-txt{color:#8a95a8;font-size:11px}
.ftbl .inf{background:#fff7e6;color:#b45309;font-size:10px;padding:1px 6px;border-radius:8px;margin-left:5px}
.ftbl tr.inferred td{background:#fffdf8}
.ftbl-wrap{max-height:340px;overflow:auto;border-radius:8px;border:1px solid #e6ecf5}
.no-fields{background:#fbfdff;border:1px dashed var(--line);border-radius:8px;padding:12px;color:#52627d;font-size:12px}
.src-tag{display:inline-block;font-size:11px;padding:3px 9px;border-radius:10px;margin:6px 0 8px}
.src-tag.real{background:#e6fffa;color:#0f766e}
.src-tag.infer{background:#fff7e6;color:#b45309}
.hint{color:var(--muted);font-size:12px;margin-top:8px}
.empty{padding:50px;text-align:center;color:var(--muted);background:#fff;border:1px dashed var(--line);border-radius:10px}
@media(max-width:980px){.side{display:none}.wrap{padding:16px}.hero{padding:26px 16px}.hero-stats{gap:18px}.top-stat{display:none}}
@media(max-width:760px){.dp-layout{flex-direction:column}.tool-nav{width:100%;position:static;max-height:none}.dp-tabs .inner{padding:9px 10px}}
</style>
</head>
<body>

<header class="topbar">
  <div class="logo">数据能力地图</div>
  <nav class="nav">
    <a href="#top" class="on">数据地图</a>
    <a href="#" id="navList">工具清单</a>
  </nav>
  <div class="spacer"></div>
  <div class="top-stat">
    <span>工具 <b>__N_TOTAL__</b></span>
    <span>媒体 <b>__N_MEDIA__</b></span>
    <span>公域 <b>__N_PUBLIC__</b></span>
    <span>私域 <b>__N_PRIVATE__</b></span>
  </div>
</header>

<section class="hero" id="top">
  <h1>数据能力地图</h1>
  <div class="searchbox">
    <input id="kw" placeholder="搜索工具、媒体、场景，例如：Amazon 商品、TikTok 评论、广告基准…">
    <button id="searchBtn">搜索</button>
  </div>
  <div class="quick">
    <span data-kw="Amazon">Amazon</span><span data-kw="广告">广告</span>
    <span data-kw="评论">评论</span><span data-kw="TikTok">TikTok</span><span data-kw="基准">广告基准</span>
  </div>
  <div class="hero-stats">
    <div><b>__N_TOTAL__</b><small>数据获取工具</small></div>
    <div><b>__N_DOMAINS__</b><small>数据域</small></div>
    <div><b>__N_MEDIA__</b><small>数据来源</small></div>
    <div><b>__N_PUBLIC__</b><small>公域能力</small></div>
    <div><b>__N_PRIVATE__</b><small>私域能力</small></div>
  </div>
</section>

<div class="note-wrap">
  <span class="help-icon">?<span class="help-pop">
    <b>阅读说明</b>
    <span>数据域：按「商品 / 广告 / 素材 / 达人 / 短剧」归类，复合域（如 广告/素材）会同时出现在多个域</span>
    <span>公域 = 外部平台/站点采集（外部工具、内部工具）</span>
    <span>私域 = 内部数仓 / 知识库（数仓数据、算法）</span>
    <span>点击任意模块查看能力的数据字段</span>
  </span></span>
</div>

<div class="wrap">
  <aside class="side">
    <div class="fgroup">
      <h3>筛选 <button id="reset">重置</button></h3>
    </div>
    <div class="fgroup">
      <div class="lbl">数据域（可多选）</div>
      <div class="chips" id="fDomains"></div>
    </div>
    <div class="fgroup">
      <div class="lbl">公域 / 私域</div>
      <div class="chips" id="fScope">
        <button class="chip on" data-v="全部">全部</button>
        <button class="chip" data-v="公域">公域</button>
        <button class="chip" data-v="私域">私域</button>
      </div>
    </div>
    <div class="fgroup">
      <div class="lbl">数据来源 / 媒体</div>
      <select id="fMedia"><option value="">全部来源</option>__MEDIA_OPTIONS__</select>
    </div>
    <div class="fgroup">
      <div class="lbl">类型分类</div>
      <select id="fType"><option value="">全部类型</option>
        <option>数仓数据</option><option>外部工具</option><option>内部工具</option><option>算法</option></select>
    </div>
  </aside>

  <main class="main">
    <div class="bar">
      <div class="tabs">
        <button id="tabMap" class="on">地图视图</button>
        <button id="tabList">清单视图</button>
      </div>
      <div class="count" id="count"></div>
    </div>
    <div id="viewMap"></div>
    <div id="viewList" style="display:none"></div>
  </main>
</div>

<!-- 详情子页面（全屏） -->
<div class="detail-page" id="detailPage" style="display:none">
  <div class="dp-head">
    <div class="dp-head-inner">
      <div class="crumb"><a id="backTop">数据地图</a> / <span id="crumbDomain"></span> / <span id="crumbMedia"></span> / 工具详情</div>
      <div class="dp-title-row"><h1 id="dwTitle"></h1><button class="back-btn" id="dwClose">返回数据地图</button></div>
      <div class="meta" id="dwMeta"></div>
    </div>
  </div>
  <div class="dp-body"><div class="dp-inner dp-layout">
    <aside class="tool-nav" id="toolNav"></aside>
    <div class="dp-content">
      <div class="dp-tabs"><div class="inner" id="dwTabs"></div></div>
      <div id="dwBody"></div>
    </div>
  </div></div>
</div>

<script>
const DATA = __DATA__;
const DOMAIN_ORDER = __DOMAIN_ORDER__;
const state = {kw:'', domains:new Set(), scope:'全部', media:'', type:'', view:'map', cur:null};
const $ = s => document.querySelector(s);
const esc = s => String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ---------- 筛选 ---------- */
function filtered(){
  const kw = state.kw.trim().toLowerCase();
  return DATA.filter(it=>{
    if(state.domains.size && !it._domains.some(d=>state.domains.has(d))) return false;
    if(state.scope!=='全部' && it._scope!==state.scope) return false;
    if(state.media && it._media!==state.media) return false;
    if(state.type && it['类型分类']!==state.type) return false;
    if(kw){
      const hay = [it['MCP名称'],it['工具定位'],it['支持功能'],it['场景描述'],it['输入'],it['输出'],it['数据域'],it['类型分类']].join(' ').toLowerCase();
      if(!hay.includes(kw)) return false;
    }
    return true;
  });
}
function color(s){let h=0;for(const c of s)h=c.charCodeAt(0)+((h<<5)-h);const hue=Math.abs(h)%360;return `hsl(${hue},62%,48%)`;}
function scopeTag(it){
  const hasPub=it._scope==='公域', hasPri=it._scope==='私域';
  const cls=hasPub?'public':'private', txt=hasPub?'公域':'私域';
  return `<span class="tag ${cls}">${txt}</span>`;
}

/* ---------- 渲染 ---------- */
function render(){
  const list = filtered();
  $('#count').textContent = `当前显示 ${list.length} / ${DATA.length} 个工具`;
  state.view==='map' ? renderMap(list) : renderList(list);
}
const domDesc = {
  '商品':'选品、商品榜单、商品详情与竞品分析',
  '广告':'广告投放基准、竞品广告与投放表现',
  '素材':'创意素材、热门内容与视频/图文趋势',
  '达人':'达人榜单、达人表现与内容合作'
};
function renderMap(list){
  const byDomain = {};
  list.forEach(it=>it._domains.forEach(d=>{(byDomain[d]=byDomain[d]||[]).push(it);}));
  const order = DOMAIN_ORDER.filter(d=>byDomain[d]);
  Object.keys(byDomain).forEach(d=>{if(!order.includes(d))order.push(d);});
  if(!order.length){$('#viewMap').innerHTML='<div class="empty">没有符合条件的工具，试试调整筛选或搜索词。</div>';return;}
  $('#viewMap').innerHTML = `<div id="domains">`+order.map(d=>{
    const items=byDomain[d];
    const byMedia={};items.forEach(it=>{(byMedia[it._media]=byMedia[it._media]||[]).push(it);});
    const mediaNames=Object.keys(byMedia).sort((a,b)=>byMedia[b].length-byMedia[a].length);
    return `<section class="domain">
      <div class="domain-hd"><span class="bar-i"></span><h2>${esc(d)}</h2>
        <span class="num">${items.length} 个能力 · ${mediaNames.length} 个来源</span>
        <span class="desc">${esc(domDesc[d]||'')}</span></div>
      <div class="media-grid">`+mediaNames.map(m=>{
        const arr=byMedia[m];
        const scopes=new Set(arr.map(x=>x._scope));
        const sc=scopes.size>1?'mix':(arr[0]._scope==='公域'?'public':'private');
        const scTxt=sc==='mix'?'公域+私域':(sc==='public'?'公域':'私域');
        const doms=[...new Set(arr.flatMap(x=>x._domains))].filter(x=>x!==d);
        return `<div class="mcard ${sc==='mix'?'mix':(sc==='private'?'private':'')}" data-media="${esc(m)}" data-domain="${esc(d)}">
          <h4><span class="ave" style="background:${color(m)}">${esc(m.slice(0,2).toUpperCase())}</span>${esc(m)}
            <span class="cnt">${arr.length} 个</span></h4>
          <div class="tags"><span class="tag ${sc}">${scTxt}</span>
            ${doms.slice(0,3).map(x=>`<span class="tag">${esc(x)}</span>`).join('')}</div>
          <div class="tools">${arr.slice(0,3).map(x=>`<div>· ${esc((x['工具定位']||'').slice(0,34))}…</div>`).join('')}
            ${arr.length>3?`<div style="color:var(--blue)">+ 还有 ${arr.length-3} 个能力</div>`:''}</div>
          <span class="go">查看详情</span></div>`;
      }).join('')+`</div></section>`;
  }).join('')+`</div>`;
  document.querySelectorAll('.mcard').forEach(el=>el.onclick=()=>openGroup(el.dataset.media,el.dataset.domain));
}
function renderList(list){
  if(!list.length){$('#viewList').innerHTML='<div class="empty">没有符合条件的工具。</div>';return;}
  $('#viewList').innerHTML=`<div class="table-wrap"><table><thead><tr>
    <th style="width:30%">能力 / 工具</th><th>数据来源</th><th>数据域</th><th>属性</th><th>类型</th><th>场景</th></tr></thead><tbody>`+
    list.map((it,i)=>`<tr class="row" data-i="${DATA.indexOf(it)}">
      <td><div class="ttl">${esc((it['工具定位']||'').slice(0,60))}${(it['工具定位']||'').length>60?'…':''}</div>
        <div style="font-size:11px;color:#8b97ab">${esc(it['MCP名称'])} · ${esc((it['输入']||'').split('\n')[0].slice(0,42))}</div></td>
      <td>${esc(it['MCP名称'])}</td><td>${it._domains.map(esc).join(' / ')}</td>
      <td>${scopeTag(it)}</td><td>${esc(it['类型分类'])}</td>
      <td><div class="sc">${esc(it['场景描述']||'')}</div></td></tr>`).join('')+`</tbody></table></div>`;
  document.querySelectorAll('#viewList .row').forEach(el=>el.onclick=()=>openOne(+el.dataset.i));
}

/* ---------- 详情抽屉 ---------- */
function openGroup(media, domain){
  let arr=filtered().filter(it=>it._media===media && it._domains.includes(domain));
  if(!arr.length) arr=DATA.filter(it=>it._media===media && it._domains.includes(domain));
  state.crumbDomain=domain;state.crumbMedia=media;
  if(arr.length===1){openOne(DATA.indexOf(arr[0]));return;}
  state.group=arr.map(x=>DATA.indexOf(x));state.cur=state.group[0];
  renderDrawer();
}
function openOne(i){
  const it=DATA[i];
  if(!state.crumbDomain)state.crumbDomain=it._domains[0];
  if(!state.crumbMedia)state.crumbMedia=it._media;
  state.group=[i];state.cur=i;renderDrawer();
}
function parseArgs(text){
  if(!text)return [];
  return String(text).split(/\n+/).map(l=>l.trim()).filter(Boolean).map(line=>{
    let m=line.match(/^([^（(]+)[（(]([^）)]*)[）)]\s*[:：]\s*(.*)$/);
    if(m)return {n:m[1].trim(),mt:m[2].trim(),d:m[3].trim()};
    m=line.match(/^([^:：]+)[:：]\s*(.*)$/);
    if(m)return {n:m[1].trim(),mt:'',d:m[2].trim()};
    return {n:'',mt:'',d:line};
  });
}
function linkify(s){
  s=esc(s);
  return s.replace(/(https?:\/\/[^\s<]+)/g,'<a href="$1" target="_blank" rel="noopener">$1</a>');
}
function renderDrawer(){
  const it=DATA[state.cur];if(!it)return;
  $('#crumbDomain').textContent=state.crumbDomain||it._domains[0];
  $('#crumbMedia').textContent=state.crumbMedia||it._media;
  const fullTitle=it['工具定位']||it['MCP名称']||'';
  $('#dwTitle').textContent=fullTitle.slice(0,110);
  $('#dwTitle').title=fullTitle;
  const sc=it._scope==='公域'?'public':'private';
  $('#dwMeta').innerHTML=`<span>${esc(it['MCP名称'])}</span><span>数据域：${it._domains.map(esc).join(' / ')}</span>
    <span class="${sc}">${it._scope}</span><span>${esc(it['类型分类'])}</span>
    <span>能力归属：${esc(it['能力归属']||'—')}</span>`;
  const grp=state.group||[];
  $('#toolNav').innerHTML=`<div class="nav-title"><span>工具目录</span><span>${grp.length} 个</span></div>`+
    grp.map((idx,k)=>{
      const raw=DATA[idx]['工具定位']||DATA[idx]['MCP名称']||'';
      return `<button class="${idx===state.cur?'on':''}" data-i="${idx}" title="${esc(raw)}">
        <b>${String(k+1).padStart(2,'0')}</b><span class="tt">${esc(raw)}</span></button>`;
    }).join('');
  document.querySelectorAll('#toolNav button').forEach(b=>b.onclick=()=>{state.cur=+b.dataset.i;renderDrawer();});

  const args=parseArgs(it['输入']);
  const argHtml=args.length?`<div class="args">`+args.map(a=>{
    const req=/是/.test(a.mt)&&!/否/.test(a.mt);
    return `<div class="arg"><div><span class="n">${esc(a.n||'参数')}</span>
      <span class="req ${req?'y':'n'}">${req?'必填':'可选'}</span>${a.mt?`<span class="mt">${esc(a.mt)}</span>`:''}</div>
      <div class="d">${esc(a.d)}</div></div>`;}).join('')+`</div>`
    :`<p>${esc(it['输入']||'暂无输入说明')}</p>`;

  const fields=it['_fields']||[];
  const inferred=!!it['_inferred'];
  const srcTag=`<span class="src-tag ${inferred?'infer':'real'}">${inferred
    ?'推断字段（源表未给输出结构，依据工具描述推测，仅供参考）'
    :'原始字段（从工具输出说明中提取）'}</span>`;
  const fieldTable=fields.length?srcTag+`<div class="ftbl-wrap"><table class="ftbl"><thead><tr>
      <th style="width:24%">字段名</th><th style="width:13%">类型</th><th style="width:33%">中文名 / 含义</th><th style="width:15%">所属层级</th><th>备注</th>
    </tr></thead><tbody>`+fields.map(f=>`<tr class="${f.inferred?'inferred':''}">
      <td><code>${esc(f.name)}</code>${f.inferred?'<span class="inf">推断</span>':''}</td>
      <td class="typ">${esc(f.type)}</td>
      <td>${esc(f.label)}</td><td class="lvl">${esc(f.level)}</td>
      <td class="note-txt">${esc(f.note)}</td></tr>`).join('')+`</tbody></table></div>
      <div class="hint">共 ${fields.length} 个字段${inferred?' · 推断字段仅供选字段时参考，实际返回以 MCP 响应为准':' · 完整结构以 MCP 实际响应为准；部分字段含义按字段名补全'}</div>`
    :`<div class="no-fields"><b style="color:var(--mix)">原始能力清单未提供输出字段，且工具描述不足以推断</b>。原文：<br>${esc((it['输出']||it['工具定位']||'—').slice(0,400))}</div>`;
  const hasDw=it['对应数仓接口']&&it['对应数仓接口']!=='—';
  const tab=state.detailTab||'data';
  const TABS = __TABS__;
  const curTab = TABS.some(t=>t[0]===tab)?tab:TABS[0][0];
  $('#dwTabs').innerHTML=TABS
    .map(([k,label])=>`<button class="${k===curTab?'on':''}" data-tab="${k}">${label}</button>`).join('');
  const extraBlocks = __EXTRA_BLOCKS__;
  $('#dwBody').innerHTML=`
    <div class="block data" id="secData" style="display:${curTab==='data'?'':'none'}"><h3><i></i>这个能力能获取什么数据</h3>
      <p style="font-weight:600;color:var(--navy);margin-bottom:6px">${esc(it['场景描述']||'')}</p>
      <p style="margin-bottom:10px">${esc(it['工具定位']||'')}</p>
      ${fieldTable}
    </div>`+extraBlocks;
  // 绑定内容 Tab 切换
  document.querySelectorAll('#dwTabs button').forEach(b=>b.onclick=()=>{
    state.detailTab=b.dataset.tab;
    document.querySelectorAll('#dwTabs button').forEach(x=>x.classList.toggle('on',x===b));
    ['data','input','route'].forEach(k=>{
      const el=document.getElementById('sec'+k.charAt(0).toUpperCase()+k.slice(1));
      if(el)el.style.display=(k===state.detailTab)?'':'none';
    });
  });
  // 切换到详情子页面：隐藏地图主页区域
  $('.hero').style.display='none';$('.note-wrap').style.display='none';$('.wrap').style.display='none';
  $('#detailPage').style.display='';
  window.scrollTo(0,0);
}
function closeDrawer(){
  $('#detailPage').style.display='none';
  $('.hero').style.display='';$('.note-wrap').style.display='';$('.wrap').style.display='';
  state.crumbDomain='';state.crumbMedia='';
  window.scrollTo(0,0);
}

/* ---------- 事件 ---------- */
$('#fDomains').innerHTML=DOMAIN_ORDER.map(d=>`<button class="chip" data-v="${esc(d)}">${esc(d)}</button>`).join('');
document.querySelectorAll('#fDomains .chip').forEach(b=>b.onclick=()=>{
  const v=b.dataset.v;if(state.domains.has(v))state.domains.delete(v);else state.domains.add(v);
  b.classList.toggle('on');render();});
document.querySelectorAll('#fScope .chip').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('#fScope .chip').forEach(x=>x.classList.remove('on'));b.classList.add('on');
  state.scope=b.dataset.v;render();});
$('#fMedia').onchange=e=>{state.media=e.target.value;render();};
$('#fType').onchange=e=>{state.type=e.target.value;render();};
$('#reset').onclick=()=>{
  state.kw='';state.domains.clear();state.scope='全部';state.media='';state.type='';
  $('#kw').value='';$('#fMedia').value='';$('#fType').value='';
  document.querySelectorAll('.chip').forEach(x=>x.classList.remove('on'));
  document.querySelector('#fScope .chip').classList.add('on');render();};
$('#kw').oninput=e=>{state.kw=e.target.value;render();};
$('#searchBtn').onclick=()=>{state.kw=$('#kw').value;render();};
document.querySelectorAll('.quick span').forEach(s=>s.onclick=()=>{$('#kw').value=s.dataset.kw;state.kw=s.dataset.kw;render();});
$('#tabMap').onclick=()=>{state.view='map';$('#tabMap').classList.add('on');$('#tabList').classList.remove('on');
  $('#viewMap').style.display='';$('#viewList').style.display='none';render();};
$('#tabList').onclick=()=>{state.view='list';$('#tabList').classList.add('on');$('#tabMap').classList.remove('on');
  $('#viewList').style.display='';$('#viewMap').style.display='none';render();};
$('#navList').onclick=e=>{
  e.preventDefault();
  if($('#detailPage').style.display!=='none')closeDrawer();
  $('#tabList').click();document.querySelector('.wrap').scrollIntoView();
};
$('#dwClose').onclick=closeDrawer;$('#backTop').onclick=closeDrawer;
document.querySelector('.nav a').onclick=e=>{e.preventDefault();closeDrawer();};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#detailPage').style.display!=='none')closeDrawer();});
render();
</script>
</body>
</html>'''

if HIDE_SENSITIVE:
    tabs_js = "[['data','数据字段']]"
    extra_blocks_js = "''"
else:
    tabs_js = "[['data','数据字段'],['input','请求参数'],['route','接口与归属']]"
    extra_blocks_js = r'''`
    <div class="block input" id="secInput" style="display:${curTab==='input'?'':'none'}"><h3><i></i>需要输入什么才能获取</h3>
      ${argHtml}
      <div class="hint">调用建议：${esc(it['调用建议']||'—')}</div>
    </div>
    <div class="block route" id="secRoute" style="display:${curTab==='route'?'':'none'}"><h3><i></i>接口与归属</h3>
      <div class="kv">
        <div class="k">MCP 路由地址</div><div class="v"><code>${esc(it['路由地址']||'—')}</code></div>
        <div class="k">数据域</div><div class="v">${it._domains.map(esc).join(' / ')}</div>
        <div class="k">类型分类</div><div class="v">${esc(it['类型分类']||'—')}</div>
        <div class="k">公域 / 私域</div><div class="v">${it._scope}${it._scope==='私域'?'（内部数仓 / 知识库）':'（外部平台采集）'}</div>
        <div class="k">对应数仓接口</div><div class="v">${hasDw?esc(it['对应数仓接口']):'—'}</div>
        <div class="k">数仓能力是否满足</div><div class="v">${esc(it['现有数仓能力是否满足']||'—')}</div>
        <div class="k">采集能力</div><div class="v">${esc(it['是否有采集能力']||'—')}${it['是否有可替代的采集能力']?' / 可替代：'+esc(it['是否有可替代的采集能力']):''}</div>
        <div class="k">依据文档/接口/表</div><div class="v">${linkify(it['依据文档/接口/表']||'—')}</div>
      </div>
      ${it['接口文档']&&it['接口文档']!=='—'?`<div style="margin-top:14px"><a class="linkbtn" href="${(it['接口文档'].match(/https?:\/\/\S+/)||['#'])[0]}" target="_blank" rel="noopener">查看接口文档</a></div>`:''}
    </div>`'''

HTML = (HTML.replace('__DATA__', payload)
        .replace('__TABS__', tabs_js)
        .replace('__EXTRA_BLOCKS__', extra_blocks_js)
        .replace('__DOMAIN_ORDER__', json.dumps(DOMAIN_ORDER, ensure_ascii=False))
        .replace('__MEDIA_OPTIONS__', ''.join(f'<option>{m}</option>' for m in media_list))
        .replace('__N_TOTAL__', str(len(data)))
        .replace('__N_MEDIA__', str(len(media_list)))
        .replace('__N_DOMAINS__', str(len(DOMAIN_ORDER)))
        .replace('__N_PUBLIC__', str(n_public))
        .replace('__N_PRIVATE__', str(n_private)))

with open(OUT, "w", encoding="utf-8") as f:
    f.write(HTML)
print("生成成功:", OUT)
print("大小: %.1f KB" % (os.path.getsize(OUT)/1024))
print("工具:", len(data), "| 媒体:", len(media_list), "| 数据域:", DOMAIN_ORDER, "| 公:", n_public, "| 私:", n_private)
