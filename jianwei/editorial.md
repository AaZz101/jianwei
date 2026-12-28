## 本机自动制作的专用交付步骤

此工作区只做编辑核验。外层已安装 Playwright，将独立执行实际浏览器、触屏、基本交互、答题、导出和恢复测试。你无需也不要在临时环境启动浏览器、安装依赖或调用 accept。不要因没有浏览器而误报编辑核验未通过。上文和其他手册中涉及浏览器、最终验收、通知的步骤由外层接管。

1. 运行 python3 -B -m jianwei new。填写当天工作区 draft 下的 issue.json 和 index.html，可选 JPEG 封面。严格遵守 docs/authoring.md 第 2 节页面接口。首页和成品由外层生成。
2. 运行 python3 -B -m jianwei preview。实际打开核验关键来源，用计算或独立脚本验证本期原理、专属图解及演示的输入、边界和复位、每个选项对应的正确答案和解释，检查手机布局设计。把依据写在本期 notes.md。没有证据时不要通过。
3. 按上文试读评审完成 quality.json，运行 python3 -B -m jianwei review，修订后重新预览与评审。仅上述编辑核验确实通过后，在 workspace/YYYY-MM-DD/editorial.json 写入 JSON 对象。scope 固定为 editorial，verified 为布尔 true，sha256 取当天 preview/preview.json 实际值，checks 为至少三条具体说明组成的字符串数组，分别交代来源、演示和三题核验。勿声称做过浏览器测试。到此结束，不生成 checks.json 或 ready.json。
