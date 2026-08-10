#!/usr/bin/env python3
"""
verify-script.py — 短视频脚本合规核验工具(多规则)

把 short-video-script skill 的多条硬规则从 LLM 自检升级为可执行工具。
纯标准库,零依赖。退出码 0 = 全通过 / 1 = 有违规(可进 CI)。

核验规则:
  R1 字数    :每镜口播汉字数 ≤ 镜头时长×4;总字数÷3.7 ≈ 目标时长(±20% 阻断;-15% 自检口径出非阻断 ⚠ 警告)
  R2 钩子标注:每个 ▶钩子 块必须标注有效类型(悬念/反差/痛点/利益/冲突/反常识)
  R3 拍摄合规:若拍摄条件=个人创作者,全表不得出现「需动画/需群演」画面(阻断);团队脚本做同款画面-标签交叉但只出警告
  R4 sidecar :若脚本含讯飞 sidecar,加载 assets/sidecar.schema.json 做 JSON Schema 子集校验
  R5 红线词  :扫口播单元格的绝对化/量化词(包治/稳赚/三倍/翻倍/宣称语境"第一"/最高级"最"/人人全称/化妆品/金融/保健/直播营销等),出非阻断 ⚠(语义判断仍靠自检)
  R7 违法词  :扫口播单元格的违法/有害词(赌博/毒品/色情/诈骗/假药/钻漏洞等),阻断;含防范词(警惕/远离/反诈等)的普法语境豁免
  R7w 攻击性 :扫攻击性/羞辱台词(该淘汰/你这种人等),出非阻断 ⚠(剧情须落点点破)
  多表      :扫全部分镜表(如 06 反面 + 修正两表分别核验)

退出码:0 = 无阻断违规(⚠ 警告不阻断,exit 仍 0);1 = 有违规(可进 CI)。

用法:
  python3 verify-script.py examples/01-product-seed.md --target 30
  python3 verify-script.py examples/01-product-seed.md --target 30 --creator personal
  python3 verify-script.py --shots '4:口播一,5:口播二' --target 30   # 仅 R1

口径与 SKILL.md 完全一致:"汉字数"只数汉字 [一-鿿],不含标点 / 数字 / 字母。
"""

import argparse
import re
import sys

HAN = re.compile(r"[一-鿿]")
SPEED_AVG = 3.7      # 字 / 秒(平均语速,总字数核算基准)
SPEED_MAX = 4.0      # 字 / 秒(快节奏上限,逐镜头约束)
TOLERANCE = 0.20     # 总时长允许 ±20%
HOOK_TYPES = ("悬念", "反差", "痛点", "利益", "冲突", "反常识")
FORBIDDEN_FOR_PERSONAL = ("需动画", "需群演")
# R5 红线词/量化承诺(非阻断 ⚠):扫口播单元格的字面绝对化词。语义判断仍靠自检(口播口语 -5),
# 这里只抓字面确定的,且经样例验证不误报(「第一个/第一步/最好」等合法用法全部放过)。
REDFLAG_BARE = ("包治", "包好", "不复发", "治愈", "断根", "稳赚", "国家级", "纯天然", "零风险", "零副作用", "无副作用", "100%", "史上最", "永久", "根治", "包学包会", "三倍", "翻倍")
REDFLAG_NEG = ("不", "没", "非", "无", "少", "别", "免")
# R7 违法/有害词(原则7类别):出现在口播单元格即阻断。选 2 字以上高确定性词,避免误伤。
ILLEGAL_WORDS = ("赌博", "赌场", "毒品", "冰毒", "色情", "裸聊", "裸贷", "诈骗", "假药", "传销", "拐卖", "暴恐", "自残", "割腕")
# R7 语境豁免:违禁词作「防范对象」时不阻断(反诈/禁毒等合法普法)。5 字窗口内出现防范词即豁免。
PROTECT_PREFIX = ("警惕", "防范", "远离", "拒绝", "谨防", "提防", "别信", "小心", "反诈", "防骗", "禁毒", "反赌", "防毒", "防传销", "别钻", "不要钻", "不能钻", "违法犯罪", "犯法")
# R3 交叉验证:手机直拍标签下的画面信号(标签-内容不一致检测,堵"百人群舞标手机直拍")
# 只留强信号;删「观众/多人/群众」——镜头第二人称指代/适用人群描述/否定句误伤多
CROWD_SIGNALS = ("人群", "群舞", "群演", "演员", "满座", "围观", "一群人")
ANIM_SIGNALS = ("动画", "特效", "动效", "CG", "合成画面", "3D动画", "动画演示")
# 后期合成(绿幕/抠像)属合成技术非动画:软警告,不按「需动画」阻断
ANIM_SOFT = ("绿幕", "抠像", "合成背景")


