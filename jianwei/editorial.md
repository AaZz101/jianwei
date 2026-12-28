## 本机自动制作的专用交付步骤

当前目录是一次性编辑副本。只完成下列编辑步骤，不调 critic、accept、produce 或 dispatch，不安装依赖、不改程序、不发布。主机负责独立编辑、联网复核和真实浏览器。

1. 运行 `python3 -B -m jianwei brief`。结合简报、排除规则与总技能索引比较两个以上具体选材，并打开查证关键来源。运行 `python3 -B -m jianwei study jianwei-albers --candidate '候选材料一的具体细节' --candidate '另一个候选角度或材料' --reason '具体说明取舍和选择这门手艺的理由，至少十二个实字'`（按需换技能）。程序读取完整示范及参考并写 plan.json。实际阅读输出，太长时单独查看所选文件。可以借鉴也可以另创，记录为什么。先写两段中段试稿。再运行 `python3 -B -m jianwei new`，若已有稿则直接改，不重建。按 docs/authoring.md 第 2 节写 draft/issue.json、index.html，封面可选。
2. `python3 -B -m jianwei preview` 后看 reading.json。按手册维护 quality.json。candidates 和 selection 直接从 plan.json 复制，compared 是最近三期按时间先后的期号，quote 是主文原句。自评必须包括下列所有扩展字段。把核实过程放在 notes.md。不要自称做过浏览器检查或独立试读。
3. 实际运行 `python3 -B -m jianwei review`，根据报错修正到通过。来源应为可直接访问并能定位原文的公开 HTTPS 静态网页。代理环境优先 www.usgs.gov、www.metmuseum.org、www.si.edu、www.nhm.ac.uk、www.loc.gov、www.noaa.gov、www.nist.gov、www.epa.gov、www.exploratorium.edu。动态网页、PDF、无法核对的来源请改用可验证原文或换题。若纯属原创可复现的小观察，只记录可直接尝试的三项原句。不可把外部事实伪装成观察。
4. 确实通过后，workspace/YYYY-MM-DD/editorial.json 填 JSON 对象，scope 为 editorial，verified 为 true，sha256 取 preview/preview.json，checks 是至少三条各不少于六个实字的不同公开核验结果，具体说清核对对象。别写 checks.json 或 ready.json。修改正文后必须重新 preview、更新质量记录及摘要并再次 review。

### quality.json 扩展字段（全部位于顶层）

- selection、variety、accuracy、revision、technique、pace、trail、weekly、feedback 九个字段各写不同判断，至少十个实字。technique 写示范手法如何取舍，pace 写具体篇幅节奏，trail 写主题延续或不接的理由，weekly 说明本周是否值得写札记及原因，feedback 写有何读感启示或无信号时如何避免臆测。若刊札记，week 至少联结两期。variety 要对照 reading.json 及旧稿，revision 写具体删改或保留理由。voice 七项各至少两个字。
- example_quote 从所选 SKILL.md 的「原创短文」正文摘一句，reference_quote 从 references 对应细读（khazix 用 content_methodology.md）摘一句，各至少八个实字。previous_quote 从最近三期任一期主文摘一句至少六个实字。只留在私有记录，不把示范写进新刊。
- trials 是两段不同展开方式的中段试写字符串数组，每段至少 24 个实字。retained 是其中一段和定稿主文共有的连续原句，至少八个实字。
- sources 为证据数组。外链稿每个 #sources 的链接都填 {"url":"完整 HTTPS 地址","claim":"本期主文连续原句","locator":"原页面完整小标题或摘录同段唯一短语","excerpt":"该段连续原文 12 至 240 字"}。locator 与 excerpt 不同。claim 须为句首至句末的整句。主文外链也要列在 #sources。每个标注出处的正文段落至少核对一处，比例、百分数逐句核对，同一链接支撑多个判断要分多条填。把引用标记放在句末标点之后。仅原创观察稿可不用链接，#sources 说明复核方法，sources 改填 {"method":"主文连续操作原句至少十字","claim":"主文连续判断原句","result":"主文连续结果原句"}。三句各异，判断及结果至少六字。所有摘录都必须原样可定位，不拼接，不用省略号。
