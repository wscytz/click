# Click · 短视频脚本工程师

> **咔嚓一声,脚本就绪**——把想法变成能直接照着拍的短视频分镜。

科大讯飞 2026 AI 开发者大赛 · 全场景内容智能创作 Skill 赛道 · 方向 #2「视频脚本智能生成」
作者:[wscytz](https://github.com/wscytz)

## 这是什么

一个 Claude Code Agent Skill:把主题 / 产品 / 卖点变成**能直接照着拍**的短视频分镜脚本(钩子 + 分镜表 + 口播 + 字幕 + 时长 + **拍摄难度** + 自检评分),而不是一段口播文案。

## 快速验证

```bash
bash short-video-script/scripts/run-all.sh   # 期望:25 项全 PASS
```

## 目录

- [`short-video-script/`](short-video-script/) — Skill 本体(SKILL.md + 七规则核验工具 + 9 样例 + CI),详见其 [README](short-video-script/README.md)
- [`short-video-script-tests/`](short-video-script-tests/) — 10 轮 subagent 测试留档(43 产物 + 10 份分诊报告),展示七规则核验的演进与覆盖
- `short-video-script.zip` — 提交包(内容同 `short-video-script/`)

## 核心机制

**七规则可执行核验**(R1 字数 / R2 钩子 / R3 拍摄交叉 / R4 sidecar·schema / R5 红线词 / R7 违法词 / R7w 攻击性台词),纯标准库、零依赖,退出码可进 CI——把「字数 / 钩子 / 拍摄 / sidecar / 红线 / 安全」从软自评变成可执行硬指标。