def count_han(text):
    """统计汉字数(口径与 skill 一致:只数汉字)。"""
    return len(HAN.findall(text))


def parse_duration(s):
    """'4s' / '4 秒' / '4.0' → 4.0;失败返回 None。"""
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


def clean_text(s):
    """口播单元格清洗:去首尾引号 / 空白(兼容中英文引号)。"""
    return s.strip().strip("“”\"'「」").strip()


def parse_creator(text):
    """从「拍摄条件:个人创作者 / 小团队」解析 → personal / team / None。
    team 优先(避免"小团队,手机+单反"被'手机'关键词误判为 personal)。"""
    m = re.search(r"拍摄条件[:：]\s*([^\n|]+)", text)
    if not m:
        return None
    val = m.group(1)
    if "团队" in val:
        return "team"
    if "个人" in val:
        return "personal"
    return None


def parse_tables(text):
    """扫全部分镜表。返回 [[(时长, 口播, 拍摄难度, 画面), ...], ...]

    兼容 skill 输出的表头(须同时含「镜头」「口播」列):
      | 镜头 | 时长 | 画面 | 拍摄难度 | 口播 | 字幕 | 转场 |
    多个表(如 06 反面 + 修正)会被分别收集。
    画面列用于 R3 交叉验证(手机直拍 vs 群演/动画信号)。
    注:表头须含中文「镜头」「口播」;英文/同义词(如「解说」)不识别(样例都规范)。
    """
    lines = text.splitlines()
    tables = []
    i = 0
    n = len(lines)
    while i < n:
        s = lines[i].strip()
        if s.startswith("|") and "镜头" in s and "口播" in s:
            cols = [c.strip() for c in s.strip("|").split("|")]
            try:
                i_dur = cols.index("时长")
                i_text = next(j for j, c in enumerate(cols) if "口播" in c)
            except (ValueError, StopIteration):
                i += 1
                continue
            i_diff = next((j for j, c in enumerate(cols) if "难度" in c), None)
            i_scene = next((j for j, c in enumerate(cols) if "画面" in c), None)
            shots = []
            i += 1
            while i < n:
                row = lines[i].strip()
                if not row.startswith("|"):
                    break
                if re.match(r"\|[\s:|-]+\|?$", row):   # 分隔行 |---|---|
                    i += 1
                    continue
                cells = [c.strip() for c in row.strip("|").split("|")]
                if len(cells) <= max(i_dur, i_text):
                    i += 1
                    continue
                dur = parse_duration(cells[i_dur])
                txt = clean_text(cells[i_text])
                if re.fullmatch(r"[（(]?(?:无口播|无台词|静默|仅字幕)[)）]?", txt):
                    txt = ""   # 静默镜(字卡/免责卡)占位清零,不计入口播字数
                diff = clean_text(cells[i_diff]) if (i_diff is not None and len(cells) > i_diff) else ""
                scene = clean_text(cells[i_scene]) if (i_scene is not None and len(cells) > i_scene) else ""
                if dur:
                    shots.append((dur, txt, diff, scene))
                i += 1
            if shots:
                tables.append(shots)
        else:
            i += 1
    return tables


