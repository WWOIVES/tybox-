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

**当前状态：已自托管 + 已完成离线解密，不依赖第三方服务器。**

### 加固原包（运行时解密方案）

spider 包（伪装成 jpg 的 ZIP/APK，1,080,721 字节）已放在 `spider/wexguard.bin`，通过本仓库 raw 地址对外提供：

```
https://raw.githubusercontent.com/WWOIVES/tybox-/main/spider/wexguard.bin
```

`parts/settings.json` 里 `spider_file` 指向本地文件、`spider_public_url` 指向上面地址，构建脚本会自动计算 MD5（`27a4dc1c26a0a839ba248264a8e9245e`）。TVBox 下载这个包后，由包内 `wexguard_v8.so` 在设备上运行时解密并加载真正的 spider DEX。

### 明文解密产物（本仓库 `decrypted/`）

加固载荷 `wexshinidie.guard` 已完成**纯静态离线解密**（无需 Android 设备/Frida），还原出未加固的明文 spider 包。产物在 `decrypted/`：

| 文件 | 说明 |
|---|---|
| `decrypted/wex_spider_plaintext.zip` | 明文 spider 包，1,017,279 字节，MD5 `54421cc2828cc11b5530f378cebd8c9a`，ZIP CRC 全部校验通过 |
| `decrypted/classes.dex` | 解压出的 DEX（2.21MB / 1217 类），直接对应原 spider 实现 |
| `decrypted/assets/libwex_*.so` | 明文包内原生库 |
| `decrypted/config_plain.json` | 去加固配置：97 处 `api` 由 `csp_*Guard` 还原为 `com.github.catvod.spider.*`，`spider` 指向明文包 |
| `decrypted/guard_to_plain_map.json` | 85 条 `csp_XGuard → com.github.catvod.spider.X` 类名映射 |
| `decrypted/解密报告.md` | 解密过程与校验结果 |

明文包 raw 地址：

```
https://raw.githubusercontent.com/WWOIVES/tybox-/main/decrypted/wex_spider_plaintext.zip
```

解密方法（Unicorn 模拟执行）：用 unicorn 跑 `libwexguard_v8.so`，模拟 datadiv 字符串解码与 JNI 调用，`InputStream.read` 喂入密文、截获 `FileOutputStream.write` 得到明文。关键点：

- datadiv 解码函数 `@0x1a44`；native 地址 `proxyInvoke=0x4634`、`getSpider=0x4f90`、`getLoader=0x5894`
- JNI 表索引：`FindClass=6`、`GetMethodID=33`、`NewByteArray=176`、`CallIntMethodV=49`、`CallVoidMethodA=61`、`NewStringUTF=167`、`GetByteArrayElements=184`、`ReleaseByteArrayElements=192`、`GetArrayLength=171`
- `ExceptionCheck`/`ExceptionClear` 必须返回 0；每 8000 万指令分段、按 8192B 块号去重
- 完整脚本见 `analysis/sim_decrypt.py`（本仓库未收录 analysis 脚本，仅收录产物）

### 三档维护级别

| 级别 | 做法 | 独立性 |
|---|---|---|
| 当前（中等） | 加固包自托管 + 明文包解密产物已备齐 | 不依赖原服务器 |
| 完全自主 | 用 `decrypted/classes.dex` 里的类名做参考，自己写普通 CatVod spider，替换 `spider` 地址和 `api` 类名 | 完全自主可控 |

要在 TVBox 上切换到明文方案：用 `decrypted/config_plain.json` 作为配置，spider 填上面的明文包 raw 地址即可。建议先在设备上实测通过再正式切换。

## 上线

把 `config.json` 上传到任意可公开访问且支持跨域/纯静态文件的空间，拿到 URL 后填进 TVBox 的「配置地址」。每次改完本地文件，重新运行 `python build_config.py` 并覆盖线上文件即可。

建议保留 `analysis/解密报告.md` 作为来源记录，方便以后追溯这份配置的出处和各接口含义。
