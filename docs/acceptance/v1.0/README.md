# V1.0 最终设计与验收依据

[历史验收报告](report.md)记录14页视觉对照和153项浏览器回归，受测源码为`a0c06167405f018881c1010139e6efb205a60647`；[原始结果](results-20261109.json)保持字节不变。当前提交的新验证见[开发交接报告](../handoff.md)。原型保留于[智能知识库V1.0.zip](../../../prototype/智能知识库V1.0.zip)。

本目录保留概览、14张最终对照图，以及[弹窗与个人中心设计参考](ui-reference/dialogs.md)。服务能力边界以[产品说明](../../product/v1.md)为准。

## 外部历史证据

五个原始证据包已封装到`intelligent-knowledge-base-v1.0-final-evidence.zip`（178,897,200字节），通过本次Codex任务文件入口交付；用户于2026-11-10确认完整下载后，才删除Git当前树内的五包及sidecar。未上传公开Release。

外层SHA256：`467e0663652afd87b66c43f54895d4550f4717071c6a5702b6cc8640fe2c217c`。

外层含五个原始ZIP、README.md、SHA256SUMS.txt，全部以ZIP_STORED封装，原始ZIP字节不变。成员SHA、体积与来源见[archive-manifest.json](archive-manifest.json)：core53为核心6/个人中心15/分享窗口19/知识管理13；search24为检索24；new32/new44为其余76；visual为14页原图、结构与画廊。

持有归档后先执行`sha256sum -c intelligent-knowledge-base-v1.0-final-evidence.zip.sha256`，解压外层，再在解压目录执行`sha256sum -c SHA256SUMS.txt`。随后按需解压某个内层包；visual包内打开`gallery/index.html`。

迁入152服务器或其他内部存储时，将ZIP和外层`.sha256`文件一起复制，在目标机器重新执行上述哈希检查，并用`unzip -t`检查外层及五个内层ZIP。确认后，在清单的`storage`字段登记长期位置与校验情况；当前尚未完成这一步。

本次任务导出位置为`/workspace/work/exports/intelligent-knowledge-base/`，该路径仅适用于当前Cloud工作区，不是永久共享地址。新接手人员应向项目维护者获取交付归档；团队长期归档位置及访问方式仍需维护者登记。本仓库仅保留校验清单，不伪造永久下载URL。

## 追溯与复核

六套浏览器回归及最小原型工具仍在scripts，执行方式见[CONTRIBUTING](../../../CONTRIBUTING.md)。历史结果JSON的`firstCompleteRunDiagnostic`字段是历史文件名，全文可从[清理前固定Git版本](https://github.com/llia731/intelligent-knowledge-base/blob/bacaf1355fcd9232c5275d81156fe0ac333fdc0b/docs/acceptance/modao-v1/autonomous-users-fixture-diagnostic.md)获取；不改写原receipt。ZIP内部旧本机路径与源码快照不代表当前工程。

Git历史仍包含已移除的大文件；本轮只精简当前树，不改写历史。
