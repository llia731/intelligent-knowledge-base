# 开发与验证

产品范围和模块入口见[README](README.md)，AI助手及共同工程约束见[AGENTS](AGENTS.md)。本指南说明从克隆后的工作区执行开发、验证和提交的方法。

## 环境与依赖

使用 Node.js 24 和随该版本提供的npm；CI使用Node24。先用 `node --version`、`npm --version` 确认实际版本，再执行 `npm ci` 安装锁文件依赖。不要用依赖升级或全仓库格式化附带修复无关问题。

环境配置见 [部署说明](docs/deploy/README.md)和[服务端模型配置示例](docs/deploy/internal-model-env.example)：

- 实际密钥通过运行环境注入，不复制到代码、浏览器变量或示例文件中。示例地址和模型允许列表不能当作当前网络已经可用的证明。
- `IKB_MODEL_BASE_URL`、`IKB_CHAT_MODELS`、`INTERNAL_LLM_API_KEY`由服务端读取；目录与推理是否可用须在授权环境核实。
- `DATABASE_URL`指向实际数据库时，先明确目标、数据性质和迁移责任；不要使用生产连接做本地演示。
- 云工作区可能存在被忽略的 `.grok/app-env.json`。命令包装器只读取其中的 `VITE_` 字符串配置，显式进程环境优先；它不是密钥文件。不要绕过npm脚本直接启动Vite。

## 启动与隔离演示

常规启动使用 `npm run dev`。需要运行本地演示及下面的浏览器回归时，在无真实数据库配置的干净工作区使用独立终端：

```sh
env -u DATABASE_URL VITE_AUTH_ENABLED=false npm run dev -- --host 127.0.0.1
```

此命令只适用于隔离的localhost演示，保留原环境包装器并限制监听地址。若工作区还有其他环境加载配置，先确认没有真实数据库连接；现有服务端会拒绝“关闭鉴权但配置数据库”的组合。不要将这组参数用于对外服务或生产部署。启动后访问 `http://127.0.0.1:8080`。

检查运行服务与下一次构建的鉴权配置一致性时，在相同环境设置下执行 `npm run check:auth`；例如上述演示服务对应 `VITE_AUTH_ENABLED=false npm run check:auth`。检查器访问开发服务的 `/__app-env`，不适用于纯构建产物。

## 类型、构建与单元测试

```sh
npm run typecheck
npm run build:dev
npm test
npm run lint
git diff --check
```

`build:dev`只构建，不运行数据库迁移。`npm test`同时执行脚本测试和源码测试；失败时定位具体断言或环境问题，不能跳过用例。

正式 `npm run build` 会先构建再调用 `npm run db:migrate`。执行前阅读 [部署说明](docs/deploy/README.md)，确认数据库目标、迁移扫描路径、当前状态及回退方案；未知环境不能直接运行。开发构建通过不代表迁移或生产部署通过。

## 六套浏览器回归

`npm ci`安装Playwright库；浏览器二进制另需准备。现有预热器固定使用 `/usr/bin/chromium`，六套回归脚本默认同一路径，也支持 `IKB_CHROMIUM_PATH` 指定。浏览器验收参考环境为Linux，截图对照还需Noto CJK字体。Debian环境的一次性准备示例：

```sh
sudo apt-get update
sudo apt-get install -y chromium fonts-noto-cjk
```

测试以1920×1080、DPR1运行，新机器先核对浏览器和字体版本。

保持上面的隔离开发服务运行，在另一终端从仓库根目录依次执行：

```sh
node scripts/modao-autonomous-warmup.mjs
node scripts/modao-pr11-regression.mjs
node scripts/modao-v16-regression.mjs
node scripts/modao-v15-regression.mjs
node scripts/modao-library-regression.mjs
node scripts/modao-search-regression.mjs
node scripts/modao-autonomous-regression.mjs
```

六套历史断言分别覆盖核心6项、V16个人中心15项、V15分享19项、知识管理13项、智能检索24项和其余页面/公共壳层76项，共153项。数量是套件范围，不是新机器运行结果；以本次实际输出为准。

默认目标为 `http://127.0.0.1:8080`，可用 `IKB_VISUAL_BASE_URL`指定另一个localhost端口。测试使用独立浏览器上下文，操作本地演示状态；不要指向生产数据。预热用于稳定冷启动依赖，不能替代六套断言。测试期间暂停源码修改，避免热更新干扰结果。

输出默认位于被Git忽略的 `artifacts/modao-v1/`。每轮使用新目录保存结果，避免覆盖旧证据；对应输出变量为 `IKB_WARMUP_OUTPUT`、`IKB_PR11_OUTPUT`、`IKB_V16_OUTPUT`、`IKB_V15_OUTPUT`、`IKB_LIBRARY_TEST_OUTPUT`、`IKB_SEARCH_TEST_OUTPUT`和`IKB_AUTONOMOUS_OUTPUT`。历史原型与最终参考见[验收索引](docs/acceptance/v1.0/README.md)。

## 提交与交接

开始前检查 `git status`、当前分支、HEAD及最新远程提交。常规新任务从经确认的基线建立开发分支并创建PR；已有明确任务要求延续分支/PR时沿用，保留其他人的提交。

提交应围绕一个可审查的目的，包含必要代码、测试和简短文档更新。PR说明写清触发问题、最终行为、实际命令/退出码、受测Commit及尚未覆盖的能力。界面变更提供可信原型与实际页面对照，不把全部中间截图或诊断ZIP加入仓库。推送前确认远程未并发更新，不直接推main、不force push；合并与生产发布另行授权。
