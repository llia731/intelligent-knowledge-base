# V1.0 原型与验收 ZIP 归档清单

> 本文件用于后续证据归档和校验。所有 ZIP 当前仍保留在 Git 仓库；本次未删除、移动或重打包任何 ZIP。

## 总体统计

| 类别 | 文件数 | 约占体积 |
|---|---:|---:|
| 最终验收与最终视觉包 | 5 | 170.60 MiB |
| 阶段、历史回归及诊断包 | 27 | 785.56 MiB |
| 原始墨刀产品原型 | 1 | 14.75 MiB |
| **合计** | **33** | **970.91 MiB** |

体积按 GitHub 文件树中的文件字节数换算为 MiB 并四舍五入，分类体积可能有 0.01 MiB 左右的舍入差异。

## 最终验收包

最终报告明确列出的最终产物为：

- `autonomous-20261109-final-core53.zip`：核心 53 项回归。
- `autonomous-20261109-final-search24.zip`：智能检索 24 项回归。
- `autonomous-20261109-final-new32.zip`：新增 32 项回归。
- `autonomous-20261109-final-new44.zip`：新增 44 项回归。
- `autonomous-20261109-final-visual.zip`：14 页视觉证据。

最终报告说明四个回归包覆盖 153 项，视觉包覆盖 14 页。保留五包及其 SHA256 sidecar，不与阶段证据混为一谈。

## 阶段与历史证据

其余 27 个测试 ZIP 包含逐页证据、行盒复核、旧 PR 回归、基线诊断、测试夹具诊断，以及独立分支 `audit/modao-v1-visual-results` 的历史视觉验收证据。最终报告明确说明早期 77 项原报告、截图和 ZIP 未被最终包覆盖或替代，因此这些历史证据不能仅因已有最终包而判定冗余。

## 文件与 SHA256 清单

所有 32 个验收 ZIP 均有同名 `.sha256` sidecar。下表 SHA256 值抄录自对应 sidecar；原始墨刀 ZIP 的 SHA256 来自最终验收报告（仓库中没有同名 sidecar）。

