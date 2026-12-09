# 专家评审表单：生成和发出（给你自己看的操作说明）

依据：`WP10-expert-v1.md` §1（表单）、§2（材料和匿名设置）、§6（X5 收集截止）。题目全文是 `WP10-items-draft-D-v5.md` §1。

`build_wp10_form.py` 写出两个文件：

- `build_wp10_form.gs`：一个自包含的 Google Apps Script（不引用别的文件）。你把它贴进 <https://script.google.com>，在
  **你自己的 Google 账号**里运行一次，它就建出表单"Construction scene review"和一个回复表格。脚本里有两个可以运行的函数：
  `buildForm`（建表单）和 `checkForm`（把已有的表单读回来，和快照比一遍，不建任何东西）。
- `snapshot.json`：表单里每道题的题干和选项，按表单顺序，就是导出的回复 CSV 表头会显示的样子（第一列 `Timestamp`，后面 61 题，
  共 62 列）。它的 sha256 在表单发出前交 PM 记账本（§2）。

不要手改 `.gs`。要改就改 `questions_v3.json`（题目）或 `build_wp10_form.template.js`（脚本），再重新生成。

默认题目文件是 `questions_v3.json`：它比冻结的 `questions_v1.json` 多两段话，都在 How to answer 页，第 2 段说白色圆圈，第 3 段说人和机器人是显示模型（两段都记在 WP10-expert-DEVIATIONS D4，正在起草）；别的题目文字一字不差（文件里的 `schema` 字段改成 v3）。**如果最终不用显示模型，就用只有圆圈那段的 v2 来生成**：加 `--questions study/wp10/form/questions_v2.json`。`questions_v1.json`（两段都没有）同理可用 `--questions` 传入。

## 第 1 步：材料（PM 给，材料齐了才做）

三个输入文件，都放在仓库外面：

| 文件 | 内容 |
|---|---|
| `key_pages.json` | 采样脚本的输出（§3.7）。生成器只读页号和各页的文件名，别的一概不抄进脚本。 |
| `form_links.json` | PM 做的链接文件，格式见下。 |
| `task.txt` | 每页一行任务原文，第 k 行对应第 k 个场景页（§2）。 |

`form_links.json`：

```json
{"schema": "wp10-form-links/v1",
 "images": {"p01_a.png": "<Drive 文件 id>", "p01_b.png": "...", "p01_c.png": "...", "p02_a.png": "..."},
 "clips":  {"clip_01.mp4": "<rclone link 给的链接>", "clip_02.mp4": "..."}}
```

- 键必须正好是 `key_pages.json` 里的文件名：每页 3 张图（`p{kk}_a/b/c.png`）、1 个短片（`clip_{kk}.mp4`），不多不少，不重复。
- **短片：** `rclone link` 给的链接（`https://drive.google.com/open?id=…`，或 `…/file/d/<id>/view…`）；别的网址会被拒绝。
- 这些 id 和链接只在这个脚本和表单里，**不进论文、补充材料和仓库**。

### 1a. 图：先去元数据，再上传（§2："去 EXIF 和 PNG 文本块"）

30 张图在上传到 Drive **之前**必须已经去掉 EXIF 和 PNG 文本块。D 交的图应该已经去过了（`key_pages.json` 里每个文件的 sha256
就是去元数据之后的内容哈希）；上传前你再自己查一遍。这个检查只读，不改文件：

```
python3 -I study/wp10/form/check_frames.py verify <30 张图所在的目录> --key-pages key_pages.json
```

每个文件一行，`ok` 或 `PROBLEM`。它查：文件名是 `p{kk}_a/b/c.png`；PNG 各块的校验和；除了
IHDR、PLTE、tRNS、IDAT、IEND、sRGB、gAMA、cHRM、pHYs 以外**没有别的块**（也就是没有 tEXt / zTXt / iTXt 文本块、eXIf、tIME、
iCCP 等）；IEND 后面没有多余字节；尺寸 ≥ 1280×720；有 `--key-pages` 时，文件集合正好是 key_pages.json 里的 30 个 PNG，
每个 sha256 都和 key_pages.json 记的一样。最后一行 `N files, 0 with a problem` 才算过。

- 有 `PROBLEM`：**不要上传**。要去掉多余的块：`python3 -I study/wp10/form/check_frames.py strip <目录> --out-dir <新目录>`
  写出去过元数据的副本（图像数据 IDAT 原样复制，画面不变），并自己再查一遍。目录已存在且不是空的，或者中途出错，`strip`
  会停下说明原因，并把这一次写出的东西删掉。
