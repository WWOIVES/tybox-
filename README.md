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

**当前状态：已自托管，不再依赖第三方服务器。**

spider 包（伪装成 jpg 的 ZIP/APK，1,080,721 字节）已放在 `spider/wexguard.bin`，通过本仓库 raw 地址对外提供：

```
https://raw.githubusercontent.com/WWOIVES/tybox-/main/spider/wexguard.bin
```

`parts/settings.json` 里 `spider_file` 指向本地文件、`spider_public_url` 指向上面地址，构建脚本会自动计算 MD5（`27a4dc1c26a0a839ba248264a8e9245e`）。TVBox 下载这个包后，由包内 `wexguard_v8.so` 在设备上运行时解密 `wexshinidie.guard` 并加载真正的 spider DEX——**解密是运行时在电视/手机上完成的，不需要离线解出明文**。

### 三档维护级别

| 级别 | 做法 | 独立性 |
|---|---|---|
| 当前（中等） | spider 包已自托管到本仓库 | 不依赖原服务器，但仍用对方提供的加固二进制 |
| 完全自主 | 自己写 CatVod spider（普通 Java 类，不用 Guard 加固），替换 `spider` 地址和 `api` 类名 | 完全自主可控 |

### 为什么不做离线解密

`wexshinidie.guard` 是原生库加固的加密载荷，采用控制流平坦化 + 数据混淆（datadiv）：JNI_OnLoad 与 `getLoader`/`getSpider`/`proxyInvoke` 三个 native 方法都在 `.mytext` 段用不透明谓词打散成状态机。已经完成的静态分析：

- 用 Unicorn 模拟 datadiv 解码，还原出全部 JNI 字符串（类名 `ProxyOrigin`/`InitOrigin`、方法签名、输出路径 `sharedb/config.db`）
- 恢复出三个 native 函数地址：`proxyInvoke=0x4634`、`getSpider=0x4f90`、`getLoader=0x5894`
- 确认 `.guard` 熵 7.99、自定义 `ff c9` 分块格式，解密密钥与算法都在混淆代码里

离线还原解密算法需要动态脱壳（在 Android 设备上 Frida hook `getLoader` 导出解密后的 DEX），当前环境无 Java/模拟器/Frida，成本高。而自托管已经解决了"依赖第三方服务器"这个核心问题，所以这是当前最优解。

完全自主时，`assets/wexshinidie.guard` 这类加密载荷不需要再解；那是原作者的加固方案，不是 TVBox 协议本身的要求。

## 上线

把 `config.json` 上传到任意可公开访问且支持跨域/纯静态文件的空间，拿到 URL 后填进 TVBox 的「配置地址」。每次改完本地文件，重新运行 `python build_config.py` 并覆盖线上文件即可。

建议保留 `analysis/解密报告.md` 作为来源记录，方便以后追溯这份配置的出处和各接口含义。
