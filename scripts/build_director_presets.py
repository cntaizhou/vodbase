"""Write original Qianmu director, camera-light, and aesthetic presets. Repeatable."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRESETS = ROOT / "presets"
DIRECTOR_DIR = PRESETS / "director"
CAMERA_DIR = PRESETS / "camera-light"
AESTHETIC_DIR = PRESETS / "aesthetic"
RULES_DIR = PRESETS / "rules"


def _dump(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


DIRECTORS = [
    {
        "id": "quiet-observe",
        "nameZh": "静距旁观",
        "nameEn": "Quiet distance",
        "mechanism": "镜头站在生活外面看，动作自己发生，不急着推近解释。",
        "dims": {
            "构图": ["人物常留在画面一侧，环境比脸更大", "门框窗框把人框在日常空间里"],
            "光": ["光从现场原有窗户或灯来，不另造戏剧光"],
            "色": ["颜色接近现场本色，饱和度偏低"],
            "机位": ["机位偏低或平视，人与空间一起入画"],
            "运动": ["固定机位为主，必要时缓慢跟拍"],
            "质感": ["皮肤和衣料保持生活磨损，不磨成广告光滑"],
        },
        "fit": "家庭、街巷、等待、日常对话",
        "unfit": "需要强卖点特写的产品广告",
        "forbid": ["突然推到大特写喊卖点", "把日常空间打成舞台追光"],
        "similar": ["soft-daylight", "street-leftover"],
    },
    {
        "id": "neon-linger",
        "nameZh": "夜色停留",
        "nameEn": "Night linger",
        "mechanism": "夜色里让人物停在光斑边缘，情绪靠停留和色块，不靠对白说明。",
        "dims": {
            "构图": ["人物贴近画面边缘或玻璃反光", "前景常有一层虚化的灯或雨"],
            "光": ["彩色招牌光和室内暖光同时在脸上打架"],
            "色": ["青绿与暖橙并置，阴影偏深"],
            "机位": ["近景停留，脸不完全居中"],
            "运动": ["缓慢推镜头或几乎不动的停留"],
            "质感": ["夜雾、湿地面反光、轻微颗粒"],
        },
        "fit": "都市夜、错过、等待、社媒近距人像",
        "unfit": "白天产品说明书式展示",
        "forbid": ["把夜景打成均匀日光", "画面里堆可读招牌字"],
        "similar": ["cool-city", "soft-portrait"],
    },
    {
        "id": "family-interior",
        "nameZh": "室内温声",
        "nameEn": "Warm interior",
        "mechanism": "人在桌边和厨房里说话，镜头跟着呼吸，不把家拍成布景。",
        "dims": {
            "构图": ["桌面、碗筷和人的手同框", "坐姿高度看人"],
            "光": ["窗光加室内暖灯，脸上有柔和过渡"],
            "色": ["木色、米白、食物本色"],
            "机位": ["中近景为主，偶尔看手和物件"],
            "运动": ["固定或极慢推镜头"],
            "质感": ["布、木头、热气都看得见纹理"],
        },
        "fit": "家庭、饮食、和解、生活广告",
        "unfit": "高空航拍和冷峻科幻空间",
        "forbid": ["把厨房打成纯白无影棚", "人物突然变成海报站姿"],
        "similar": ["quiet-observe", "plain-life"],
    },
    {
        "id": "restrain-frame",
        "nameZh": "克制方正",
        "nameEn": "Restrained frame",
        "mechanism": "情绪压在构图里，人物动作小，画面干净，留给观众自己看。",
        "dims": {
            "构图": ["人物居中或严格三分，背景简洁"],
            "光": ["主光方向清楚，阴影不过分表演"],
            "色": ["克制的中间调，不突然跳色"],
            "机位": ["平视为主，少用夸张倾斜"],
            "运动": ["固定机位，必要时缓慢推镜头"],
            "质感": ["干净但不塑料，皮肤保留真实"],
        },
        "fit": "剧情转折、克制告白、企业人物片",
        "unfit": "狂欢、手持混乱的现场",
        "forbid": ["无意义晃动", "同一场戏里突然换成霓虹夜色"],
        "similar": ["symmetry-cold", "soft-daylight"],
    },
    {
        "id": "color-rite",
        "nameZh": "色块仪式",
        "nameEn": "Color rite",
        "mechanism": "用大色块和队列把场面立起来，人像仪式里的一块颜色。",
        "dims": {
            "构图": ["对称队列、大面积同色服装或墙面", "人物常正面或正侧"],
            "光": ["硬朗主光，色块边缘清楚"],
            "色": ["红、金、黑等大色块对比"],
            "机位": ["全景看队列，再切局部色块"],
            "运动": ["缓慢横移或固定"],
            "质感": ["织物和漆面颜色饱和、边缘干净"],
        },
        "fit": "仪式、古风场面、品牌色强烈的宣传",
        "unfit": "低饱和纪实街拍",
        "forbid": ["把大色块拍成灰扑扑的生活片", "画面出现可读匾额文字"],
        "similar": ["ink-east", "product-clean"],
    },
    {
        "id": "street-leftover",
        "nameZh": "街巷余温",
        "nameEn": "Street leftover",
        "mechanism": "拍还没被收拾干净的街道和人，镜头像路过，不替现场摆拍。",
        "dims": {
            "构图": ["人走在真实街巷里，招牌只作色块不当文字"],
            "光": ["现场混合光，允许局部脏和暗"],
            "色": ["灰绿、土黄、旧墙本色"],
            "机位": ["肩高跟拍或路边固定"],
            "运动": ["跟拍或手持轻晃"],
            "质感": ["墙皮、灰尘、旧衣服都保留"],
        },
        "fit": "纪实、城市更新、普通人肖像",
        "unfit": "高调美妆特写",
        "forbid": ["把旧街修成崭新广告棚", "让路牌文字清楚可读"],
        "similar": ["quiet-observe", "handheld-near"],
    },
    {
        "id": "clear-scale",
        "nameZh": "清楚大空间",
        "nameEn": "Clear large space",
        "mechanism": "先让人看清空间尺度，再让人物在里面做决定。",
        "dims": {
            "构图": ["人物小，建筑或地形大", "地平线和结构线清楚"],
            "光": ["冷而清楚的主光，空间层次分明"],
            "色": ["冷静的蓝灰与少量暖点"],
            "机位": ["远景交代空间，再接到中景"],
            "运动": ["缓慢升镜头或固定大全景"],
            "质感": ["金属、玻璃、石材边缘清楚"],
        },
        "fit": "科幻、城市远望、企业规模感",
        "unfit": "贴脸自拍和手部微距",
        "forbid": ["大空间里突然改成暖黄家庭光", "用模糊遮住该看清的结构"],
        "similar": ["vast-quiet", "symmetry-cold"],
    },
    {
        "id": "gaze-control",
        "nameZh": "目光控制",
        "nameEn": "Controlled gaze",
        "mechanism": "谁在看、看向哪里，比动作本身更重要。画面替观众安排视线。",
        "dims": {
            "构图": ["视线方向留出空间，门缝和窗后常有信息"],
            "光": ["一侧脸亮、一侧脸藏，制造未说完的感觉"],
            "色": ["对比清楚，暗部保留形状"],
            "机位": ["过肩、门缝、主观靠近"],
            "运动": ["缓慢推镜头靠近被看的人或物"],
            "质感": ["边缘清楚，关键物件对焦实"],
        },
        "fit": "悬念、发现、窥看、产品揭晓前",
        "unfit": "轻松自拍 vlog",
        "forbid": ["把悬念拍成均匀明亮的说明片", "关键物件被挡死却不交代"],
        "similar": ["restrain-frame", "low-key-shadow"],
    },
    {
        "id": "symmetry-cold",
        "nameZh": "对称冷序",
        "nameEn": "Cold symmetry",
        "mechanism": "画面像被尺子量过，秩序本身就是情绪。",
        "dims": {
            "构图": ["严格对称，人物站在中轴"],
            "光": ["均匀而冷的顶光或正面光"],
            "色": ["低饱和，冷白与深灰"],
            "机位": ["正面平视，几乎不倾斜"],
            "运动": ["固定，或沿中轴缓慢推镜头"],
            "质感": ["表面干净，重复图案清楚"],
        },
        "fit": "制度空间、实验室、冷静旁白",
        "unfit": "手持街头和暖色家庭戏",
        "forbid": ["突然打破对称却不给理由", "把冷空间改成霓虹夜店"],
        "similar": ["clear-scale", "restrain-frame"],
    },
    {
        "id": "water-time",
        "nameZh": "水与时间",
        "nameEn": "Water and time",
        "mechanism": "让自然物自己走完一段时间，人只是时间里的一部分。",
        "dims": {
            "构图": ["水面、雾、风中的树占画面大半"],
            "光": ["散射天光，少硬影"],
            "色": ["湿润的绿、灰、土色"],
            "机位": ["远一点看人和自然的关系"],
            "运动": ["固定长观察，或极慢横移"],
            "质感": ["水纹、雾气、湿衣料看得见"],
        },
        "fit": "自然、等待、哲思空镜",
        "unfit": "快节奏带货口播",
        "forbid": ["把自然空镜切成产品闪切", "给水面加上可读字幕"],
        "similar": ["quiet-observe", "plain-life"],
    },
    {
        "id": "low-sit",
        "nameZh": "低机位坐视",
        "nameEn": "Low seated view",
        "mechanism": "像坐在榻上平看屋里的人，门框一层层套进去。",
        "dims": {
            "构图": ["低机位，门框和隔断形成套层", "人坐着说话"],
            "光": ["室内均匀日光，少戏剧阴影"],
            "色": ["木色、纸色、衣物本色"],
            "机位": ["接近坐姿高度，正面或正侧"],
            "运动": ["几乎固定"],
            "质感": ["榻榻米或地板纹理清楚，纸面保持素面"],
        },
        "fit": "室内对话、家庭、安静日常",
        "unfit": "航拍和剧烈动作",
        "forbid": ["突然升高成俯拍监控", "纸门或信纸上出现字"],
        "similar": ["family-interior", "quiet-observe"],
    },
    {
        "id": "weather-group",
        "nameZh": "风雨群像",
        "nameEn": "Weather and group",
        "mechanism": "天气和人群一起动，单个人被放进更大的力里。",
        "dims": {
            "构图": ["人群层次清楚，前景有雨、旗或尘"],
            "光": ["天气光：阴云、逆光雨丝、尘土里的光束"],
            "色": ["天气决定主色，人物服装作点缀"],
            "机位": ["中全景看队列和动作方向"],
            "运动": ["跟拍人群或升镜头看队形"],
            "质感": ["雨水、尘土、布料受力看得见"],
        },
        "fit": "群像、动作、历史感场面",
        "unfit": "单人美妆特写",
        "forbid": ["群像里每个人都看镜头摆拍", "天气突然消失却不换场"],
        "similar": ["color-rite", "clear-scale"],
    },
    {
        "id": "sky-handmade",
        "nameZh": "天空手作",
        "nameEn": "Sky handmade",
        "mechanism": "天空、风和手作物件一起呼吸，世界温和但有重量。",
        "dims": {
            "构图": ["天空留白大，人物与云或树同框"],
            "光": ["明亮散射光，阴影软"],
            "色": ["干净的蓝、草绿、暖木色"],
            "机位": ["略仰看天空，或平视手作细节"],
            "运动": ["缓慢升镜头或跟拍飞行/奔跑"],
            "质感": ["手作痕迹、布料和木纹保留"],
        },
        "fit": "动画感、儿童视角、治愈短片",
        "unfit": "冷硬犯罪空间",
        "forbid": ["把天空压成脏灰工业色", "手作物件上出现商标字"],
        "similar": ["plain-life", "soft-daylight"],
    },
    {
        "id": "power-interior",
        "nameZh": "室内权力",
        "nameEn": "Power interior",
        "mechanism": "房间的座位和灯光决定谁掌握局面，对话是权力来回。",
        "dims": {
            "构图": ["长桌、门和座位高低交代关系"],
            "光": ["暖室内光，主位更亮或更暗都要有理由"],
            "色": ["深木、酒红、暖金"],
            "机位": ["过肩对话，偶尔全景看座位"],
            "运动": ["缓慢推镜头靠近说话的人"],
            "质感": ["西装、木桌、玻璃器皿反光清楚"],
        },
        "fit": "家族、谈判、室内剧情",
        "unfit": "空旷自然风光",
        "forbid": ["把权力场拍成均匀办公室日光灯", "桌上文件出现可读字"],
        "similar": ["gaze-control", "family-interior"],
    },
    {
        "id": "crowd-dream",
        "nameZh": "人群梦游",
        "nameEn": "Crowd reverie",
        "mechanism": "人群像一场没醒的戏，颜色和装扮比因果更先到达。",
        "dims": {
            "构图": ["前景人群遮挡，主体从缝隙里出现"],
            "光": ["舞台光和彩灯混合"],
            "色": ["高饱和撞色，允许不真实"],
            "机位": ["穿行人流的中近景"],
            "运动": ["跟拍或环绕走过人群"],
            "质感": ["织物、妆面、亮片反光夸张但形状清楚"],
        },
        "fit": "节庆、梦境、时尚群像",
        "unfit": "素净产品说明",
        "forbid": ["把梦游人群拍成证件照排列", "服装上出现可读品牌字"],
        "similar": ["color-rite", "neon-linger"],
    },
    {
        "id": "vast-quiet",
        "nameZh": "辽阔静场",
        "nameEn": "Vast quiet",
        "mechanism": "空间大、声音少，人被放在巨大安静里做很小的动作。",
        "dims": {
            "构图": ["大留白，人物靠近画面下沿或一侧"],
            "光": ["单一方向的自然光，阴影长"],
            "色": ["沙色、灰蓝、低饱和"],
            "机位": ["远景和极远景为主"],
            "运动": ["固定或极慢推镜头"],
            "质感": ["风、尘、衣摆的细动看得见"],
        },
        "fit": "远行、科幻孤独、文旅空镜",
        "unfit": "贴脸口播和手部操作演示",
        "forbid": ["辽阔场里突然塞满道具", "用花字幕填满留白"],
        "similar": ["clear-scale", "water-time"],
    },
    {
        "id": "class-cut",
        "nameZh": "空间阶层",
        "nameEn": "Class space",
        "mechanism": "用房子的高低、宽窄和光线差，让身份差一眼能看出来。",
        "dims": {
            "构图": ["上下层空间同框，或窄室对宽室"],
            "光": ["一边暖一边冷，或一边亮一边挤"],
            "色": ["生活杂色对干净中性色"],
            "机位": ["楼梯、门槛、窗内外对照"],
            "运动": ["垂直摇镜头或缓慢跟拍上下楼"],
            "质感": ["一边拥挤物件，一边留白家具"],
        },
        "fit": "社会剧情、反差喜剧、空间叙事",
        "unfit": "单一产品白底展示",
        "forbid": ["两边空间拍成同一种光和同一种乱", "门牌出现可读文字"],
        "similar": ["street-leftover", "power-interior"],
    },
    {
        "id": "precise-color",
        "nameZh": "精确浓色",
        "nameEn": "Precise rich color",
        "mechanism": "颜色和动作都卡在精确位置，美感和锋利同时在。",
        "dims": {
            "构图": ["主体轮廓清楚，背景色块托住人物"],
            "光": ["硬边轮廓光，色光可以大胆"],
            "色": ["浓而准的红、绿、金，不脏"],
            "机位": ["精心摆好的中近景或对称近景"],
            "运动": ["精确的推镜头或环绕半圈"],
            "质感": ["皮肤和织物颜色饱和，边缘干净"],
        },
        "fit": "时尚、类型片、强风格广告",
        "unfit": "低干预纪实",
        "forbid": ["浓色变成脏色和溢色", "动作用模糊糊过去"],
        "similar": ["neon-linger", "color-rite"],
    },
    {
        "id": "pastel-center",
        "nameZh": "粉彩居中",
        "nameEn": "Pastel center",
        "mechanism": "人和物件像摆进橱窗，正面居中，颜色干净，动作带一点表演感。",
        "dims": {
            "构图": ["正面居中，左右对称摆件"],
            "光": ["均匀柔光，少重影"],
            "色": ["粉、薄荷绿、奶油黄等干净粉彩"],
            "机位": ["正面平视，像看舞台正面"],
            "运动": ["固定，或左右缓慢横移"],
            "质感": ["表面干净，道具像精心摆过"],
        },
        "fit": "轻喜剧、品牌趣味片、平面感短片",
        "unfit": "沉重纪实和雨夜街头",
        "forbid": ["突然改成手持脏乱", "道具上出现可读标签"],
        "similar": ["product-clean", "restrain-frame"],
    },
    {
        "id": "wonder-backlight",
        "nameZh": "逆光惊奇",
        "nameEn": "Wonder backlight",
        "mechanism": "光从人物身后过来，脸上仍看得清，让发现的那一刻被照亮。",
        "dims": {
            "构图": ["人物迎着光，背景有一层亮边"],
            "光": ["强逆光加正面柔补，轮廓清楚"],
            "色": ["暖金逆光，暗部仍有颜色"],
            "机位": ["中近景看表情，再给环境全景"],
            "运动": ["缓慢推镜头靠近发现的人或物"],
            "质感": ["发丝和尘埃在逆光里看得见"],
        },
        "fit": "发现、亲情、励志、希望收束",
        "unfit": "冷峻审讯和纯产品白底",
        "forbid": ["逆光把脸打成全黑剪影且看不清表情", "用字幕代替表情"],
        "similar": ["soft-daylight", "family-interior"],
    },
]


LIGHTS = [
    {"id": "window-side", "nameZh": "窗边单侧日光", "nameEn": "Window side daylight", "key": "主光从一侧窗户进来，脸一侧亮一侧柔暗", "fill": "室内漫反射做弱辅光", "rim": "窗框附近可有细轮廓", "temp": "日光偏白，室内可略暖"},
    {"id": "overcast", "nameZh": "阴天柔散射", "nameEn": "Overcast soft", "key": "天空整片作主光，几乎没有硬影", "fill": "地面和墙面把光补回来", "rim": "轮廓很弱", "temp": "中性偏冷"},
    {"id": "noon-top", "nameZh": "正午顶光", "nameEn": "Noon top light", "key": "光从头顶下来，眼窝和鼻下有短影", "fill": "地面反光略补下巴", "rim": "肩顶可有亮边", "temp": "正午白光"},
    {"id": "golden-side", "nameZh": "黄金时刻侧光", "nameEn": "Golden side", "key": "低角度暖光从侧面扫过脸和地面", "fill": "天空散射做暖辅光", "rim": "发丝和肩线有金边", "temp": "暖金"},
    {"id": "blue-hour", "nameZh": "蓝调时刻环境光", "nameEn": "Blue hour ambient", "key": "天空剩一层蓝光，地面开始亮灯", "fill": "室内或街灯做局部暖辅", "rim": "人物边缘被蓝光分开", "temp": "冷蓝为主，局部暖"},
    {"id": "moon-rim", "nameZh": "月光冷轮廓", "nameEn": "Moon rim", "key": "冷光从侧后方勾轮廓，正面很暗", "fill": "极弱环境辅光，只保留形状", "rim": "冷白轮廓清楚", "temp": "冷"},
    {"id": "lamp-warm", "nameZh": "室内暖台灯", "nameEn": "Warm table lamp", "key": "近处暖灯作主光，照亮桌面和半边脸", "fill": "房间深处很暗，只留一点环境", "rim": "灯罩外侧可有弱轮廓", "temp": "暖黄"},
    {"id": "corridor-top", "nameZh": "走廊顶灯", "nameEn": "Corridor overhead", "key": "顶灯一盏盏排开，人物走进光斑", "fill": "墙面反射很弱", "rim": "头顶和肩有短亮边", "temp": "冷白或旧暖白"},
    {"id": "stage-spot", "nameZh": "舞台追光", "nameEn": "Stage spot", "key": "一束硬光圈住主体，周围迅速暗下去", "fill": "几乎没有辅光", "rim": "光束边缘清楚", "temp": "可暖可冷，全片统一"},
    {"id": "candle-near", "nameZh": "烛光近景", "nameEn": "Candle close", "key": "近处小暖光源照亮脸和手", "fill": "四周沉入暖暗", "rim": "火苗方向有跳动亮边", "temp": "暖橙"},
    {"id": "neon-mix", "nameZh": "霓虹混合", "nameEn": "Neon mix", "key": "一侧彩光打脸，另一侧保留夜色", "fill": "对侧用弱冷光或弱暖光分开", "rim": "彩光勾出发丝", "temp": "冷暖对撞，全片固定哪一侧是暖"},
    {"id": "screen-cool", "nameZh": "屏幕冷光", "nameEn": "Screen cool", "key": "屏幕冷光从正面或下方照亮脸", "fill": "房间其余部分更暗", "rim": "肩后可有环境轮廓", "temp": "冷青"},
    {"id": "car-pass", "nameZh": "车内过路灯", "nameEn": "Passing car lights", "key": "车窗外路灯扫过脸，明暗交替", "fill": "仪表弱光补一点", "rim": "窗框切出轮廓", "temp": "路灯暖，夜色冷"},
    {"id": "rain-reflect", "nameZh": "雨夜反光", "nameEn": "Rain reflection", "key": "湿地面把灯光反射回人物下半和脸", "fill": "雨雾散射让暗部不死黑", "rim": "雨丝和肩线有亮边", "temp": "冷夜加局部暖灯"},
    {"id": "snow-bounce", "nameZh": "雪地高反射", "nameEn": "Snow bounce", "key": "雪地向上反光，脸和下巴都被托亮", "fill": "雪地本身就是大辅光", "rim": "冷空气里轮廓发白", "temp": "冷白"},
    {"id": "back-silhouette", "nameZh": "逆光剪影", "nameEn": "Backlit silhouette", "key": "强光在人物身后，正面只留形状", "fill": "若要看清表情则加弱正面补，否则保持剪影", "rim": "全身轮廓发亮", "temp": "按场景，全片统一"},
    {"id": "rim-separate", "nameZh": "轮廓光分离", "nameEn": "Rim separate", "key": "正面主光正常，侧后轮廓光把人从背景拉开", "fill": "弱辅光保留暗面细节", "rim": "肩和发一圈清楚亮边", "temp": "主光与轮廓光色温可略不同"},
    {"id": "butterfly", "nameZh": "正面柔蝶光", "nameEn": "Soft butterfly", "key": "主光从正面略高处下来，鼻下有小蝶影", "fill": "正面下方弱辅光", "rim": "可选很弱轮廓", "temp": "中性或微暖"},
    {"id": "split-face", "nameZh": "分割光人像", "nameEn": "Split face", "key": "半边脸亮，半边脸沉进暗部", "fill": "暗面几乎不补", "rim": "暗面边缘可留一线轮廓", "temp": "中性"},
    {"id": "triangle-cheek", "nameZh": "颊三角光", "nameEn": "Cheek triangle", "key": "侧光在暗面脸颊留下一块三角亮斑", "fill": "弱辅光不抹掉三角", "rim": "发际可有轮廓", "temp": "中性偏暖"},
    {"id": "under-unease", "nameZh": "底光不安", "nameEn": "Under light unease", "key": "光从下方上来，改变五官阴影方向", "fill": "正面极弱，避免完全看不清", "rim": "头顶反而更暗", "temp": "可冷可暖，一场戏只用一种"},
    {"id": "ring-soft", "nameZh": "环形柔光", "nameEn": "Ring soft", "key": "正面环形柔光，眼神里有一圈亮", "fill": "环形本身较均匀", "rim": "轮廓弱", "temp": "中性"},
    {"id": "two-key", "nameZh": "双主光对话", "nameEn": "Two keys dialogue", "key": "两人各有一侧主光，对视时互不抢脸", "fill": "中间桌面有共同弱辅", "rim": "各自外侧轮廓", "temp": "同一场保持同一对色温"},
    {"id": "three-point", "nameZh": "三点均衡", "nameEn": "Three point", "key": "主光一侧，辅光另一侧，轮廓光在后", "fill": "辅光只降对比，不抢主光", "rim": "轮廓把人从背景分开", "temp": "三点色温接近"},
    {"id": "high-key", "nameZh": "高调明亮", "nameEn": "High key", "key": "整体亮，阴影浅，背景也亮", "fill": "大面积辅光抬起暗部", "rim": "轮廓很淡", "temp": "干净白或微暖"},
    {"id": "low-key", "nameZh": "低调阴影", "nameEn": "Low key", "key": "大部分画面沉在暗部，只照亮该看的地方", "fill": "辅光很弱", "rim": "用轮廓交代形状", "temp": "冷或暖，一场戏不换"},
    {"id": "fog-scatter", "nameZh": "雾中散射", "nameEn": "Fog scatter", "key": "光在雾里散开，远近层次变软", "fill": "雾本身抬起暗部", "rim": "光束在雾里可见", "temp": "冷灰或晨雾暖"},
    {"id": "forest-dapple", "nameZh": "林间斑驳", "nameEn": "Forest dapple", "key": "叶隙光斑落在脸和地面，明暗碎开", "fill": "林下绿反射做辅光", "rim": "发丝可被光斑点亮", "temp": "日光，树荫偏绿"},
    {"id": "kitchen-work", "nameZh": "厨房工作光", "nameEn": "Kitchen work", "key": "台面上方工作灯照亮手和器物", "fill": "窗光或室内灯补背景", "rim": "蒸汽边缘可亮", "temp": "工作灯偏白，室内可暖"},
    {"id": "office-even", "nameZh": "办公室均匀光", "nameEn": "Office even", "key": "顶棚均匀光，桌面和脸都清楚", "fill": "几乎处处有光", "rim": "轮廓弱", "temp": "冷白"},
    {"id": "dusk-mix", "nameZh": "黄昏窗光转室内灯", "nameEn": "Dusk window to lamp", "key": "窗外渐暗，室内灯接手作主光", "fill": "窗光变弱，灯变主", "rim": "窗边仍留一层冷边", "temp": "窗外冷，室内暖"},
    {"id": "fire-flicker", "nameZh": "篝火暖跳", "nameEn": "Fire flicker", "key": "暖火光从下侧跳动，照亮围坐的脸", "fill": "夜色作暗背景", "rim": "火光勾轮廓", "temp": "暖橙跳动，曝光保持稳定"},
    {"id": "social-front", "nameZh": "近距正面补光", "nameEn": "Close front fill", "key": "近距正面柔光把脸一次照清楚", "fill": "正面补光本身就是主光", "rim": "可留很弱发丝边", "temp": "中性微暖，适合竖屏近人"},
]


CAMERA = {
    "body": [
        {"id": "phone-vertical", "nameZh": "竖握近拍", "nameEn": "Vertical close hold", "visible": "画面像近距离竖着拿稳来拍，人物靠近镜头"},
        {"id": "small-handheld", "nameZh": "轻便手持", "nameEn": "Light handheld", "visible": "画面有轻微呼吸感，但不乱晃"},
        {"id": "shoulder", "nameZh": "肩上稳定", "nameEn": "Shoulder stable", "visible": "机位在肩高，跟随时保持稳定"},
        {"id": "locked-large", "nameZh": "静置大画幅感", "nameEn": "Locked large format feel", "visible": "画面稳、细节多、空间被认真端住"},
        {"id": "high-watch", "nameZh": "高位俯看", "nameEn": "High watch", "visible": "从高处往下看清位置关系"},
        {"id": "aerial", "nameZh": "高空俯瞰", "nameEn": "Aerial overlook", "visible": "从空中看清地面布局和走向"},
    ],
    "lens": [
        {"id": "clean-sharp", "nameZh": "干净锐利", "nameEn": "Clean sharp", "visible": "边缘清楚，细节利落"},
        {"id": "slight-soft", "nameZh": "轻微柔焦", "nameEn": "Slight soft", "visible": "高光微微晕开，皮肤仍能认清"},
        {"id": "vintage-swirl", "nameZh": "旧镜旋焦", "nameEn": "Vintage swirl", "visible": "背景有轻微旋转虚化，中心仍清楚"},
        {"id": "wide-stretch", "nameZh": "宽阔拉伸", "nameEn": "Wide stretch", "visible": "横向空间被拉开展示，边缘略夸张"},
        {"id": "pinhole", "nameZh": "小孔成像感", "nameEn": "Pinhole feel", "visible": "画面四周略暗，中心朴素清楚"},
        {"id": "fisheye", "nameZh": "夸张球面", "nameEn": "Fisheye", "visible": "空间被球面拉开，只用于明确需要夸张时"},
        {"id": "macro-near", "nameZh": "贴身近看", "nameEn": "Macro near", "visible": "物件纹理被放到眼前，背景迅速化开"},
        {"id": "portrait-soft", "nameZh": "人像柔和", "nameEn": "Portrait soft", "visible": "人脸清楚，背景柔和分开"},
        {"id": "doc-clear", "nameZh": "纪实清楚", "nameEn": "Doc clear", "visible": "现场清楚，不额外美化"},
        {"id": "dream-flare", "nameZh": "梦幻光晕", "nameEn": "Dream flare", "visible": "强光处有柔和光晕，主体仍可认"},
        {"id": "hard-contrast", "nameZh": "硬朗高对比", "nameEn": "Hard contrast", "visible": "明暗对比强，轮廓硬"},
    ],
    "distance": [
        {"id": "extreme-close", "nameZh": "极近特写", "nameEn": "Extreme close", "visible": "只看见眼睛、手或物件局部"},
        {"id": "close", "nameZh": "近景", "nameEn": "Close", "visible": "看见脸和肩，背景很少"},
        {"id": "medium-close", "nameZh": "中近景", "nameEn": "Medium close", "visible": "看见上半身和手的动作"},
        {"id": "medium", "nameZh": "中景", "nameEn": "Medium", "visible": "看见大半个人和身边物件"},
        {"id": "full", "nameZh": "全景", "nameEn": "Full", "visible": "整个人和所在角落一起看见"},
        {"id": "wide", "nameZh": "远景", "nameEn": "Wide", "visible": "人在环境里变小，空间先被看见"},
    ],
    "depth": [
        {"id": "melt-bg", "nameZh": "背景化开", "nameEn": "Melted background", "visible": "主体清楚，背景化成柔和色块"},
        {"id": "both-clear", "nameZh": "前后都可认", "nameEn": "Both readable", "visible": "主体和近处背景都能认出形状"},
        {"id": "deep-all", "nameZh": "前后都清楚", "nameEn": "Deep all clear", "visible": "从近到远几乎都清楚"},
    ],
    "motion": [
        {"id": "locked", "nameZh": "固定机位", "nameEn": "Locked-off", "visible": "固定机位，画面稳", "term": "固定机位"},
        {"id": "dolly-in", "nameZh": "推镜头", "nameEn": "Dolly in", "visible": "相机整体向主体靠近", "term": "推镜头 Dolly in"},
        {"id": "dolly-out", "nameZh": "拉镜头", "nameEn": "Dolly out", "visible": "相机整体离开主体，空间展开", "term": "拉镜头 Dolly out"},
        {"id": "zoom-in", "nameZh": "变焦推近", "nameEn": "Zoom in", "visible": "相机不动，画面慢慢放大", "term": "变焦推近 Zoom in"},
        {"id": "pan", "nameZh": "水平摇镜头", "nameEn": "Pan", "visible": "机位固定，向左或右转动", "term": "水平摇镜头 Pan"},
        {"id": "tilt", "nameZh": "垂直摇镜头", "nameEn": "Tilt", "visible": "机位固定，向上或下转动", "term": "垂直摇镜头 Tilt"},
        {"id": "track", "nameZh": "跟拍", "nameEn": "Tracking shot", "visible": "相机随主体一起移动", "term": "跟拍 Tracking shot"},
        {"id": "orbit", "nameZh": "环绕镜头", "nameEn": "Orbit", "visible": "相机绕主体移动", "term": "环绕镜头 Orbit"},
        {"id": "crane-up", "nameZh": "升镜头", "nameEn": "Crane up", "visible": "相机整体向上升起", "term": "升镜头 Crane up"},
        {"id": "crane-down", "nameZh": "降镜头", "nameEn": "Crane down", "visible": "相机整体向下降落", "term": "降镜头 Crane down"},
        {"id": "handheld", "nameZh": "手持镜头", "nameEn": "Handheld", "visible": "轻微晃动，像手持", "term": "手持镜头 Handheld"},
        {"id": "rack-focus", "nameZh": "焦点转移", "nameEn": "Rack focus", "visible": "焦点从近处转到远处，或反过来", "term": "焦点转移 Rack focus"},
        {"id": "dolly-zoom", "nameZh": "滑动变焦", "nameEn": "Dolly zoom", "visible": "主体大小几乎不变，背景透视变化", "term": "滑动变焦 Dolly zoom"},
        {"id": "fpv", "nameZh": "第一人称穿越", "nameEn": "FPV", "visible": "以第一人称快速穿过空间", "term": "FPV 穿越机镜头"},
        {"id": "dutch", "nameZh": "荷兰角", "nameEn": "Dutch angle", "visible": "地平线倾斜，制造不安", "term": "荷兰角 Dutch angle"},
        {"id": "slow-mo", "nameZh": "慢动作", "nameEn": "Slow motion", "visible": "动作被放慢看清", "term": "慢动作 Slow motion"},
        {"id": "whip", "nameZh": "甩镜头转场", "nameEn": "Whip pan", "visible": "快速横摇形成模糊并切入下一处", "term": "甩镜头转场 Whip pan"},
        {"id": "parallax", "nameZh": "视差", "nameEn": "Parallax", "visible": "远近层以不同速度移动", "term": "视差 Parallax"},
        {"id": "truck", "nameZh": "横移镜头", "nameEn": "Truck", "visible": "相机左右平移，主体关系变化", "term": "横移镜头 Truck"},
        {"id": "follow-slow", "nameZh": "缓推停留", "nameEn": "Slow push and hold", "visible": "先缓慢推近，再停住看清", "term": "推镜头 Dolly in"},
    ],
}


AESTHETICS = [
    {"id": "plain-life", "nameZh": "素净日间生活", "nameEn": "Plain daylight life", "visible": "日间自然色，物件少而真，纸面和墙面干净", "fit": "生活、家庭、日常产品"},
    {"id": "film-night", "nameZh": "胶片颗粒夜色", "nameEn": "Film grain night", "visible": "夜色有颗粒和轻微偏色，灯是画面里的光源", "fit": "都市夜、情绪近景"},
    {"id": "product-clean", "nameZh": "高净产品台面", "nameEn": "Clean product table", "visible": "台面干净，主体轮廓清楚，颜色服从产品本身", "fit": "宣传广告、产品展示"},
    {"id": "ink-east", "nameZh": "水墨留白", "nameEn": "Ink and blank space", "visible": "留白多，墨色层次清楚，颜色少", "fit": "古风、东方美学"},
    {"id": "tape-retro", "nameZh": "旧录像带", "nameEn": "Old video tape", "visible": "轻微偏色、软边和旧日生活痕迹，人物仍可认", "fit": "怀旧、回忆"},
    {"id": "cool-city", "nameZh": "冷调都市", "nameEn": "Cool city", "visible": "玻璃、金属和夜色偏冷，人物皮肤仍正常", "fit": "都市、职场、夜行"},
    {"id": "social-close", "nameZh": "近距竖屏人像", "nameEn": "Close vertical portrait", "visible": "竖构图，人物近，环境少，光一次交代完", "fit": "社媒视频"},
]


BASELINES = {
    "promo": {
        "kind": "promo",
        "nameZh": "宣传广告基线",
        "director": "restrain-frame",
        "light": "three-point",
        "aesthetic": "product-clean",
        "camera": {"body": "locked-large", "lens": "clean-sharp", "distance": "medium-close", "depth": "melt-bg", "motion": "dolly-in"},
        "visible": "产品或主体清楚，台面干净，光把卖点一次说清。横构图为主。",
    },
    "drama": {
        "kind": "drama",
        "nameZh": "微短剧基线",
        "director": "quiet-observe",
        "light": "window-side",
        "aesthetic": "plain-life",
        "camera": {"body": "small-handheld", "lens": "portrait-soft", "distance": "medium-close", "depth": "melt-bg", "motion": "locked"},
        "visible": "竖构图，人物关系先看清，环境服务剧情，光来自现场。",
    },
    "graphic": {
        "kind": "graphic",
        "nameZh": "平面作品基线",
        "director": "pastel-center",
        "light": "high-key",
        "aesthetic": "plain-life",
        "camera": {"body": "locked-large", "lens": "clean-sharp", "distance": "medium", "depth": "deep-all", "motion": "locked"},
        "visible": "主体物件居中可认，纸面素净，构图按作品画幅。",
    },
    "social": {
        "kind": "social",
        "nameZh": "社媒视频基线",
        "director": "neon-linger",
        "light": "social-front",
        "aesthetic": "social-close",
        "camera": {"body": "phone-vertical", "lens": "portrait-soft", "distance": "close", "depth": "melt-bg", "motion": "locked"},
        "visible": "竖屏，人物近，环境少，光一次交代完。画面正立。",
    },
    "anime": {
        "kind": "anime",
        "nameZh": "动画动漫基线",
        "director": "sky-handmade",
        "light": "overcast",
        "aesthetic": "plain-life",
        "camera": {"body": "locked-large", "lens": "clean-sharp", "distance": "full", "depth": "both-clear", "motion": "track"},
        "visible": "形状清楚，动作可读，颜色成套。",
    },
    "three": {
        "kind": "three",
        "nameZh": "立体内容基线",
        "director": "clear-scale",
        "light": "three-point",
        "aesthetic": "product-clean",
        "camera": {"body": "locked-large", "lens": "clean-sharp", "distance": "full", "depth": "both-clear", "motion": "orbit"},
        "visible": "体积和转折面清楚，背景干净。",
    },
    "audio": {
        "kind": "audio",
        "nameZh": "声音与译制基线",
        "director": "family-interior",
        "light": "lamp-warm",
        "aesthetic": "plain-life",
        "camera": {"body": "locked-large", "lens": "doc-clear", "distance": "medium", "depth": "both-clear", "motion": "locked"},
        "visible": "画面服务声音，不抢旁白。",
    },
}


def build() -> dict[str, int]:
    DIRECTOR_DIR.mkdir(parents=True, exist_ok=True)
    CAMERA_DIR.mkdir(parents=True, exist_ok=True)
    AESTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    for card in DIRECTORS:
        _dump(DIRECTOR_DIR / f"{card['id']}.json", card)
    _dump(CAMERA_DIR / "lights.json", {"items": LIGHTS})
    _dump(CAMERA_DIR / "camera.json", CAMERA)
    _dump(AESTHETIC_DIR / "recipes.json", {"items": AESTHETICS})
    _dump(PRESETS / "baselines.json", BASELINES)
    index = {
        "directors": [
            {"id": card["id"], "nameZh": card["nameZh"]}
            for card in DIRECTORS
        ],
        "lights": [{"id": item["id"], "nameZh": item["nameZh"]} for item in LIGHTS],
        "camera": {
            key: [{"id": item["id"], "nameZh": item["nameZh"]} for item in items]
            for key, items in CAMERA.items()
        },
        "aesthetics": [{"id": item["id"], "nameZh": item["nameZh"]} for item in AESTHETICS],
        "baselines": [
            {"kind": item["kind"], "nameZh": item["nameZh"]}
            for item in BASELINES.values()
        ],
        "dims": ["构图", "光", "色", "机位", "运动", "质感"],
        "note": "先读本索引。只有用户点名或按类型推荐时，再读单张卡片。",
    }
    index_path = PRESETS / "index.json"
    index_path.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    counts = {
        "directors": len(DIRECTORS),
        "lights": len(LIGHTS),
        "body": len(CAMERA["body"]),
        "lens": len(CAMERA["lens"]),
        "distance": len(CAMERA["distance"]),
        "depth": len(CAMERA["depth"]),
        "motion": len(CAMERA["motion"]),
        "aesthetics": len(AESTHETICS),
        "baselines": len(BASELINES),
    }
    expected = {
        "directors": 20,
        "lights": 33,
        "body": 6,
        "lens": 11,
        "distance": 6,
        "depth": 3,
        "motion": 20,
        "aesthetics": 7,
        "baselines": 7,
    }
    if counts != expected:
        raise SystemExit(f"预设数量不符：{counts}")
    return counts


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
