# 智能知识库 V1.0

面向交通行业的知识管理、检索与问答应用，以墨刀《智能知识库 V1.0》为产品界面基准。技术栈为 React、TypeScript、TanStack Router/Start、Vite、Zustand，保留认证、服务端中间件与数据库迁移基础。

当前完成的是14个页面及主要本地演示交互。知识业务主要使用浏览器本地状态；复杂文档解析、可信检索、生产问答证据链、正式业务授权及真实分享等能力仍需实施，详见[产品说明](docs/product/v1.md)。

## 功能页面

| 用户端 | 平台后台 |
|---|---|
| 首页 | 总览仪表盘 |
| 知识上传 | 用户管理 |
| 智能检索 | 角色权限 |
| AI问答 | 知识库配置 |
| 知识管理 | 内容审核 |
| 权限设置 | 系统日志 |
| 审计日志 | API密钥 |

原始设计保存在 [prototype/智能知识库V1.0.zip](prototype/智能知识库V1.0.zip)。原型中两个未命名的“画布8”不属于新增正式页面。

## 快速启动

使用 Node.js 24。当前交接版本位于 PR #17 的 `chore/repository-cleanup-integration` 分支；在具有仓库访问权限的环境克隆该版本：

```sh
git clone --branch chore/repository-cleanup-integration https://github.com/llia731/intelligent-knowledge-base.git
cd intelligent-knowledge-base
npm ci
npm run dev
```

本地访问 `http://127.0.0.1:8080`，开发命令默认绑定 `0.0.0.0`。鉴权默认开启；隔离本地演示、服务端环境配置和浏览器测试准备见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 常用检查

```sh
npm run typecheck
npm run build:dev
npm test
npm run lint
```

`npm run build` 还会执行数据库迁移；确认数据库环境后才能运行。[贡献指南](CONTRIBUTING.md)列出完整检查和六套真实浏览器回归命令。

## 接手入口

- [AGENTS.md](AGENTS.md)：AI编程助手的产品、安全和测试约束。
- [文档导航](docs/README.md)：产品范围、架构、接口草案、部署及验收依据。
- [架构说明](docs/architecture/overview.md)：页面、组件、知识业务、认证、数据库与服务端模块定位。
- [最终界面验收索引](docs/acceptance/v1.0/README.md)：14页对照、历史受测版本及证据归档说明。
- [本轮开发交接](docs/acceptance/handoff.md)：最新整理范围、实际验证与对应提交。
