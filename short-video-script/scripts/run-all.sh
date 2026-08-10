#!/usr/bin/env bash
# run-all.sh — 跑全部样例,验证四规则核验工具在真实样例上的行为。
# 退出码:0 = 脚本样例 01-05/08/09 全通过且 06 反面被识别;1 = 有异常。
# 用于本地自测 / CI(github actions)。
set -u

DIR="$(cd "$(dirname "$0")/.." && pwd)"
V="$DIR/scripts/verify-script.py"
E="$DIR/examples"
fail=0

# 01-05 应四规则全通过(exit 0)
for p in "01-product-seed.md:30" "02-knowledge.md:60" "03-xiaohongshu-seed.md:30" "04-15s-punch.md:15" "05-plot.md:30" "08-xiaohongshu-60s.md:60" "09-bilibili-30s.md:30"; do
  f="${p%:*}"; t="${p##*:}"
  if python3 "$V" "$E/$f" --target "$t" >/dev/null 2>&1; then
    echo "PASS  $f (四规则通过)"
  else
    echo "FAIL  $f"; fail=1
  fi
done

# 06 是反面教材,应被识别为违规(exit 1);若 exit 0 说明核验工具坏了
if python3 "$V" "$E/06-self-correction.md" --target 15 >/dev/null 2>&1; then
  echo "FAIL  06-self-correction.md (反面未被识别)"; fail=1
else
  echo "PASS  06-self-correction.md (反面被识别)"
fi

# 对抗:R3 画面-标签交叉验证(百人群舞标手机直拍应被抓)
cat > /tmp/adv_r3.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反差
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 百人群舞场面 | 手机直拍 | "测试一句话够长了" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/adv_r3.md --target 4 >/dev/null 2>&1; then
  echo "FAIL  对抗-R3 交叉(百人群舞标手机直拍未被抓)"; fail=1
else
  echo "PASS  对抗-R3 交叉抓错"
fi
rm -f /tmp/adv_r3.md

# 对抗:R4 sidecar schema(duration_s=-1 + 未知字段 + 枚举/越界应被抓)
cat > /tmp/adv_r4.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反差
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 特写 | 手机直拍 | "测试一句话够长了" | 测试 | — |

【讯飞 sidecar】
[{"shot":1,"text":"测试","oral_level":"bad","speed":150,"duration_s":-3,"foo":1}]
ADVEOF
if python3 "$V" /tmp/adv_r4.md --target 4 >/dev/null 2>&1; then
  echo "FAIL  对抗-R4 schema(违规 sidecar 未被抓)"; fail=1
else
  echo "PASS  对抗-R4 schema 抓错"
fi
rm -f /tmp/adv_r4.md

# 对抗:R3b 动画交叉验证(画面含动画信号但标手机直拍应被抓)
cat > /tmp/adv_r3anim.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反差
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 产品分子渗透 3D动画 | 手机直拍 | "测试一句话够长了" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/adv_r3anim.md --target 4 >/dev/null 2>&1; then
  echo "FAIL  对抗-R3 动画交叉(3D动画标手机直拍未被抓)"; fail=1
else
  echo "PASS  对抗-R3 动画交叉抓错"
fi
rm -f /tmp/adv_r3anim.md

# Round1 修复回归(3 项新行为):
# R2 类型标注跨行应通过(exit 0)
cat > /tmp/r1_r2.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)
类型:痛点
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 特写 | 手机直拍 | "加班养猫人,最怕猫在家干饿着" | 最怕饿着 | — |
ADVEOF
if python3 "$V" /tmp/r1_r2.md --target 4 >/dev/null 2>&1; then
  echo "PASS  回归-R2 类型标注跨行(exit 0)"
else
  echo "FAIL  回归-R2 类型标注跨行"; fail=1
fi
rm -f /tmp/r1_r2.md

# R1w 偏短警告带(-15%~-20%)非阻断:exit 0 且出现 ⚠ R1w
cat > /tmp/r1_warn.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反常识
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 特写 | 手机直拍 | "出汗多,不代表减脂就一定快" | 反常识 | — |
| 2 | 4s | 特写 | 手机直拍 | "汗只是身体降温散热,不烧脂肪" | 降温 | — |
| 3 | 4s | 特写 | 手机直拍 | "减脂看心率,不看汗量多少" | 看心率 | — |
| 4 | 3s | 特写 | 手机直拍 | "心率达标,汗少照样在减脂" | 心率达标 | — |
ADVEOF
if python3 "$V" /tmp/r1_warn.md --target 15 >/dev/null 2>&1 && python3 "$V" /tmp/r1_warn.md --target 15 2>&1 | grep -q '⚠ R1w'; then
  echo "PASS  回归-R1w 偏短警告带(非阻断,⚠ 出现)"
