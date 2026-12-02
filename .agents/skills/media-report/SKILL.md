---
name: media-report
description: 月度影音报告（taste-wrapped）。每月写月报并用 Gmail 发出、补发漏掉的月份、按要求重写再发一次、改写作风格、回答关于听歌看片数据的问题时使用。Monthly music-and-film report for a taste-wrapped repo - write and email it, backfill missed months, rewrite and send again, edit the writing style, answer questions about the data.
---

# 月度影音报告

这个仓库每天由 GitHub Actions 抓听歌（ListenBrainz）和观影（Letterboxd）记录，每月 1 号算好上个月的统计。**你的工作是把统计写成一封排版好看、表面平淡但处处是观察的月报，配上一份手机上能滑动翻页的幻灯片，用用户的 Gmail 发给用户，再把月报和幻灯片存回仓库。**

## 仓库里有什么

| 路径 | 是什么 | 你能不能改 |
| --- | --- | --- |
| `config.yaml` | 用户配置：`language`（zh/en）、`tone`（mild/default/sharp，旧仓库里可能还叫 `roast_level`）、`timezone`、`report.hour` | 只在用户要求时改 |
| `persona.md` | 写作风格：语气、能观察什么、绝不碰什么 | 用户要求时改 |
| `reports/YYYY-MM/facts.md` | **事实清单**，代码算好的数字。月报里的数字只能来自这里 | 不改 |
| `reports/YYYY-MM/email.md` | 代码生成的模板版报告，兜底用 | 不改 |
| `reports/YYYY-MM/roast.md` | 你写的月报。**存在就表示这个月已经发过** | 你来写 |
| `reports/YYYY-MM/slides.html` | 幻灯片，一个自带全部内容的网页文件。GitHub 统计时先生成只有数据的版本，你写完月报后重新生成 | 用命令生成，不手改 |
| `data/stats/YYYY-MM.json` | 完整统计 JSON | 不改 |
| `data/listens/`、`data/films/`、`data/tmdb/` | 原始记录，每月一个文件 | 不改 |
| `.claude/skills/media-report/email-template.html` | 邮件 HTML 骨架 | 不改 |
| `.github/workflows/slides.yml` | `roast.md` 推上来后自动重新生成 `slides.html`，兜底用 | 不改 |

## 铁律

1. **数字和名字只能来自 `facts.md`。** 不要自己加减乘除，不要换算单位，不要补充清单里没有的事实（比如歌手国籍、电影获奖）。清单说「不要写」的项就不写。
2. **邮件是写给人看的月报，不是工作记录。** 正文里不能出现命令、文件路径、仓库名、分支、「我读取了……」「核对结果……」之类的过程说明，也不能出现 Markdown 符号。
3. **收件人地址只用定时任务提示词或用户在对话里给的那个**，不要写进仓库任何文件（公开仓库谁都能看到）。
4. **只提交 `reports/*/roast.md` 和 `reports/*/slides.html`**（改写作风格时是 `persona.md`），不动 `data/` 和工作流。
5. 守住 `persona.md` 里「不用的语言」和「绝不碰」的线，任何语气档位都一样。
6. **不自称毒舌，不预告吐槽。** 月报里不出现「毒舌」「吐槽」「损」「来吧」这类词，也不用夸张的开场；开头就是一句平常的「以下是你 X 月的听歌和观影总结」（英文：Here is your summary for November.）。有趣的地方靠把数据拆开、换个角度重新摆出来，不靠形容词。
7. **月份已经结束。** 写的是一个过完的月份，不要写「这个月还没过完」「已经开始……了」之类关于时间进度的推测，也不要猜测数据之外的原因。

## 流程一：每月写报告（定时任务执行这个）

需要的输入：收件邮箱（在定时任务提示词里）。