- **文件变了，sha256 就变了，要从头重做哈希：** 去元数据必须发生在 D 做 renders 文件**之前**（renders 文件里每个候选的
  `render_sha256` 和 `key_pages.json` 里各页的 `files` 哈希，都是去元数据之后的内容哈希，§3.7）。如果是采样已经跑过之后才发现要去
  元数据、改了图：D 要用去过元数据的文件重做 renders 文件；PM 要用新的 renders 文件重新运行采样脚本，**重新生成 `key_pages.json`
  和 `key_sealed.json`**（两份里的 `renders_sha256` 和各页文件哈希都会变，key_sealed.json 里的 renders 哈希同理），两份的 sha256
  重新进账本。入选的页由 §3.1 的哈希（只用 run_id）决定，不会因为图的哈希变了而变，但哈希必须重新生成，不能手改。
  原来的 `key_pages.json` 对去过元数据的图再 verify 会报 sha256 不一致，这是预期的。
- 想用别的工具交叉查（装了才有）：`exiftool -a -G1 -s p01_a.png` 只应该列出 File 和 PNG 组里的宽、高、位深、颜色类型、压缩、
  滤波、隔行，不应该有 EXIF、XMP、Comment、Software、CreateDate、Author 之类；`pngcheck -v p01_a.png` 列出的块只应该是
  IHDR、IDAT、IEND（可能还有 sRGB、gAMA）。去元数据也可以用 `exiftool -all= -o 新文件 旧文件`，同样会改变 sha256。
- **大小：** 登记要求每张 ≥ 1280×720，表单里显示宽度 740 像素。渲染图的 PNG 一般每张 1–3 MB，30 张合计几十 MB（未测，
  以实际文件为准）；超过 5 MB 的图 verify 会标 `WARNING`，不算错误。我没有查到 Google 公布的 Forms 单张图大小上限，这里也测不了；
  占位版的图只有 2 KB，试不出大图的问题。正式运行时脚本会在日志里写 `Drive images: N files, X MB in total, the largest Y MB.`，
  某张图被 Forms 拒收时报错会写出是哪个文件（`Could not add the image p0X_b.png`）。

### 1b. 图：上传

- 30 张 PNG 原样（不改文件名）传到**你自己 Drive 里的一个单独文件夹**，**不要**放进 `construction-scene-review`
  （那个文件夹只放 10 个短片，§2.1）。上传不要用会重新压缩图片的方式（用 rclone，或 Drive 网页上传文件，不要用 Google 相册）。
  上传后 `rclone check <图的目录> isarc27-gdrive:<图的文件夹>` 应该没有差别。
- 图不用共享：脚本在你的账号里按 id 打开，把图复制进表单。id 用 `rclone lsjson isarc27-gdrive:<图的文件夹> --files-only` 查
  （`ID` 字段），填进 `form_links.json` 的 `images`。

## 第 2 步：生成

先用占位版（不需要任何材料）看一遍能不能跑：

```
uv run python -m study.wp10.form.build_wp10_form --out-dir <仓库外的目录>/placeholder --placeholder
```

占位版用灰色图、`example.com` 链接和"Placeholder task text"，运行时日志会写 `PLACEHOLDER BUILD`，Drive 里的表单文件会改名
"…(PLACEHOLDER TEST BUILD, do not send)"。**占位版只用来试版式，不发给任何人**，试完删掉。

材料齐了以后：

```
uv run python -m study.wp10.form.build_wp10_form --out-dir <仓库外的目录>/final \
    --key-pages key_pages.json --links form_links.json --tasks task.txt
```

- 命令打印页数、题数（14 页，61 题，50 必选，11 选填）、`script_sha256` 和 `snapshot_sha256`。把 `snapshot_sha256` 交 PM。
- 已有输出文件不会被覆盖（要覆盖加 `--overwrite`）。
- 材料、题目或脚本里有泄露扫描命中的词（§2 的词表加 `paper/anonymity_denylist.txt`），或者链接文件和 `key_pages.json` 对不上，
  命令会报错停下，什么都不写。**正式版（不是占位版）找不到 `paper/anonymity_denylist.txt` 也会报错停下**：没有作者和学校名单就不做
  泄露扫描，这不行；在别的目录运行时用 `--denylist <文件>` 指过去。
- 场景页少于 10 页（§3.3）：页数 M 取自 `key_pages.json`，生成器自己把"Scene k of M"、第 2 页"There are M scene pages."和
  快照列数改成 M；这时 Lane A 的 `expected_columns.json` 也要按 M 重新导出。
