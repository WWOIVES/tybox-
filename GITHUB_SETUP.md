# GitHub 仓库格式与接入说明

这份文件说明仓库需要什么格式，以及接下来需要你提供什么。

## 一、仓库格式要求

| 项目 | 要求 | 说明 |
|---|---|---|
| 可见性 | 公开（Public） | TVBox 通过 raw 链接读取，私有仓库需要 token，TVBox 一般不支持 |
| 默认分支 | `main` | 与 `.github/workflows/update.yml` 和下方 raw 链接保持一致 |
| 仓库内容 | 使用本目录的全部文件 | 根目录需包含 `config.json`，这是 TVBox 直接读取的文件 |
| Actions | 允许读写权限 | Settings → Actions → General → Workflow permissions 选 `Read and write` |
| Pages（可选） | 从 `main` 根目录发布 | 用 `index.html` 做说明页，可不做 |

## 二、目录结构

```
仓库根目录/
├─ config.json              TVBox 配置地址指向这个文件（必须有）
├─ index.html               可选的说明页（GitHub Pages 首页）
├─ sites.csv                站点维护入口
├─ parts/*.json             全局设置、解析、规则、直播等模块
├─ build_config.py          合并生成 config.json
├─ update_from_source.py    从原站抓取最新站点并合并
├─ verify.py                发布前自检
├─ update_log.md            更新记录
├─ .github/workflows/update.yml   每日自动同步并提交的 Actions
└─ .gitignore
```

## 三、TVBox 填写格式

配置地址填 raw 链接：

```
https://raw.githubusercontent.com/<你的用户名>/<仓库名>/main/config.json
```

如果启用了 GitHub Pages，也可以用 Pages 地址：

```
https://<你的用户名>.github.io/<仓库名>/config.json
```

## 四、自动更新

`.github/workflows/update.yml` 已配置：每天 UTC 00:00（北京时间 08:00）抓取原站、重建配置、自检，有变更自动提交；也可在 Actions 页面手动点 Run workflow 触发。

注意：Actions 里抓取的是原站公开接口，不需要 token。

## 五、接下来需要你提供

1. **仓库地址**：`https://github.com/<用户名>/<仓库名>`（或告诉我用户名和仓库名，由我拼出）
2. **协作方式**（二选一）：
   - **你推送**：我持续修改本地 `github-repo/` 文件，你执行 `git add . && git commit && git push` 发布 —— 不需要给我任何凭据
   - **我推送**：你提供一个有仓库写权限的 Personal Access Token（PAT），我配置 remote 后直接推送 —— token 只在当前会话使用，不写入仓库文件

## 六、本地推送命令（你推送方式）

```bash
cd C:/Users/59792/WorkBuddy/2026-12-19-14-06-42/github-repo
git remote add origin https://github.com/<用户名>/<仓库名>.git
git add .
git commit -m "init: TVBox 自维护配置"
git push -u origin main
```
