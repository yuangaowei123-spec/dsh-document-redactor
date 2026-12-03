# 决策稿：插件启用保险库加密（分支 feat/vault-encryption）

## 现状（2026-12-03 晚，可直接合）

已 rebase 到最新的 `feat/engine-sync-1.6.0`（含 DS v1.7.2 的 IP 默认启用），
只剩一个提交，回归 **Node 48/48、Python 102/102**。合并就是一次 fast-forward：

```bash
git checkout feat/engine-sync-1.6.0
git merge --ff-only feat/vault-encryption      # 或 --no-ff 保留分支痕迹
```

合并后要做的三件：版本号改 `1.7.0`、补 `RELEASE-NOTES-1.7.0.md`、
重新出包并替换服务器上的固定文件名（官网链接不用动，仍指向同名文件）。

## 一句话

mapping 与审计日志在磁盘上改为密文，用户下载时由本机服务解密后给出；历史明文照常可读，
现有项目无需迁移。分支已实现并通过 Node 48 / Python 102，**等克拉决定是否并入 1.7.0**。

## 为什么现在做

DS 端自 v1.6.5 起已加密，起因是"能跑本机命令的 AI 只要 `cat *.mapping.json`
就能拿到全部原文"。插件端一直是明文，同一个风险敞口；而 `.mapping.json` 就躺在
会话目录里，和脱敏稿同级。

先前判断"缺 cryptography 依赖"是错的：它是 `pdfminer.six` 的硬依赖，任何平台都会装。
真正的成本只有"读路径要改"，这部分已完成。

## 改了什么

| 文件 | 改动 |
|---|---|
| `core/scripts/_vault.py` | 换成 DS 的 Fernet 实现；`key_path()` 改读 `DOCUMENT_REDACTOR_DATA_ROOT`（插件数据目录），密钥 `<data-root>/vault.key`，权限 600 |
| `runtime.py` | 启动服务前注入 `DOCUMENT_REDACTOR_DATA_ROOT` |
| `core/scripts/contract_app_server.py` | 下载处理器解密后再发（两处：`/download/`、`/history/download/`）；历史元数据 `_hist_meta` 改 `VAULT.load` |
| `core/scripts/requirements.txt` | 显式声明 `cryptography>=36`（原本靠 pdfminer 传递依赖，不该依赖巧合） |
| `test/vault_encryption_test.py` | 6 项：落盘密文、密钥位置与权限、下载解密、历史可读、还原、历史明文兼容 |
| 其余测试 | 读 mapping 的地方统一走 `VAULT.load`；`test/vault_env.py` 把密钥钉在临时目录 |

## 对用户的影响

- **落盘**：新产出的 `*.mapping.json` / `*.redaction.log` 是 `DSV1\0` 开头的二进制，`cat` 看到乱码。
- **下载**：点"下载 JSON 映射"拿到的仍是**可读 JSON**（服务端解密），行为不变。
- **还原**：不变，引擎 `load` 兼容新旧两种格式。
- **旧项目**：明文 mapping 直接可读，无需迁移。
- **新增运维要求**：`<data-root>/vault.key` 丢了就再也还原不了旧 mapping（密钥与数据同目录，
  一起备份即可；删数据目录=连 mapping 一起删）。

## 合并计划（若同意）

1. `git merge --no-ff feat/vault-encryption` 到 1.6.0 分支，版本号改 `1.7.0`；
2. `docs/RELEASE-NOTES-1.7.0.md` 写清"映射改为密文、下载仍为明文、密钥要备份"；
3. `bash scripts/prepare_release.sh` 重新出包（内容变了，sha256 会变）；
4. Windows 侧确认 `cryptography` 装得上（`pip install -r requirements.txt` 会带下来），
   再跑 `scripts/windows_verify.ps1`。

## 不合并的话

保持 1.6.0 明文；`_vault.py` 文件头已写明"明文是明确决策"，不会误导后来者。
