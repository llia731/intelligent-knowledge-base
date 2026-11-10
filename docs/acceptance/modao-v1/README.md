# 最终界面验收成果

[最终报告](autonomous-final-report.md)保留14个主页面、153项浏览器回归、历史受测SHA及能力边界；[结果](autonomous-20261109-final-results.json)与[五包索引](autonomous-20261109-final-artifacts.json)为原始记录。每个ZIP及其SHA256文件原字节保留，未上传公开Release。

- `final-core53`：核心6、个人中心15、分享19、知识管理13。
- `final-search24`：智能检索24。
- `final-new32`与`final-new44`：新增76项，共153项；包含原图、trace、命令及源码快照。
- `final-visual`：14页原型/React图、几何和浏览器错误报告，解压打开`gallery/index.html`。
- [prototype-dialogs](prototype-dialogs/README.md)：最终五包没有包含的独特原型弹窗/菜单证据，按旧包成员校验后提取、去重。

## 后续复核

保留六套`modao-*-regression.mjs`及其夹具、共同ready helper和预热器，原有断言未删除。先启动隔离的本地演示服务，再运行：

```sh
node scripts/modao-autonomous-warmup.mjs
node scripts/modao-pr11-regression.mjs
node scripts/modao-v16-regression.mjs
node scripts/modao-v15-regression.mjs
node scripts/modao-library-regression.mjs
node scripts/modao-search-regression.mjs
node scripts/modao-autonomous-regression.mjs
```

需已有Playwright及系统Chromium；预热器固定使用`/usr/bin/chromium`，六个回归脚本默认同一路径并支持`IKB_CHROMIUM_PATH`指定。测试输出默认到被gitignore的artifacts；不要把新过程截图/trace再次全部提交。当前清理提交验证见[仓库清理验收](../repository-cleanup.md)。

原型重现保留最小工具链：`modao-zip-inventory.py`校验原型；`modao-audit-server.py --help`查看离线服务参数；`modao-autonomous-capture.mjs`按`IKB_PAGE_ID`采集单页，输出可用`IKB_PAGE_OUTPUT`指定。通过`IKB_MODAO_URL`指定原型本地URL，React默认8080；原生字体与Noto对照分别保存，不能把解除裁剪长图当原始视口。

旧阶段文档、失败日志和重复ZIP没有外迁；如需追查，用`git show bacaf1355fcd9232c5275d81156fe0ac333fdc0b:<原路径>`恢复。保留ZIP内的旧报告/源码是历史快照，其中旧工作区路径不要求在当前机器存在。当前工作树文档链接已重新组织。

原始结果JSON中的`firstCompleteRunDiagnostic`是历史文件名，不是当前工作树链接；诊断核心见最终报告“历史诊断与可追溯性”，全文见[清理前固定Git版本](https://github.com/llia731/intelligent-knowledge-base/blob/bacaf1355fcd9232c5275d81156fe0ac333fdc0b/docs/acceptance/modao-v1/autonomous-users-fixture-diagnostic.md)。保留原JSON字节，避免改写历史测试记录。