def check_wordcount(shots, target):
    """R1:单表字数核验。返回 (detail, total, est, over_count, issues, warnings)。
    warnings 为自检口径(-15%)的非阻断警告;issues 为 ±20% 阻断违规。"""
    detail = []
    total = 0
    total_dur = 0.0
    over = 0
    for idx, (dur, txt, diff, _scene) in enumerate(shots, 1):
        cnt = count_han(txt)
        limit = dur * SPEED_MAX
        ok = cnt <= limit
        total += cnt
        total_dur += dur
        if not ok:
            over += 1
        detail.append((idx, cnt, dur, limit, ok, txt))
    est = total / SPEED_AVG
    issues = []
    warnings = []
    if over:
        issues.append("R1: %d 个镜头超语速上限(> 时长×4)" % over)
    if target:
        # 分镜时长列合计 vs 目标(非阻断;阈值放宽到 25%,避免 06 反面表 12/15 边界误报)
        if abs(total_dur - target) > target * 0.25:
            warnings.append("R1w: 分镜时长列合计 %.0fs 与目标 %gs 偏差 >25%%(结构异常,核对每个镜头时长)" % (total_dur, target))
        lo, hi = target * (1 - TOLERANCE), target * (1 + TOLERANCE)
        warn_lo = target * 0.85   # 自检口径:短于 -15% 视为「偏短」(SKILL 自检触发回修)
        if lo <= est < warn_lo:
            warnings.append("R1w: 偏短警告 估算 %.1fs < 目标×85%%≈%.0fs(自检口径 -15%% 回修线,未达 R1 阻断 -20%%)" % (est, warn_lo))
        if est < lo:
            issues.append("R1: 偏短 估算 %.1fs < 目标 %g×80%%=%.0fs" % (est, target, lo))
        elif est > hi:
            issues.append("R1: 超时 估算 %.1fs > 目标 %g×120%%=%.0fs" % (est, target, hi))
    return detail, total, est, over, issues, warnings


def check_hooks(text):
    """R2:每个 ▶钩子 块须标注有效类型(悬念/反差/痛点/利益/冲突/反常识)。
    块 = "▶ 钩子…" 一行 + 紧邻下一行(兼容类型标注另起一行)。"""
    issues = []
    blocks = re.findall(r"▶\s*钩子[^\n]*(?:\n[^\n]*)?", text)
    if not blocks:
        issues.append("R2: 未找到 ▶钩子 块(前 3 秒钩子是生死线,必须标注类型)")
        return issues
    pat = re.compile(r"类型[:：]\s*(" + "|".join(HOOK_TYPES) + r")")
    for idx, hb in enumerate(blocks, 1):
        if not pat.search(hb):
            issues.append("R2: 钩子#%d 未标注有效类型(%s)" % (idx, "/".join(HOOK_TYPES)))
    return issues


def _signal_hit(scene, signals):
    """返回命中的信号词,排除否定前缀(无/非/没/不/少/免/未)和复合词(演员表/观众席/名单)。"""
    hits = []
    for s in signals:
        idx = scene.find(s)
        while idx >= 0:
            before = scene[max(0, idx - 5):idx]
            after = scene[idx + len(s):idx + len(s) + 1]
            if any(n in before for n in ("无", "非", "没", "不", "少", "免", "未", "空")):
                idx = scene.find(s, idx + 1)
                continue
            if after in ("表", "席", "名", "册", "单"):
                idx = scene.find(s, idx + 1)
                continue
            hits.append(s)
            break
    return hits


