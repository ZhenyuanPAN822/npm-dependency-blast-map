# NPM Dependency Blast Map

从真实的 `package-lock.json` 构建 npm 依赖爆炸半径地图，帮你在 transitive dependency 变成审计泥潭之前，先知道应该检查哪条路径。

NPM Dependency Blast Map 是一个本地运行的 Web App + CLI。它读取 `package.json` 和 npm lockfile v2/v3，构建依赖图，追踪 root 到 transitive dependency 的路径，标记重复版本、install script 风险，并根据 fan-in、深度、下游依赖数量和脚本执行风险排序依赖热点。

## 它解决什么痛点

`npm audit`、Dependabot 或依赖看板可以告诉你“有问题”，但维护者经常还要继续追问：

- 这个 transitive dependency 是哪个 direct dependency 带进来的？
- 哪个包影响面最大，应该先看？
- 重复版本会不会扩大 bundle 或审计面积？
- 带 install script 的包在哪条依赖路径上？
- 这是不是一个可以先忽略的误报？

这个工具不试图替代漏洞数据库。它专注做一件事：把 lockfile 里的依赖关系变成可读的路径、热点和行动建议。

## 快速开始

```bash
python server.py
```

打开：

```text
http://127.0.0.1:8776
```

CLI 用法：

```bash
python depmap.py fixtures/sample-risky
python depmap.py fixtures/sample-risky --json
```

运行测试：

```bash
python scripts/smoke_test.py
```

## 真实数据路径

把产品指向一个本地项目文件夹即可，该文件夹需要包含：

- `package.json`
- `package-lock.json`

不需要 npm registry key，不需要 GitHub token，也不需要外部 API。所有分析都在本地完成。

## 核心能力

- 解析 npm lockfile v2/v3 的 `packages`
- 构建 direct / transitive dependency graph
- 计算 root 到 transitive package 的路径
- 找出依赖热点节点
- 检测重复 package version
- 检测带 install script 的 package
- 检测 manifest / lockfile 不一致
- 生成带 location、severity、confidence、fix、false-positive note 的 Markdown 报告

## 示例覆盖

仓库内置 5 组 fixture：

- `sample-risky`：install script、重复版本、多条 transitive 路径
- `sample-clean`：无明显问题的负样例
- `sample-complex`：scoped package、optional dependency、嵌套重复版本
- `sample-malformed`：损坏的 lockfile
- `sample-empty`：空依赖项目

## 边界

这是一个依赖图 triage 工具，不是漏洞数据库。它不替代 `npm audit`、Dependabot、OSV、Snyk、Socket 或完整软件供应链扫描器。

你应该把它用于：

- 理解 transitive dependency 是从哪里来的
- 找出优先检查的依赖热点
- 在升级或审计前快速生成依赖图报告
- 给 issue / PR / 安全审查附上清晰的路径证据

## License

MIT