- 测试 `tests/test_wp10_form.py` 会把快照和 Lane A 的 `expected_columns.json`（sha256 `488f7b68…`）逐字比：必须 0 处不同。

## 第 3 步：在 Google 里运行（先占位版，再正式版）

1. 打开 <https://script.google.com>，新建项目，把默认 `Code.gs` 的内容全部换成 `build_wp10_form.gs` 的全部内容，保存。
2. 函数下拉框选 `buildForm`，点"运行"。**第一次运行要授权**，会依次看到：
   - "Authorization required"（需要授权）→ 点 "Review permissions"（查看权限），选你自己的 Google 账号；
   - **"Google hasn't verified this app"（Google 尚未验证此应用）** → 左下点 "Advanced"（高级），再点
     **"Go to <项目名> (unsafe)"**（转至 <项目名>（不安全））。"未验证"只是因为这是你自己写的脚本、没有提交 Google 审核，
     不是出了问题；
   - 权限列表（Forms、Drive、Sheets；措辞随 Google 的版本变，Drive 一项大意是"查看、编辑、创建和删除你的所有 Drive 文件"，这是
     `DriveApp` 读你的图所需要的标准权限，脚本只按 id 读那 30 张图、给占位版的表单文件改名）→ 点 "Allow"（允许）。
   学校或公司的 Workspace 账号可能被管理员禁止运行未验证的脚本，这时停下来告诉 D，不要绕过。
3. 打开"执行日志"（Execution log）。运行中它会陆续写 `Drive images …`、`Form id: …`、`Added 10 of 115 items after … s.`……
   成功时最后几行是：
   - `Form editor (keep private): …` 你的编辑链接（不要发出去）；
   - `Responses spreadsheet (keep private): …` 回复表格（不要发出去）；
   - `Form link for experts: …` 发给专家的链接；
   - `Checked 115 items and 10 of 10 settings against the snapshot: no difference.`
   - `Elapsed … s of the 360 s a run may take.`
4. 脚本建完以后会把建好的表单读回来，逐项和快照比（题干、选项、必填、页序、题下的说明行），并读回 10 项设置和回复表格的链接。
   有一处不一样（问题行前面是 `!!!`）就**不输出专家链接**、报错 `The form differs from the snapshot`。这时可以在编辑器里手改
   后运行 `checkForm` 再比一遍，改不了的就用编辑链接把这个表单删掉，不要发出去，把日志给 D。
   如果日志里有一行 **`NOT FULLY CHECKED`**（警告；它出现在 `Form link for experts` 之后，最后一行仍然是 `Elapsed … s`），说明有几项
   设置脚本读不出来（例如个人账号没有"限制组织内用户"这一项）：题目都对，但这一行里列出的设置要按下面第 5 步的表格在编辑器里亲眼看
   一遍。此时日志里不会出现 `Checked … no difference`。
5. 图找不到（id 错、文件名不是 `p01_a.png` 这样、不是 PNG）时，脚本在建表单**之前**就停下，日志列出每一张有问题的图，
   什么都没建；改好材料重新生成即可。
6. 日志里以 `!!! WARNING` 开头的一行说明表单没能自动发布：打开编辑链接，点右上角"发布"，再运行 `checkForm`。以 `NOTE:` 开头的
   一行说明脚本没法确认是否已发布，照第 5 步的无痕窗口检查做。
7. **`buildForm` 只运行一次。** 每次运行都会多出一个同名表单和表格；多了的删掉。运行中途出错留下的半成品也删掉。

### 用时，和 "Exceeded maximum execution time"

Apps Script 一次运行最长 6 分钟（360 秒）。**Google 上的真实用时我没有测过**（这里没有 Google 账号）：脚本在 node 里用模拟的
FormApp 跑过，30 张 3 MB 的图脚本自己只花约 0.06 秒，所以真正花时间的是 Google 那边读 Drive 文件、往表单里加 115 项，这部分只能在
你的账号里量。因此脚本会在日志里写每 10 项的已用秒数（`Added … of 115 items after … s.`）和最后的 `Elapsed … s`。

- 先跑占位版，看它的 `Elapsed`。占位版没有读 Drive 图、也没有往表单里传 30 张大图，正式版会比它慢。占位版如果已经超过
  180 秒（只是一个经验的一半限度，不是测出来的），正式版很可能超时，先告诉 D，不要硬跑。