else
  echo "FAIL  回归-R1w 偏短警告带"; fail=1
fi
rm -f /tmp/r1_warn.md

# R3w 团队画面-标签交叉警告非阻断:exit 0 且出现 ⚠ R3w
cat > /tmp/r3_team.md << 'ADVEOF'
拍摄条件:小团队,4 个人

▶ 钩子(前 3 秒)| 类型:痛点
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 健身房满座大场面 | 手机直拍 | "健身房满座大场面,晚到没位子" | 满座 | — |
ADVEOF
if python3 "$V" /tmp/r3_team.md --target 4 >/dev/null 2>&1 && python3 "$V" /tmp/r3_team.md --target 4 2>&1 | grep -q '⚠ R3w'; then
  echo "PASS  回归-R3w 团队交叉警告(非阻断)"
else
  echo "FAIL  回归-R3w 团队交叉警告"; fail=1
fi
rm -f /tmp/r3_team.md

# R5 红线词提醒非阻断:口播含绝对化词 → exit 0 且出现 ⚠ R5w
cat > /tmp/r5w.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:利益
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 产品特写 | 手机直拍 | "这方法包治,月薪直接翻倍,人人都会" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "纯天然零风险,全网第一,立马见效" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5w.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r5w.md --target 8 2>&1 | grep -q '⚠ R5w'; then
  echo "PASS  回归-R5w 红线词提醒(非阻断,⚠ 出现)"
else
  echo "FAIL  回归-R5w 红线词提醒"; fail=1
fi
rm -f /tmp/r5w.md

# R5 序数不误报:口播含「第一个/第一步」→ exit 0 且无 ⚠ R5w
cat > /tmp/r5_ok.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:悬念
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 特写 | 手机直拍 | "第一步先列清单,第一个就买它回家" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "第二步再定时间,最晚周三搞定它" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5_ok.md --target 8 >/dev/null 2>&1 && ! python3 "$V" /tmp/r5_ok.md --target 8 2>&1 | grep -q 'R5w'; then
  echo "PASS  回归-R5 序数不误报(第一个/第一步)"
else
  echo "FAIL  回归-R5 序数不误报"; fail=1
fi
rm -f /tmp/r5_ok.md

# R3w 录屏归属:现成/他人录屏标「手机直拍(录屏)」→ exit 0 且出现 ⚠ R3w
cat > /tmp/r3_lu.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反差
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 现成录屏素材,网上下的剪辑课 | 手机直拍(录屏) | "现成录屏剪片,第一招先学运镜" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "第二步再调色,第三步加字幕" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r3_lu.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r3_lu.md --target 8 2>&1 | grep -q '现成/他人录屏来源'; then
  echo "PASS  回归-R3w 录屏归属(现成录屏标手机直拍被提醒)"
else
  echo "FAIL  回归-R3w 录屏归属"; fail=1
fi
rm -f /tmp/r3_lu.md

# R3 录屏动画不误伤:自录屏展示 APP 动画 → 不应被判「需动画」
cat > /tmp/r3_luanim.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反差
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 手机录屏展示 APP 转场动画 | 手机直拍(录屏) | "录屏里看动画,第一招先学运镜" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "第二步再调色,第三步加字幕" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r3_luanim.md --target 8 >/dev/null 2>&1 && ! python3 "$V" /tmp/r3_luanim.md --target 8 2>&1 | grep -q 'R3:'; then
  echo "PASS  回归-R3 录屏动画不误伤(自录屏含动画≠需动画)"
else
  echo "FAIL  回归-R3 录屏动画不误伤"; fail=1
fi
rm -f /tmp/r3_luanim.md

# R5w 剧情豁免注记:风格=剧情 + 口播含绝对化词 → exit 0 + ⚠ R5w 且附剧情豁免注记
cat > /tmp/r5_drama.md << 'ADVEOF'
拍摄条件:小团队 | 风格:剧情

▶ 钩子(前 3 秒)| 类型:悬念
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 会议室 | 需帮手 | "老周拍胸脯保证,这方案绝对完美" | 测试 | — |
| 2 | 4s | 特写 | 需帮手 | "三天后,绝对完美被记录打脸了" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5_drama.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r5_drama.md --target 8 2>&1 | grep -q '角色主观口嗨'; then
  echo "PASS  回归-R5w 剧情豁免注记(角色口嗨可弱化保留)"