| 文件（相对 `docs/acceptance/modao-v1/`，原型除外） | 大小 | 分类 | SHA256 |
|---|---:|---|---|
| `autonomous-20261109-ask-evidence.zip` | 48.67 MiB | 阶段页面证据 | `c59d53da8f9d92112a0c9c6b252052ebc9a36069edcf710c7f01bfff4dd1d997` |
| `autonomous-20261109-audit-evidence.zip` | 36.69 MiB | 阶段页面证据 | `0c652513559393f55deb7b711a5e8eeb06afeeca632345cfe54b986947355db9` |
| `autonomous-20261109-config-evidence.zip` | 19.30 MiB | 阶段页面证据 | `06709aefbc270049346ba18fcc90642f07dfe8981af99df80e6a0740a3e5fba0` |
| `autonomous-20261109-config-rowbox-evidence.zip` | 10.56 MiB | 阶段行盒复核 | `4f5a91ff0a554fd88ccf64cf957774920e02977774da1b2f463a416d08d2ae7f` |
| `autonomous-20261109-dashboard-evidence.zip` | 11.53 MiB | 阶段页面证据 | `e4ae156c83b190ae6c84764dbae8d93b9617460e2d9095ae81c76e80ac011139` |
| `autonomous-20261109-final-core53.zip` | 65.08 MiB | 最终验收包 | `ace1f60fa732a074283dd86307f4893bc1eb99b0e1249bc5f2fc1dbe509068c9` |
| `autonomous-20261109-final-new32.zip` | 22.61 MiB | 最终验收包 | `54229bc2bf2c87a03f99d296d48055c0feda2cda8a5faf01492bae8174e78236` |
| `autonomous-20261109-final-new44.zip` | 34.38 MiB | 最终验收包 | `1e599d89fd78ef690e4985d057f7fc7786685a12300950dfe42ca21b9f59b622` |
| `autonomous-20261109-final-search24.zip` | 30.35 MiB | 最终验收包 | `048a8af53261414612cad0e7cf4ebb2dab66035cf1a8167b8e0efa71804e3982` |
| `autonomous-20261109-final-visual.zip` | 18.18 MiB | 最终视觉证据包 | `f28c8a373bc30309d2605fa81d4aa199de9194ecb37fef95384303cab711b431` |
| `autonomous-20261109-home-evidence.zip` | 93.26 MiB | 阶段页面证据 | `eedceb7861daf8e4d61d19d120e93f488c7aafe4b3a41a0673cfc7ff14f65512` |
| `autonomous-20261109-keys-evidence.zip` | 10.29 MiB | 阶段页面证据 | `e695ad30001f6c5c365c3d9b0d79610cde9c62f138fe148240f4048b6008c11f` |
| `autonomous-20261109-keys-rowbox-evidence.zip` | 5.30 MiB | 阶段行盒复核 | `5f8e53a42bbc0ccfec326973cafd9c6b6ffccf94b10875d00cd321bfd216aff0` |
| `autonomous-20261109-logs-evidence.zip` | 18.66 MiB | 阶段页面证据 | `b38802bb72cabf155c675d5c4c88560fb1db8557a3800d0d9a6562e4c0fa558e` |
| `autonomous-20261109-permissions-evidence.zip` | 23.78 MiB | 阶段页面证据 | `f5d5368d354eab814d6a73027b17f5d4379a5ed3eec2e79aa2ff063149aa8294` |
| `autonomous-20261109-review-evidence.zip` | 11.72 MiB | 阶段页面证据 | `83e52a1fec8d9135413f996de3e93b7bd740f97aa4669cfe6a3a3412de384564` |
| `autonomous-20261109-roles-evidence.zip` | 25.73 MiB | 阶段页面证据 | `ca15764cc8d398709777d7bfebaea1646bbea9f01d7d6dc2f873dec2aac9372b` |
| `autonomous-20261109-roles-order-evidence.zip` | 8.40 MiB | 阶段行盒复核 | `5f629849e15aa76395c8f15cd9f64f4686ee734525c0d34fb8a432fbcf8b1ef7` |
| `autonomous-20261109-upload-evidence.zip` | 46.91 MiB | 阶段页面证据 | `6ed0beaddf653e3baff27c747e6aa2f34455667f6fdd1873e052cfdd5ee7ad0d` |
| `autonomous-20261109-users-evidence.zip` | 16.67 MiB | 阶段页面证据 | `ec5c6c5ef2d628c45dd66f1414c1804fef9b63991b1013f3abe9356f569f6032` |
| `autonomous-20261109-users-fixture-diagnostic.zip` | 12.58 MiB | 测试夹具诊断 | `dcba7b31a976ac7ea00025b58c420a5ad2dc9c9f5d89e782f5620dc4b3484b54` |
| `autonomous-20261109-users-rowbox-evidence.zip` | 6.46 MiB | 阶段行盒复核 | `bf77bb2c1b8ebb6e68a2b1c962e21ec4bf7164183b66d2c887a4eb08be5fe4b0` |
| `visual-evidence.zip` | 22.58 MiB | 历史独立视觉验收证据 | `f133a0b043a1cd5d6f80a8d2b90a910026a3d671ad5eeef6a532e2ffe75d082c` |
| `pr11-regression-evidence.zip` | 13.79 MiB | 历史回归证据 | `1bfcf3fba30d44e2f35b2c44fad1b66ba3fd06de7e0560d2c5c16716acefc37a` |
| `pr12-v16-regression-evidence.zip` | 43.94 MiB | 历史回归证据 | `328e4eb48f2b8df5c81dc6d435b57e68e64b37232a6b9633cf89d6d1d7b57b10` |
| `pr14-v15-baseline-diagnostics.zip` | 22.63 MiB | 历史基线诊断 | `dbae19a301c72b491714022ff8a149e301901c0f0c1ba00b2ea7585897f83ad0` |
| `pr14-v15-regression-evidence.zip` | 44.04 MiB | 历史回归证据 | `0b3047f66a7f639aec438b20ed6840ad5b5103881853e3277423168f42baccef` |
| `pr15-library-baseline-diagnostics.zip` | 6.31 MiB | 历史基线诊断 | `424082c8cf94dea16a90e9017f8c57186733dd214e97d4e23b7e3d9f9ee023ed` |
| `pr15-library-regression-evidence.zip` | 68.09 MiB | 历史回归证据 | `427982493d7f9bbf59fd47a9282fe122aee3fcc97d98cf335891e938f3549b46` |
| `pr16-existing-53-regression-evidence.zip` | 62.07 MiB | 历史回归证据 | `d0998f5eddc5c60f788d8a66d900ac268b53bb566838bbc1a1119c20628164c9` |
| `pr16-search-baseline-diagnostics.zip` | 60.63 MiB | 历史基线诊断 | `851d7266b89f952d329450a2c59aec45262c1b374b5ad1a7623422151e711a89` |
| `pr16-search-visual-evidence.zip` | 34.97 MiB | 历史视觉回归证据 | `af582b9da75da3cd8fc2408f676bfce8570a3d660bd46150b759b84a3886d628` |
| `../../prototype/智能知识库V1.0.zip` | 14.75 MiB | 原始产品原型 | `8c585bc0e158a22603410dc2578bf6fe9b6e6207285b124dd4eaf45c0646603b` |

## 归档决策

1. **当前保留全部 32 个 ZIP。** 不根据文件名或体积直接删除。
2. 计划将 26 个阶段/历史/诊断包转移到 GitHub Release 或经项目组批准的对象存储；最终 5 包和原始原型保留稳定入口。
3. 归档目标必须支持上传、下载和长期访问；归档后需实际下载并核验 SHA256，再更新验收报告链接。
4. 当前 GitHub 连接可读取 Release，但不提供创建 Release 或上传 Release 附件的写入能力。因此本轮只完成清单与哈希登记，未声称已经完成转移。
5. 在归档副本验证成功前，不从本分支移除任何 ZIP；即使后续从工作树移除，也需考虑 Git 历史仍保留旧大文件，不能把删除当前文件误称为清理 Git 历史体积。

## 校验边界

本次从 GitHub 读取了所有 sidecar 文本并记录 SHA256 字符串，但没有下载 31 个二进制 ZIP 逐个重新计算哈希。因此表格登记的是仓库现存 sidecar 声明值，不是本轮独立重新计算的结果。归档时必须在下载后的二进制文件上重新执行 SHA256 校验。