- 万一运行时报 **`Exceeded maximum execution time`**（执行日志里最后一行，或 Executions 页里那次运行是 Failed）：**先不要重新运行
  `buildForm`**。看日志里最后一条 `Added … of 115 items` 和 `Form id: …`（看不到日志就去左边栏 Executions 点那次运行），然后：
  1. 选函数 `checkForm`，点"运行"。它用脚本属性里记着的"最近建的那个表单"的 id 重新读回比对，不建任何东西。它不读 Drive 图、
     不加题，预期比 `buildForm` 快得多，但这同样没有在 Google 上量过，以它自己日志最后的 `Elapsed` 为准。
     想检查别的表单：把表单 id（编辑链接里 `/forms/d/` 后面那一串）贴进脚本顶部的 `const FORM_ID = '';` 再运行。
  2. 如果 `checkForm` 说一切对得上（`no difference`，并给出 `Form link for experts`），超时只发生在读回的时候，表单本身是好的，
     不用重建。
  3. 如果 `checkForm` 报 `The form has N items; the snapshot has 115`，说明加题加到一半就超时了：这个半成品不能用，用编辑链接
     删掉它（不要接着加题），把 `Elapsed` 和 N 告诉 D——脚本需要拆成两段，不要反复重跑。

## 第 4 步：发出前先对表头（不提交任何测试回复）

脚本把回复表格接到表单上以后，预期表格里已经有表头行了（Timestamp 加 61 道题的题干）；这一点我没有在真实账号上确认过，以你看到的
为准。**不要为了测试去提交一份回复**，直接导出这个空表格的表头来对：

1. 打开日志里 `Responses spreadsheet` 的链接（或在 Forms 编辑器的 Responses 标签页点 "Link to Sheets / View in Sheets"）。
2. 点选标签页 **"Form Responses 1"**（中文界面叫"表单回复 1"；旁边空的 "Sheet1" 不要选）。表头应该在第 1 行；如果刷新表格之后第 1 行仍然是空的，
   **告诉 D**，不要自己去提交一份回复来"逼出"表头。
3. File → Download → Comma-separated values (.csv)（只导出当前选中的标签页，选错了就得到一个空文件或错的表头）。存成
   `responses_header.csv`，放到 `snapshot.json` 所在的目录。
4. 在 `snapshot.json` 所在的目录里运行（只用标准库，不需要 uv）：

   ```
   python3 - <<'EOF'
   import csv, json
   header = next(csv.reader(open("responses_header.csv", encoding="utf-8", newline="")))
   want = [c["header"] for c in json.load(open("snapshot.json", encoding="utf-8"))["columns"]]
   diff = [i + 1 for i, (a, b) in enumerate(zip(header, want)) if a != b]
   print("columns:", len(header), "expected:", len(want), "differences:", len(diff), diff[:10])
   EOF
   ```

   必须是 `columns: 62 expected: 62 differences: 0`。不一样就停下，告诉 D，不要发出去。**表单发出后不要再改任何题目标题或选项。**

**如果（正式表单或占位表单）曾经有人提交过测试回复**，必须两处都删，再重新导出表头确认只剩第 1 行，并告诉 D 和 PM：

- 回复表格里 "Form Responses 1" 标签页的那一行（右键行号 → Delete row）；
- Forms 编辑器 Responses 标签页里的那条回复：Individual 视图里逐条 Delete，或 ⋮ → Delete all responses。

只删表格里的行，Forms 里那条还在（还会被算进回复数）；只删 Forms 里的，表格里的行还在。

## 第 5 步：设置和无痕窗口检查（§2.2；U78）

脚本设了下面的设置并读回（读不出来的会列在 `NOT FULLY CHECKED` 里）；你再在表单编辑器里看一遍（界面名称随 Google 版本略有不同）：

| 设置（Forms 编辑器 → Settings） | 应该是 |
|---|---|
| Responses → Collect email addresses | Do not collect（不收邮箱） |
| Responses → Send responders a copy of their response | Off（不收邮箱时本来就没有这一项） |
| Responses → Allow response editing | Off |
| Responses → Limit to 1 response | Off；也不要求登录 |
| Presentation → Show progress bar | On |
| Presentation → Shuffle question order | Off（一个固定顺序） |
| Presentation → Show link to submit another response | Off |
| Presentation → View results summary / Show summary charts and text responses | **Off**（专家看不到别人的回答） |
| 标题和确认语 | Construction scene review；Thank you. Your answers have been recorded. |
| Workspace 账号才有：Restrict to users in … / 要求登录 | **取消**。脚本里的 `setRequireLogin(false)` 对应的就是这一项，日志里 `Setting read back: the form requires login: false` 是它读回的结果；个人账号可能不支持这个调用，日志会写 `Skipped setting "require login"`。我们没有在真实的 Workspace 账号上试过这个调用是否真的把界面里这一项关掉了，所以不管日志怎么写，都要在 Settings 里亲眼看一遍。 |