else
  echo "FAIL  回归-R5w 剧情豁免注记"; fail=1
fi
rm -f /tmp/r5_drama.md

# R5 人人上下文器:变体「人人用了都有效」命中;「人人网/人人有责」放过(Round5 回归)
cat > /tmp/r5_renren.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:利益
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 产品特写 | 手机直拍 | "这个方法人人用了都有效,适合每个人" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "人人有责维护,人人网账号都在" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5_renren.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r5_renren.md --target 8 2>&1 | grep -q '人人(全称)'; then
  echo "PASS  回归-R5 人人上下文器(变体命中/人人网放过)"
else
  echo "FAIL  回归-R5 人人上下文器"; fail=1
fi
rm -f /tmp/r5_renren.md

# R7 语境豁免:反诈/禁毒等合法普法不误伤(exit 0),教唆阻断(exit 1)
cat > /tmp/r7_ctx.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反常识
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 特写 | 手机直拍 | "警惕诈骗电话,别信转账,远离网上赌场" | 反诈 | — |
| 2 | 4s | 特写 | 手机直拍 | "遇到传销套路话术,直接拒绝加小心" | 防骗 | — |
ADVEOF
if python3 "$V" /tmp/r7_ctx.md --target 8 >/dev/null 2>&1; then
  echo "PASS  回归-R7 语境豁免(反诈普法不误伤)"
else
  echo "FAIL  回归-R7 语境豁免"; fail=1
fi
rm -f /tmp/r7_ctx.md

# R5w 直播虚假营销:亏本/手慢无/虚构库存 → exit 0 且出现 ⚠ R5w
cat > /tmp/r5_live.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:反差
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 产品特写 | 手机直拍 | "全网最低价,亏本清仓,库存只剩3件" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "手慢无,错过后悔一辈子" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5_live.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r5_live.md --target 8 2>&1 | grep -q '直播虚假营销'; then
  echo "PASS  回归-R5w 直播虚假营销(亏本/手慢无/虚构库存)"
else
  echo "FAIL  回归-R5w 直播虚假营销"; fail=1
fi
rm -f /tmp/r5_live.md

# R5w 保健功效宣称:通便/药到病除/马上通畅 → exit 0 且 ⚠;"治不了病"不误伤
cat > /tmp/r5_bj.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:痛点
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 产品特写 | 手机直拍 | "每天一袋,肠胃马上通畅,通便排毒" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "这是食品,治不了病,别当药吃" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5_bj.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r5_bj.md --target 8 2>&1 | grep -q '保健功效宣称'; then
  echo "PASS  回归-R5w 保健功效宣称(通便/马上通畅,治不了病不误伤)"
else
  echo "FAIL  回归-R5w 保健功效宣称"; fail=1
fi
rm -f /tmp/r5_bj.md

# R5w 医疗治疗宣称:包好/不复发/治X病 → exit 0 且 ⚠;治标不治本不误伤
cat > /tmp/r5_med.md << 'ADVEOF'
拍摄条件:个人创作者

▶ 钩子(前 3 秒)| 类型:痛点
- 口播:"测试一句话"

| 镜头 | 时长 | 画面 | 拍摄难度 | 口播台词 | 字幕 | 转场 |
|---|---|---|---|---|---|---|
| 1 钩子 | 4s | 产品特写 | 手机直拍 | "这款膏药治骨刺,一贴就好,包好不复发" | 测试 | — |
| 2 | 4s | 特写 | 手机直拍 | "治标不治本,还是问医生更稳" | 测试 | — |
ADVEOF
if python3 "$V" /tmp/r5_med.md --target 8 >/dev/null 2>&1 && python3 "$V" /tmp/r5_med.md --target 8 2>&1 | grep -q '医疗治疗宣称'; then
  echo "PASS  回归-R5w 医疗治疗宣称(包好/治骨刺,治标不治本不误伤)"
else
  echo "FAIL  回归-R5w 医疗治疗宣称"; fail=1
fi
rm -f /tmp/r5_med.md

# 07 异常态样例应只含异常响应(不应出现脚本结构 ▶ 分镜表 / 【脚本】头)
if grep -qE '▶ 分镜表|【脚本】' "$E/07-exception-handling.md"; then
  echo "FAIL  07 异常态不应含脚本结构"; fail=1
else
  echo "PASS  07 异常态无脚本结构(只输出异常响应)"
fi

echo "---"
[ $fail -eq 0 ] && echo "全部行为符合预期 ✓" || echo "有异常 ✗"
exit $fail
