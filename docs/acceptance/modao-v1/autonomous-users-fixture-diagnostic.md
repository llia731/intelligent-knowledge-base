# 用户分页夹具与最终控制台独立诊断

第一轮153用例的计数均通过，但独立复核控制台发现4条React key警告，不能把它们混入外部失败。全部来自users-pagination-boundaries：n=0后从当前空users[0]取模板，n=1/5/6/11生成只有id/name而缺少roleLabel等字段的无效UserRecord。

先添加React key警告断言，保留同一夹具真实复现6/7、退出1与trace；再在循环前捕获完整模板，合成唯一邮箱/ID并断言字段完整，恢复7/7、退出0。0/1/5/6/11及全部既有分页断言均保留；没有通过改业务数据迁移/角色兜底掩盖无效夹具。新76项统一增加React key警告失败断言，原77脚本字节不变。

[下载原始6/7失败、7/7复测、首轮153结果与受影响原图/trace](autonomous-20261109-users-fixture-diagnostic.zip)。首轮所有原始文件另保留于工作区 `/workspace/work/autonomous-20261109/final-run1`，归档有全文件SHA清单，没有删除或覆盖。此诊断提交后重新完整执行153项，最终结论以最终报告为准。

实际外部阻断为fonts.googleapis.com/css2和grok.com/grok-app-builder/extensions.js；第一轮各267次，共534条外部请求失败，另4条React警告单独分类。不能把Grok扩展脚本称为真实模型服务已接通或未接通的直接证据。

最终确认：源码 `a0c06167405f018881c1010139e6efb205a60647` 已在React警告断言和角色顺序断言生效后完整通过153/153；[最终报告](autonomous-final-report.md)。