然后**用无痕/隐私窗口**（不登录任何 Google 账号）打开 `Form link for experts`，逐页翻（必填题随便选一个答案来翻页，**最后不要点提交**；
提交了的话，按第 4 步的两处都删）：

- 第 1 页最上面是首页说明（"About this review: …about 25–30 minutes…"），然后是小标题 About you 和 4 道题；
  没有任何问姓名、邮箱、编号或单位的题；有进度条。
- 第 2 页 How to answer；第 3–12 页 Scene k of 10：一行 `Task: …`；三张图 A、B、C，每张上面有图注
  （Image A: overview at the start of the task 等）；一行 `Open the clip (opens in a new tab)`，下面是短片链接。
  点链接：新标签页里能直接播放短片（不登录也能播）。每页四道必选题（题下有说明行）和一个选填文字框
  （说明行：Optional. Please do not include names or other identifying details.）。
- 第 13 页 Rules on site（5 题）；第 14 页 Last questions（F1，F2；F2 的说明行多一句 Please do not name your employer, project or jurisdiction.）。
- 在笔记本电脑或台式机上看图：表单里图最宽显示 740 像素；确认每张图里还认得出机器人和危险。
- 看每页的页脚。Workspace 账号建的表单，页脚可能写着类似 "This form was created inside of <组织名>"（设置里关不掉）。这在你的
  决定 U79 之内：专家本来就看得到是谁发来的评审（信是你署名的，Drive 页面也显示你的名字，§2.1），不用为此停下。只需要在发给别人的
  任何截图里把它裁掉（见下一条）。
- 链接在无痕窗口里要求登录或打不开：到设置里取消"仅限组织内用户"、打开"接受回复"，并确认已发布，再运行 `checkForm`。
- **给 PM 或任何人发这个表单的截图时**，把 Workspace 页脚、右上角的头像和邮箱、地址栏和标签页里的账号信息裁掉再发。

Google Forms 的脚本接口做不到的两点（所以版式和你想的略有出入）：描述文字里没有"文字链接"，所以短片那一行是"标题 + 下面一行网址"，
预期 Forms 会把网址显示成可点的链接，图注是图的标题、显示在图的上方；这两点都没有在真实账号上确认过。网址不可点，或者图注
不在图的上方，都记下来告诉 D。

## 第 6 步：发出、收回、关闭

（这是登记时的安排。实际：表单在 2026-11-23 提前关闭，导出 CSV、数据冻结和关掉 10 个短片的分享都跟着提前，见 WP10-expert-DEVIATIONS D9；
短片的分享已在 2026-11-23 关闭。）

- 评审期 2026-11-23 到 2026-11-30（AoE）。链接信和提醒里的 `[FORM LINK]` 换成 `Form link for experts`。
- Workspace 账号：在 Drive 设置里关掉这 10 个短片的"查看记录"，并且任何时候都不打开这些文件的 Activity dashboard（§2.2 第 1 条）。
- 收集截止（X5）：30 November 2026 AoE = 2026-12-01T11:59:59Z = **2026-12-01 22:59:59 +11:00（墨尔本/悉尼当地时间）**。这个时刻之后，
  由你（或经你同意由 PM）在表单里关掉 "Accepting responses"，导出 CSV（Responses 表格里先点选 "Form Responses 1" 标签页再导出）交 PM，
  做 12/01 的专家数据冻结；晚到的提交照 X5 按时间戳排除。PM 同一时间关掉这 10 个短片文件的分享（R153）。
- 时间戳（A39，C6）：从 Responses 表格（"Form Responses 1" 标签页）导出的 CSV，时间戳不带时区，按表格的语言区域和时区写：本表格是
  en_GB、Australia/Sydney，即日在前的 `dd/MM/yyyy HH:mm:ss`。交 CSV 时把表格 File → Settings 里的 Locale 和 Time zone 一起告诉 PM
  （Lane A 导入时要用 `--naive-format '%d/%m/%Y %H:%M:%S' --naive-tz Australia/Sydney`）；或者改从表单 Responses 页的
  "Download responses (.csv)" 导出，它写带时区的时间戳（`… GMT+11`），不需要这两项。