1. **拿到最新仓库**：工作目录里通常已经有仓库，先 `git pull`。没有的话先把仓库加进来再克隆。
2. **找出要发的月份**：列出 `reports/` 下所有「有 `facts.md` 但没有 `roast.md`」的月份，从旧到新。
   - 一次最多发最近 3 个月；更早的漏发月份只在最后的总结里提一句，等用户说要再补。
   - 按 `config.yaml` 的时区算出「上个月」。如果上个月连 `facts.md` 都还没有，说明 GitHub 统计还没跑完：**不写、不发**，在总结里说「上月统计还没就位，下次运行会补发」，然后照常处理其他漏发月份。
   - 一个要发的月份都没有，就直接结束，总结一句「没有需要发的月报」。
3. **防重复**：如果能搜 Gmail，先搜一下这个月的邮件标题（见第 7 步的标题格式），已经发过就不再发，只补存 `roast.md`。
4. **读材料**：这个月的 `facts.md`、`persona.md`、`config.yaml`。如果有上个月的 `roast.md`，也读一下，别重复上个月的观察角度；可以回扣（「上个月还在循环 X，这个月已经换成 Y 了」），前提是两边的数字都在各自的 `facts.md` 里。
5. **写月报**，存成 `reports/YYYY-MM/roast.md`，结构如下（语言照 `config.yaml` 的 `language`，语气照 `tone` 和 `persona.md`）：

   ```markdown
   ---
   month: 2026-11
   tone: default
   sent_at: 2026-12-01T11:05+08:00
   ---

   # 2026 年 11 月影音报告

   以下是你 11 月的听歌和观影总结。

   > 本月关键词：一个平静、准确、略带反差的短语（比如「23 点以后的 Radiohead」）

   ## 🎧 听歌
   2 到 4 段。先交代总量，再挑 2 到 3 个最有反差的数据展开（Top 艺人占比、单曲循环之王、深夜比例、新艺人……）。一本正经地陈述，让读的人自己发现好笑的地方。

   ## 🎬 观影
   2 到 3 段。总量、评分人格、最高分和最低分的反差、年代或类型偏好。

   ## 小结
   2 到 3 句，用平淡的语气把这个月概括一下。不说教，不给建议。
   ```

   - 中文正文 400 到 800 字，英文 250 到 500 词。稀薄月写短一点。
   - 没配的数据源（清单里写了「不写」）整个部分去掉。
   - Top 榜单可以用短列表，但不要把清单整段照抄，挑有反差的写。
6. **逐条核对**：把月报里每个数字、歌名、片名、艺人名、日期挑出来，在 `facts.md` 里逐一找到原文。找不到的删掉或改成清单里的说法。百分比、小时数要和清单一字不差。这一步只在你自己心里做，不写进月报和邮件。
7. **生成幻灯片**：先把 `roast.md` 存好（frontmatter 的 `sent_at` 先空着），然后在仓库根目录运行：

   ```sh
   pip install "taste-wrapped @ git+https://github.com/MichaelLiuzy/taste-wrapped@<版本>"
   taste-wrapped slides --month YYYY-MM
   ```

   `<版本>` 取 `.github/workflows/report.yml` 里 `TASTE_WRAPPED_REF` 的值。这会用统计数字和你的 `roast.md` 重写 `reports/YYYY-MM/slides.html`：封面取 `> 本月关键词：` 那一行，「关于听歌」「关于观影」两页取 🎧、🎬 两部分的段落，最后一页取「小结」，所以月报要保持第 5 步的结构。装不上或运行失败就用仓库里已有的 `slides.html`（只有数据页），照常往下走，在总结里提一句。
