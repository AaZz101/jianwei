## 本机自动制作的专用交付步骤

临时副本只做编辑核验。主程序在副本外按偏好处理独立试读，负责浏览器验收。不要调用 critic、accept，不安装依赖、启动浏览器、改程序或通知。

1. 运行 `python3 -B -m jianwei new`。已有草稿时直接继续。按 docs/authoring.md 第 2 节完成 draft/issue.json 和 index.html，可选 cover.jpg。纯阅读稿不需要测验及切换按钮。按材料选图或留白。若有阅读演示，直接摆在正文旁，不随练习隐藏。
2. 运行 `python3 -B -m jianwei preview`，查看 reading.json。对照 similarMoves 和原文，检查中段有无换题照搬的写法。连读一遍，核对正式收笔、番外、图注和必要限制是否分得开。打开核验来源，核对关键表述、叙述逻辑和离线可读性。只有涉及计算、互动、练习时才验证数值、边界、复位和题目。把证据保留在 notes.md。按手册填写 quality.json 并运行 `python3 -B -m jianwei review`。修改后重复本步。
3. 确实通过后将 workspace/YYYY-MM-DD/editorial.json 写为 JSON 对象。scope 为 editorial，verified 为 true，sha256 取本次 preview/preview.json，checks 为至少三条可公开的具体核对结果。如核过哪一条出处、哪句容易误解、哪幅图或哪处关键细节可复现。别声称做过浏览器测试。不要写 checks.json 或 ready.json。
