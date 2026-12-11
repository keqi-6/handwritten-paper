# hwpaper

把纯文本论文排版成**信纸风格的手写体 PDF**。

输入是一份带标记的纯文本（标题、摘要、正文、参考文献），输出是一页页看起来像写在横线信纸上的稿件：字体混排、逐字抖动、行有轻微倾斜、偶尔有墨渍。

![效果示例](docs/demo.jpg)

> 这是排版工具，不是字迹伪造工具。它的效果来自开源手写字体 + 随机扰动，和你本人的笔迹无关，也经不起放大逐字比对。把它用在哪里，请自行判断是否符合所在课程或机构的规定。

## 原理

- **信纸**：横向红线按给定的 `line_y` 逐条画出（可从参考页扫线上量出来，见下文）；抬头和页脚可以从你自己的信纸扫描件里裁出来贴上。
- **文字**：逐字渲染。字体从一到多个手写字体里按权重随机取（需自备字体文件），每个字的字号、旋转、墨色、水平位置都加一点扰动。
- **行**：整行先按 `shear_deg` 右倾，再叠上倾斜、基线摆动和行位置随机，所以每行不会落在完全相同的水平线上。
- **折行**：按“字宽单位”排版，中文算 1 个字，半角算 0.5 个字；标点不允许出现在行首，末行过短时会回收一个字重排。

## 快速开始

```bash
pip install -r requirements.txt

# 1. 准备字体（不随仓库分发，见下文）
# 2. 改 config.example.json 里的 fonts 路径
python hwpaper.py --config config.example.json --text paper.example.txt --out demo.pdf
```

加上 `--png-dir out/` 可以同时导出每页 PNG，方便逐页检查。

## 文本格式

```
#TITLE 论文题目
#ABSTRACT
摘要第一段
摘要第二段
#KEYWORDS
关键词一；关键词二
#BODY
##1 一级标题
###1.1 二级标题
正文段落，一行一段，不要加标记。
#REFS
[1] 作者. 题名[J]. 刊名, 年, 卷(期): 页码.
```

## 标定版式

不同学校的信纸横线位置不一样。拿一张你的参考页（扫描或导出成 PNG），跑：

```bash
python measure.py assets/reference_page.png --json
```

把输出里的 `line_y`、`lines_per_page`、`margin_left`、`margin_right` 贴进 `config.json` 的 `layout` 段。`chars_per_line` 和 `char_pitch` 决定一行放几个字，按 `(margin_right - margin_left) / chars_per_line` 估算即可。

顺手可以把参考页顶部（抬头）和底部（页脚）裁成 PNG，填到 `letterhead.header_image` / `footer_image`，就得到一张完整的信纸背景。

## 字体

仓库不含字体文件。需要准备 2–3 个风格接近的**手写体**（中文字重差异能让混排更自然），例如：

- [JasonHandwriting](https://github.com/jasonhandwriting/JasonHandwriting)（SIL OFL）
- [Yozai 悠哉字体](https://github.com/lxgw/yozai-font)（SIL OFL）

放进 `fonts/`，把 `config.json` 里的路径和权重改好。最后一项 `fallback_font` 用来兜底缺字，建议选覆盖全的字体（比如 Yozai）。

## 参数速查

| 字段 | 作用 |
| --- | --- |
| `layout.font_size` / `char_pitch` | 字高和字距，决定一行能放多少字 |
| `layout.lines_per_page` | 每页行数，末行下方要留出页脚空间 |
| `ink.shear_deg` | 整行右倾角度，中文手写一般 6–10° |
| `ink.bold` | 描边宽度，0 是细笔画，1–2 更粗 |
| `cover.*` | 封面，默认关闭；字段位置按你的模板调 |

## 已知限制

- 只有正文字体是手写的，封面上的课程名等印刷文字仍需系统的宋体/黑体。
- 缺字会回退到 `fallback_font`，观感会有轻微不一致；交付前建议逐页看一眼。
- 长英文词会在半角格里挤一点，必要时手动断行。
- 生成结果里没有真实的书写压力、连笔和重复修改，靠得越近看越像“字体”，不像“手写”。

## 许可

代码 MIT。字体、信纸模板、校徽等素材的版权归各自权利人，不在本仓库中分发。