8. **发布成 Claude 网页**（只有能发布 Artifact 的 Claude 才做这步，其他 agent 跳过）：把 `slides.html` 发布成一个 Artifact（默认私有，只有用户自己能看），记下它的链接。图标用 `music`。这是重写的同一个月份、`roast.md` 里已经有 `slides_page:` 链接时，更新那个 Artifact，不要新建。发布失败就跳过这步，只发附件。
9. **发邮件**：用 Gmail 连接器的 `send_message`，`to` 填收件邮箱。
   - 标题：中文 `🎧🎬 你的 2026 年 11 月影音月报`，英文 `🎧🎬 Your November 2026 in music and film`。
   - `htmlBody`：读 `email-template.html`，把月报正文转成 HTML 填进去（标题、称号、各部分的 `<h2>`、段落 `<p>`、列表 `<ul><li>`），去掉 frontmatter。样式只用模板里已有的内联样式。
   - `body`：同一份内容的纯文本版，不带任何 Markdown 符号。
   - **附件**：把 `slides.html` 作为附件，`filename` 用 `影音报告-YYYY-MM.html`（英文 `taste-wrapped-YYYY-MM.html`），`mimeType` 是 `text/html`。工具说明里支持文件引用时用文件引用，不然用 base64。
   - **幻灯片按钮**：第 8 步有链接时，把模板的 `{{SLIDES}}` 换成模板注释里的按钮写法，链接填那个 Artifact；纯文本末尾加一行「在手机上翻看幻灯片：<链接>」（英文：Swipe through the slides: <链接>）。没有链接时，`{{SLIDES}}` 换成模板注释里的「附件提示」那一句，纯文本末尾也加这一句。
   - 发送失败（比如只能存草稿），就改成存草稿，`roast.md` 照样保存，在总结里说「已存成草稿，请到 Gmail 草稿箱点发送」。
10. **存回仓库**：`sent_at` 填实际发送时间（用户时区）；有 Claude 网页时 frontmatter 再加一行 `slides_page: <链接>`。`git add reports/YYYY-MM/roast.md reports/YYYY-MM/slides.html`，提交信息 `roast: YYYY-MM`，推到默认分支（先 `git pull --rebase`，GitHub 可能刚提交过）。被拒绝的话推到一个新分支，并在总结里说明「月报已发出，但没能存回 main」。
11. **总结**：两三句话：发了哪几个月、发到哪里、幻灯片链接、有没有没就位或没发出的。

## 流程二：重写再发一次

用户说「把 11 月重写一遍，犀利一点」之类的话时：

1. 读那个月的 `facts.md`、`persona.md`、现有的 `roast.md`。
2. 按用户这次的要求重写（只影响这一次，不改 `config.yaml`，除非用户说「以后都这样」）。
3. 照流程一的第 6 到 10 步核对、重新生成幻灯片、更新原来的 Claude 网页、发送、覆盖 `roast.md`。标题后面加「（重写版）」/「(rewrite)」，frontmatter 里 `tone` 写这次实际用的档位，再加一行 `rewrite_note:` 记下用户的要求。

## 幻灯片

`reports/YYYY-MM/slides.html` 是一个不联网也能打开的网页文件，竖屏，上滑或轻点翻页。数据页的数字全部来自 `data/stats/`，文字页来自 `roast.md`。用户要看某个月的幻灯片时：`roast.md` 里有 `slides_page:` 就给那个链接；没有的话，能发布 Artifact 就照流程一第 8 步发布一个（并把链接补进 `roast.md`），否则告诉用户邮件附件里有，或者从仓库下载 `slides.html` 用浏览器打开。

## 流程三：改写作风格

用户说「以后别提我听古典乐」「语气再温和点」时，改 `persona.md` 对应的段落，提交信息 `persona: <一句话说明>`。不要删掉「不用的语言」和「绝不碰这些」两节。改完问用户要不要用新风格重写最近一个月。

## 流程四：问数据

用户问「我 11 月听了几次某首歌」「今年看了几部诺兰」时，读 `data/listens/YYYY-MM.jsonl`（每行一条：`listened_at` 是 Unix 时间戳，`artist`、`track`、`release`）、`data/films/YYYY-MM.jsonl`（`title`、`year`、`watched_date`、`rating`、`rewatch`、`tmdb_id`）、`data/tmdb/movies.json`（导演、类型、片长）和 `data/stats/`，直接回答。按 `config.yaml` 的时区算日期。不要为此提交任何东西。

## 定时任务提示词

配置每月定时任务时，用这段提示词（换掉尖括号里的内容）。时间排在 `config.yaml` 的 `report.hour` 之后约 2 小时，每月 1 号运行：

```text
在仓库 <GitHub 用户名>/<仓库名> 里，按 .claude/skills/media-report/SKILL.md 的「流程一：每月写报告」执行，
收件邮箱是 <邮箱地址>。只用 Gmail 发信，邮件里只放月报正文。
```