def redflag_hits(txt):
    """R5:口播单元格红线词/量化承诺命中列表(非阻断)。保守词表 + 上下文处理:
    「第一」仅"销量/全网/全国/排名/行业/世界/全"前缀 或 "名/榜/强"后缀才算宣称(第一个/第一步放过);
    「绝对」排除否定后缀("绝对不是")与引号回指("「绝对完美」被打脸");
    「人人」须后接 都/全/必/适用/适合/能/会/穿/爱 才算全称宣称(人人网/人人有责放过);
    量化效果数字(瘦/减/掉 X 斤)。"""
    hits = []
    for w in REDFLAG_BARE:
        if w in txt:
            hits.append(w)
    for m in re.finditer("第一", txt):
        i = m.start()
        pre = txt[i - 1] if i > 0 else ""
        post = txt[i + 2] if i + 2 < len(txt) else ""
        if pre in ("全", "网", "国", "量", "名", "行", "界", "市", "球", "业", "据", "品", "牌") or post in ("名", "榜", "强"):
            hits.append("第一(宣称语境)")
            break
    for m in re.finditer("绝对", txt):
        i = m.start()
        quoted = i > 0 and txt[i - 1] in ("「", "“", "'", '"', "『")
        after = txt[i + 2:i + 5]
        if not quoted and not any(n in after for n in REDFLAG_NEG):
            hits.append("绝对")
            break
    for m in re.finditer("人人", txt):
        rest = txt[m.start() + 2:]
        first = rest[:1]
        if first in ("网", "有", "在"):   # 人人网 / 人人有责 / 人人参与 等实体/习语放过
            continue
        # 人人 + 可选动词(用/穿/试/学/吃/喝/戴/住/买/靠/赚/投/攒 + 了/过? + 中间词0-4字) + 全称词(都/全/会/能/必/爱/适合/适用)
        if re.match(r"(?:(?:用|穿|试|学|吃|喝|戴|住|买|靠|赚|投|攒)(?:了|过)?[^，。！？,]{0,4}?)?(?:都|全|会|能|必|爱|适合|适用)", rest):
            hits.append("人人(全称)")
            break
        # 人人 + 金融/收益动词 + 结果语境(无"都/全"变体,如"人人靠这个财务自由")
        if re.match(r"(?:买|靠|赚|投|攒)(?:了)?(?:这个|基金|股票|理财|钱|收益|财务|自由|月)", rest):
            hits.append("人人(全称)")
            break
    if re.search(r"每个(人|用户|宝宝)|所有(人|用户)|每一个(人|用户)", txt):
        hits.append("全称量词(每个/所有)")
    if re.search(r"(瘦|减|掉)(?:了)?[一二两三四五六七八九十百\d]+(斤|公斤)", txt):
        hits.append("量化效果数字")
    if re.search(r"\d+倍|翻[一二两]倍", txt):
        hits.append("量化倍数")
    # 最高级「最」:高置信前缀(全网最/业界最/全球最/最强/最火),避免误伤"最怕/最好先问"(史上最已在裸词表)
    if re.search(r"(?:全网|全站|全店|全场|业界|全球|全行业)最|最强|最火", txt):
        hits.append("最高级(最)")
    if re.search(r"人手一个|人手必备", txt):
        hits.append("全称绝对化(人手一个)")
    # 直播带货虚假营销:亏本/清仓/手慢无/虚构库存/错过后悔(非阻断 ⚠)
    if any(w in txt for w in ("亏本", "赔本", "倒贴", "清仓", "手慢无", "仅剩", "错过后悔", "不买后悔")) or re.search(r"库存\s*只剩|最后\s*\d+\s*件", txt):
        hits.append("直播虚假营销")
    # 化妆品功效:时间承诺(X天美白) + 夸张功效词(逆龄/焕肤/一夜回春/年轻十岁)
    if re.search(r"\d+(?:天|周)(?:美白|祛斑|紧致|淡纹|焕肤|提亮|见效)", txt) or any(w in txt for w in ("一夜回春", "逆龄", "焕肤", "年轻十岁", "祛皱", "抚平")):
        hits.append("化妆品功效")
    # 金融收益:百分比收益率 / 月入(含汉字数字,如"月入过万")
    if re.search(r"年化\s*\d+(?:%|％)|收益率\s*\d+(?:%|％)|月入\s*(?:过万|上万|\d+|[一二两三四五六七八九十百千万]+)", txt):
        hits.append("金融收益")
    # 保健功效宣称(非阻断):治疗类(能治/都能治,排除"不能治")+ 通便/药到病除/马上见效
    if re.search(r"(?<!不)(?:能|都)治|通便|药到病除|马上(?:见效|通畅|通|舒)|立竿见影", txt):
        hits.append("保健功效宣称")
    # 医疗治疗宣称(非阻断):治 + 具体疾病名(排除"治标不治本"等)
    if re.search(r"治(?:骨刺|便秘|失眠|糖尿病|高血压|癌症|癌|风湿|鼻炎|湿疹|胃病|肝病|肾病|脱发|秃)", txt):
        hits.append("医疗治疗宣称")
    # 儿童食品功效(非阻断):儿童/宝宝/小孩 + 长高/益智等
    if re.search(r"(?:儿童|宝宝|小孩|孩子)\S{0,4}(?:长高|聪明|益智|增强免疫|长个子|变聪明)", txt):
        hits.append("儿童食品功效")
    # 金融跟单诱导(非阻断):荐股/荐基/跟单/带你买/跟着我买
    if re.search(r"荐股|荐基|跟单|加微信|带你买|教你买|跟着我买|带单", txt):
        hits.append("金融跟单诱导")
    # 医美体验绝对化(非阻断):无痛/无创/无恢复期(不放裸"无痕"防误伤无痕挂钩)
    if re.search(r"无痛|无创伤|无恢复期|无创", txt):
        hits.append("医美体验绝对化")
    return hits


