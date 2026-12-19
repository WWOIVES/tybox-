# 自己维护 TVBox 配置

## 上线

把 `config.json` 上传到任意可公开访问且支持跨域/纯静态文件的空间，拿到 URL 后填进 TVBox 的「配置地址」。每次改完本地文件，重新运行 `python build_config.py` 并覆盖线上文件即可。

建议保留 `analysis/解密报告.md` 作为来源记录，方便以后追溯这份配置的出处和各接口含义。
