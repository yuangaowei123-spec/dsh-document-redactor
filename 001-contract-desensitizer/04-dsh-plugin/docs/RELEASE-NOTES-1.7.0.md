# 文书脱敏工作台 v1.7.0

在 1.6.0（引擎同步 DS 1.7.2、七类检测修复、PDF 改 Pillow）之上，启用**保险库加密**。

## 映射与日志改为密文

- `*.mapping.json`、`*.redaction.log`、`*.restore.log` 落盘为 Fernet 密文（`DSV1\0` 开头），
  `cat` 看到的是乱码。起因与 DS v1.6.5 相同：能跑本机命令的 AI 读一眼 mapping 就拿到全部原文。
- 密钥在插件数据目录的 `vault.key`（权限 600，与会话目录分开）。**密钥丢了旧 mapping 无法还原**，
  备份插件数据目录时一并备份。
- 下载"JSON 映射"得到的仍是**可读 JSON**——服务端解密后再发，行为不变。
- 旧项目的明文 mapping 照常可读，无需迁移；新产出一律密文。

## 依赖

- 显式声明 `cryptography>=36`（原先只是 `pdfminer.six` 的传递依赖，不该依赖巧合）。
- 移除遗留的 `reportlab`：PDF 合成早已改用 Pillow，但环境校验仍在 import 它；
  环境里若是 reportlab 5.x（Python 3.9 下 import 即抛），校验会永远失败、每次启动重装。

## 验证

```sh
DSH_TEST_PYTHON=/path/to/venv/bin/python bash test/run_all.sh
```

Node 48/48、Python 102/102（新增保险库用例 6 项）。

## 已知边界

- 钥匙与数据同目录：删数据目录等于连 mapping 一起删，无法只留其一。
- 能读写本机文件系统、又知道 `vault.key` 位置的进程仍可解密——这是"防顺手 cat"的门槛，
  不是对本机 root 的密码学隔离。
- Windows 实机仍未验证。