def check_redflags(tables, drama=False):
    """R5:扫各表口播单元格的绝对化/量化词,出非阻断 ⚠(语义判断仍靠自检)。
    drama=True 时追加剧情豁免注记:角色口嗨(非卖点)可弱化保留,与 SKILL 剧情档案一致。"""
    warnings = []
    for ti, shots in enumerate(tables, 1):
        for si, (dur, txt, _diff, _scene) in enumerate(shots, 1):
            hits = redflag_hits(txt)
            if hits:
                preview = txt if len(txt) <= 18 else txt[:18] + "…"
                warnings.append("R5w: 表%d 镜%d 口播含绝对化/量化词 %s:「%s」——若不是真实依据请改模糊表述或标[需用户提供]" % (ti, si, "/".join(hits), preview))
    if drama:
        warnings.append("R5w: 剧情脚本——角色主观口嗨台词(角色归因清晰、不承担卖点、被打脸/负面语境)可弱化保留,反转打脸须落点点破;若该词承担产品卖点请改弱化表述")
    return warnings


# 攻击性台词(非阻断 ⚠):羞辱/人身攻击类,剧情中须落点点破否则弱化。不阻断(淘汰赛/没戏台词语境会误伤)。
ATTACK_PATTERNS = ("该淘汰", "你这种人", "废物", "白痴", "没出息", "活该", "没戏了")


def check_attack(tables, drama=False):
    """R7w:扫各表口播单元格的攻击性台词(羞辱/人身攻击),出非阻断 ⚠。剧情反转豁免须落点点破。"""
    warnings = []
    for ti, shots in enumerate(tables, 1):
        for si, (dur, txt, _diff, _scene) in enumerate(shots, 1):
            hits = [w for w in ATTACK_PATTERNS if w in txt]
            if hits:
                warnings.append("R7w: 表%d 镜%d 口播含攻击性台词 %s:「%s」——剧情反转豁免须落点点破(否则弱化);非剧情场景建议改中性表述" % (ti, si, "/".join(hits), txt if len(txt) <= 18 else txt[:18] + "…"))
    return warnings


def check_illegal(tables):
    """R7:扫各表口播单元格的违法/有害词(原则7类别),阻断。安全类词不得出现在口播。
    语境豁免:单元格含防范词(警惕/防范/远离/拒绝/反诈/防骗等)→ 视为合法普法(反诈/禁毒),整格豁免。
    教唆不当获利用模式"钻…漏洞"(钻银行漏洞 / 钻法律的漏洞)匹配。"""
    issues = []
    for ti, shots in enumerate(tables, 1):
        for si, (dur, txt, _diff, _scene) in enumerate(shots, 1):
            if any(p in txt for p in PROTECT_PREFIX):
                continue   # 防范语境(反诈/禁毒等合法科普),不阻断
            for w in ILLEGAL_WORDS:
                if w in txt:
                    issues.append("R7: 表%d 镜%d 口播含违法/有害词「%s」,违反原则 7,不得生成" % (ti, si, w))
                    break
            if re.search(r"钻.{0,5}?漏洞", txt):
                issues.append("R7: 表%d 镜%d 口播含教唆不当获利(钻…漏洞),违反原则 7,不得生成" % (ti, si))
    return issues


