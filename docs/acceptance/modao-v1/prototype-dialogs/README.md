# V15 / V16 原型弹窗参考

此处保留五个最终验收包中没有收录的**原始墨刀弹窗设计证据**。它们用于后续维护分享窗口和个人中心，不是清理分支新执行的浏览器结果。保留日期：2026-11-10（Asia/Shanghai）。

- `v15/`：PR #14 阶段实际离线原型的分享窗口、有效期菜单。
- `v16/`：PR #12 阶段实际离线原型的个人资料、界面偏好、检索偏好、通知偏好，以及 PR #11 阶段的检索模式、排序、每页数量三种下拉展开态。
- `*-editor.png`：原型工具的原始编辑器/预览截图；`*-native.png`：单页原生字体截图；无后缀PNG：历史共同字体对照截图。各类原图分别保留，不将解除裁剪或DOM单页提取冒充未经处理的编辑器画面。
- `*-geometry.json`：原始结构、尺寸与节点信息；`source-hashes.json` / `source-verification.json` 是原阶段来源记录，内容未改写，其中旧工作区路径不代表当前路径。

38个原始成员映射到31个保留文件；所有成员均与历史ZIP逐字节核对SHA256，PNG完整解码通过、JSON可解析，读取时校验ZIP成员CRC。完整的原ZIP SHA、entry、成员SHA、尺寸和适用范围见 [provenance.json](provenance.json)，文件校验见 [manifest.sha256](manifest.sha256)。历史完整包仍可从清理前提交 `bacaf1355fcd9232c5275d81156fe0ac333fdc0b` 取得；此处没有复制失败日志、中间React截图或旧测试工程。

最终14主页面原型图与React截图见 [最终视觉包](../autonomous-20261109-final-visual.zip)，最终V15/V16 React回归截图与trace见 [最终核心53项包](../autonomous-20261109-final-core53.zip)。历史153项结论只适用于 [最终验收报告](../autonomous-final-report.md) 中的受测SHA，不外推为本轮重新运行的测试。

## 字节完全相同的原成员映射

V16无后缀图与原生字体图的文件字节完全相同，仅保存一次；每个原entry及其SHA256仍分别记录在来源清单中。下表左侧为旧ZIP中的`prototype-reference/`成员名，右侧为当前保留文件。经映射读取的38个原始成员均可恢复为源ZIP中的同一字节序列。

| 旧ZIP成员 | 当前保留文件 |
| --- | --- |
| `profile-native.png`、`profile.png` | [v16/profile.png](v16/profile.png) |
| `appearance-native.png`、`appearance.png` | [v16/appearance.png](v16/appearance.png) |
| `search-native.png`、`search.png` | [v16/search.png](v16/search.png) |
| `notifications-native.png`、`notifications.png` | [v16/notifications.png](v16/notifications.png) |
| `plan/v16-search-mode-options-native.png`、`plan/v16-search-mode-options.png` | [v16/search-mode-options.png](v16/search-mode-options.png) |
| `plan/v16-sort-options-native.png`、`plan/v16-sort-options.png` | [v16/sort-options.png](v16/sort-options.png) |
| `plan/v16-page-size-options-native.png`、`plan/v16-page-size-options.png` | [v16/page-size-options.png](v16/page-size-options.png) |

三种下拉展开态来自PR #11原包的`plan/`目录，前四种页签来自PR #12原包的`prototype-reference/`目录；上表前四行沿用此前的目录前缀。完整归档名及entry以来源清单为准。
