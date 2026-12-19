# 自己维护 TVBox 配置

这套文件把原来抓取到的配置拆成了可编辑的模块。改完运行构建脚本，生成 `config.json`，把它放到你自己的静态空间（GitHub Pages / Cloudflare Pages / 自己的服务器）即可在 TVBox 里使用。

## 文件结构

```
my_config/
├─ sites.csv              站点列表（主要维护入口，可用 Excel/WPS 打开）
├─ parts/
│  ├─ settings.json       全局设置：spider、壁纸、Logo、站点名前缀
│  ├─ parses.json         解析器
│  ├─ doh.json            DoH
│  ├─ rules.json          规则
│  ├─ ads.json            广告域名
│  ├─ lives.json          直播源
│  └─ headers.json        自定义 Header
├─ build_config.py        合并生成 config.json
├─ update_from_source.py  从原站抓取最新站点并合并（保留你的自定义）
├─ verify.py              发布前自检
├─ update_log.md          每次自动更新的变更记录
├─ site/                  可直接发布的静态站点（index.html + config.json）
└─ config.json            生成结果（给 TVBox 用的文件）
```

## 日常维护

### 1. 改站点
用表格打开 `sites.csv`：

- `enabled` 填 `0` = 临时停用该站点，填 `1` = 启用
- `key` 是唯一标识，不能重复
- `api` 对应 spider 里的类名，不要随便改，否则源会失效
- `name` 是显示在 TVBox 里的名字，可以随意改
- `ext`、`style` 如果是对象，保持 JSON 格式，例如 `{"config":"AppV7Dsx","proxyImg":false}`

想加自己的站点，就在表格末尾追加一行。

### 2. 改全局信息
编辑 `parts/settings.json`：

- `wallpaper`：壁纸 API
- `logo`：Logo 图片地址
- `name_prefix`：统一的站点名前缀，例如 `"我的·"`。留空表示不改动原名称
- `spider_url` / `spider_md5`：远程 spider 包地址与校验值
- `spider_file`：本地 spider 文件路径。填写后构建脚本会自动算 MD5，适合你自己托管 spider 包

### 3. 改解析/直播/规则
直接编辑 `parts/` 下对应的 JSON 数组文件。

### 4. 生成配置
```bash
python build_config.py
```

输出 `config.json`。脚本会检查重复 `key` 和缺失字段。

### 5. 同步原站最新站点
```bash
python update_from_source.py
python build_config.py
python verify.py
```
合并规则：
- 原站新增的站点自动追加到 `sites.csv`
- 原有站点只更新技术字段（`api`/`type`/`ext`/`style` 等），保留你设置的 `enabled`、`notes`
- `lock_name=1` 的行名称不会被原站覆盖
- 你本地独有的站点会保留
- `parts/` 下的解析、规则、直播等默认不被覆盖；需要同步时在 `settings.json` 设 `auto_update_parts=true`

每次运行都会把变更写入 `update_log.md`。

### 6. 发布前检查
```bash
python verify.py              # 本地结构检查
python verify.py --net        # 同时联网校验 spider MD5
python verify.py --remote https://你的地址/config.json   # 对比线上版本
```

## 关于 spider（重要）

当前配置里的 `spider` 指向第三方服务器上的加固包（伪装成 jpg 的 APK）。它决定了 `csp_*Guard` 这些站点能不能用。

| 维护级别 | 做法 | 独立性 |
|---|---|---|
| 最低 | 继续用原 spider_url | 依赖对方服务器持久可用 |
| 中等 | 把 spider 文件下载到 `spider/`，设置 `spider_file` 和 `spider_public_url`，自己托管 | 不再依赖原服务器，但仍依赖对方提供的二进制 |
| 完全自主 | 自己写 CatVod spider（普通 Java 类，不用 Guard 加固），在配置里用自己的 `spider` 地址，并相应调整 `api` 类名 | 完全自主可控 |

完全自主时，`assets/wexshinidie.guard` 这类加密载荷不需要再解；那是原作者的加固方案，不是 TVBox 协议本身的要求。

## 上线

把 `config.json` 上传到任意可公开访问且支持跨域/纯静态文件的空间，拿到 URL 后填进 TVBox 的「配置地址」。每次改完本地文件，重新运行 `python build_config.py` 并覆盖线上文件即可。

建议保留 `analysis/解密报告.md` 作为来源记录，方便以后追溯这份配置的出处和各接口含义。