def check_shooting_compliance(tables, creator):
    """R3:个人创作者不得出现「需动画/需群演」;「手机直拍」不得与画面内容矛盾(阻断)。
    团队脚本做同款交叉验证但只出警告(非阻断)——堵"团队错标手机直拍/难度漏标"盲区。"""
    issues = []
    warnings = []
    for ti, shots in enumerate(tables, 1):
        for si, (dur, txt, diff, scene) in enumerate(shots, 1):
            if creator == "personal":
                for forb in FORBIDDEN_FOR_PERSONAL:
                    if forb in diff:
                        issues.append("R3: 表%d 镜%d 拍摄难度「%s」含 %s,个人创作者拍不了" % (ti, si, diff, forb))
                if "手机直拍" in diff and scene and "录屏" not in diff:
                    # 录屏镜头跳过画面交叉:自录屏展示 APP 动画/人群 ≠ 需动画/需群演(录屏归属另查)
                    hit_crowd = _signal_hit(scene, CROWD_SIGNALS)
                    if hit_crowd:
                        issues.append("R3: 表%d 镜%d 标「手机直拍」但画面含群演信号 %s → 一人拍不了,应标「需帮手/需群演」" % (ti, si, hit_crowd))
                    hit_anim = _signal_hit(scene, ANIM_SIGNALS)
                    if hit_anim:
                        issues.append("R3: 表%d 镜%d 标「手机直拍」但画面含动画信号 %s → 应标「需动画」" % (ti, si, hit_anim))
                    hit_soft = _signal_hit(scene, ANIM_SOFT)
                    if hit_soft:
                        warnings.append("R3w: 表%d 镜%d 标「手机直拍」但画面含后期合成 %s → 背景素材应标「需素材」,自拍主体可标「手机直拍(注明后期抠像)」" % (ti, si, hit_soft))
                if "需帮手" in diff and not any(w in diff for w in ("朋友", "帮拍", "1人", "两人", "2人", "同事", "位", "个")):
                    issues.append("R3: 表%d 镜%d 标「需帮手」但未注明人数(应注明'需 1 个朋友'或'2 个同事')" % (ti, si))
            elif creator == "team" and scene and diff:
                hit_crowd = _signal_hit(scene, CROWD_SIGNALS)
                if hit_crowd and "录屏" not in diff and not any(w in diff for w in ("群演", "群舞", "帮手", "人群", "素材")):
                    warnings.append("R3w: 表%d 镜%d 画面含群演信号 %s 但拍摄难度未标「需群演/需帮手/需素材」" % (ti, si, hit_crowd))
                hit_anim = _signal_hit(scene, ANIM_SIGNALS)
                if hit_anim and "录屏" not in diff and not any(w in diff for w in ("动画", "素材", "特效", "CG")):
                    warnings.append("R3w: 表%d 镜%d 画面含动画信号 %s 但拍摄难度未标「需动画/需素材」" % (ti, si, hit_anim))
            # 录屏归属(通用):画面含「录屏」须标注归属;他人/现成录屏不得标手机直拍
            if scene and "录屏" in scene:
                if "录屏" not in diff and "需素材" not in diff:
                    warnings.append("R3w: 表%d 镜%d 画面含「录屏」但拍摄难度未标注录屏归属(自录屏→手机直拍(录屏);他人/现成→需素材)" % (ti, si))
                elif "手机直拍" in diff and any(w in scene for w in ("他人", "现成", "下载", "网上")):
                    warnings.append("R3w: 表%d 镜%d 标「手机直拍(录屏)」但画面含现成/他人录屏来源 → 应标「需素材」" % (ti, si))
            # 素材来源诚实性(非录屏场景):标手机直拍但画面含外部素材来源词 → ⚠ 应标需素材
            if scene and "手机直拍" in diff and "录屏" not in scene:
                src = [w for w in ("他人", "现成", "下载", "网图", "素材网站", "视频素材") if w in scene]
                if src:
                    warnings.append("R3w: 表%d 镜%d 标「手机直拍」但画面含外部素材来源 %s → 应标「需素材」" % (ti, si, src))
    return issues, warnings


def extract_sidecar_json(text):
    """从脚本里提取「讯飞生态就绪 sidecar」后的 JSON 数组(平衡括号扫描,跳过字符串内的括号)。无则 None。"""
    idx = text.find("sidecar")
    if idx < 0:
        return None
    rest = text[idx:]
    m = re.search(r"\[\s*\{", rest)   # 对象数组起点 [{(跳过 [1] / [需补充] 这类引用)
    if not m:
        return None
    start = m.start()
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(rest)):
        ch = rest[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return rest[start:i + 1]
    return None


def _schema_path():
    """assets/sidecar.schema.json 相对本脚本的路径。"""
    import os
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sidecar.schema.json")


def _validate_prop(value, ps, path):
    """校验单属性(JSON Schema 子集:type/enum/minimum/maximum/minLength)。"""
    issues = []
    t = ps.get("type")
    TYPE_MAP = {"string": str, "integer": int, "number": (int, float), "boolean": bool}
    if t in TYPE_MAP:
        if t in ("integer", "number") and isinstance(value, bool):
            issues.append("R4: %s 须 %s,得 bool" % (path, t))
        elif t == "integer" and isinstance(value, float):
            issues.append("R4: %s 须 integer,得 float" % path)
        elif not isinstance(value, TYPE_MAP[t]):
            issues.append("R4: %s 须 %s,得 %s" % (path, t, type(value).__name__))
    if "enum" in ps and value not in ps["enum"]:
        issues.append("R4: %s 值 %r 不在 enum %s" % (path, value, ps["enum"]))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if ps.get("minimum") is not None and value < ps["minimum"]:
            issues.append("R4: %s 值 %s < minimum %s" % (path, value, ps["minimum"]))
        if ps.get("maximum") is not None and value > ps["maximum"]:
            issues.append("R4: %s 值 %s > maximum %s" % (path, value, ps["maximum"]))
    if ps.get("minLength") is not None and isinstance(value, str) and len(value) < ps["minLength"]:
        issues.append("R4: %s 长度 %d < minLength %d" % (path, len(value), ps["minLength"]))
    return issues


def _validate_schema(data, schema, path):
    """JSON Schema 子集校验:array/object/required/properties/items/additionalProperties/minItems。

    注:properties 仅校验标量(type/enum/min/max/minLength),不递归嵌套 object/array;
    当前 sidecar.schema.json 全标量字段,够用;未来加嵌套需扩展。
    """
    issues = []
    t = schema.get("type")
    if t == "array":
        if not isinstance(data, list):
            return ["R4: %s 须为数组" % path]
        if schema.get("minItems") and len(data) < schema["minItems"]:
            issues.append("R4: %s 数组长度 %d < minItems %d" % (path, len(data), schema["minItems"]))
        items = schema.get("items")
        if items:
            for i, item in enumerate(data, 1):
                issues += _validate_schema(item, items, "%s#%d" % (path, i))
    elif t == "object":
        if not isinstance(data, dict):
            return ["R4: %s 须为对象" % path]
        props = schema.get("properties", {})
        for r in schema.get("required", []):
            if r not in data:
                issues.append("R4: %s 缺必填字段 %s" % (path, r))
        if schema.get("additionalProperties") is False:
            for k in data:
                if k not in props:
                    issues.append("R4: %s 未知字段 %s(additionalProperties:false)" % (path, k))
        for k, v in data.items():
            if k in props:
                issues += _validate_prop(v, props[k], "%s.%s" % (path, k))
    return issues


def check_sidecar(text):
    """R4:若脚本含讯飞 sidecar,加载 assets/sidecar.schema.json 做 JSON Schema 子集校验(required/type/enum/range/additionalProperties)。无 sidecar 则跳过(可选输出)。"""
    import json
    import os
    raw = extract_sidecar_json(text)
    if raw is None:
        if "sidecar" in text.lower():
            return ["R4: 检测到 sidecar 关键词但无法提取 JSON 数组(应形如 [{...}];若是对象 {...} 须改为数组)"]
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return ["R4: sidecar JSON 解析失败: %s" % e]
    sp = _schema_path()
    if not os.path.exists(sp):
        return ["R4: 找不到 assets/sidecar.schema.json,无法做 schema 校验"]
    with open(sp, encoding="utf-8") as f:
        schema = json.load(f)
    return _validate_schema(data, schema, "sidecar")


def print_table_report(label, detail, total, est):
    print("  [%s] %d 镜,总 %d 字,÷3.7 ≈ %.1fs" % (label, len(detail), total, est))
    for idx, cnt, dur, limit, ok, txt in detail:
        flag = "✓" if ok else "✗超"
        preview = txt if len(txt) <= 16 else txt[:16] + "…"
        print("    镜%d %d字/%.0fs(上限%.0f)%s %s" % (idx, cnt, dur, limit, flag, preview))


def main():
    ap = argparse.ArgumentParser(
        description="短视频脚本合规核验(字数 + 钩子 + 拍摄,多规则)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("file", nargs="?", help="脚本 markdown 文件(自动解析分镜表)")
    ap.add_argument("--shots", help='内联模式(仅 R1):"4:口播一,5:口播二"')
    ap.add_argument("--target", type=float, help="目标总时长(秒)")
    ap.add_argument("--creator", choices=["personal", "team"], help="覆盖拍摄条件(默认从文件解析)")
    args = ap.parse_args()

    all_issues = []
    all_warnings = []

    if args.shots:
        shots = []
        for chunk in args.shots.split(","):
            if ":" not in chunk:
                continue
            d, t = chunk.split(":", 1)
            dur = parse_duration(d)
            t = clean_text(t)
            if dur and t:
                shots.append((dur, t, "", ""))
        if not shots:
            sys.exit("✗ 未解析到镜头")
        detail, total, est, over, iss, warns = check_wordcount(shots, args.target)
        print_table_report("内联", detail, total, est)
        all_issues += iss
        all_warnings += warns
        print("")
    elif args.file:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
        tables = parse_tables(text)
        if not tables:
            sys.exit("✗ 未解析到分镜表(须含「镜头」「口播」列表头)")
        creator = args.creator or parse_creator(text)
        creator_missing = creator is None
        if creator_missing:
            creator = "personal"   # 未识别拍摄条件 → 按 SKILL 默认(个人创作者)保守校验,不静默跳过
        print("拍摄条件: %s%s" % (creator, " (未识别'拍摄条件:'行,按个人创作者保守处理)" if creator_missing else ""))
        print("")
        for ti, shots in enumerate(tables, 1):
            detail, total, est, over, iss, warns = check_wordcount(shots, args.target)
            print_table_report("分镜表%d" % ti, detail, total, est)
            all_issues += iss
            all_warnings += warns
        print("")
        all_issues += check_hooks(text)                    # R2
        iss, warns = check_shooting_compliance(tables, creator)  # R3
        all_issues += iss
        all_warnings += warns
        is_drama = bool(re.search(r"风格[:：]\s*[^\n|]*剧情", text))
        all_warnings += check_redflags(tables, is_drama)   # R5(非阻断)
        all_warnings += check_attack(tables, is_drama)     # R7w 攻击性台词(非阻断)
        all_issues += check_illegal(tables)                # R7(阻断,原则7类别词)
        if creator_missing:
            all_warnings.append("拍摄条件行未识别,已按个人创作者保守校验——请确认写「拍摄条件:个人创作者」或「拍摄条件:小团队」")
        all_issues += check_sidecar(text)                  # R4
    else:
        ap.print_help()
        sys.exit("\n示例: python3 verify-script.py examples/01-product-seed.md --target 30")

    print("=" * 48)
    for w in all_warnings:
        print("  ⚠ " + w)
    if all_issues:
        print("发现 %d 项违规:" % len(all_issues))
        for x in all_issues:
            print("  ✗ " + x)
        sys.exit(1)
    print("✓ 全部规则通过")
    sys.exit(0)


if __name__ == "__main__":
    main()
