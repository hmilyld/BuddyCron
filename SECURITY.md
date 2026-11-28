# 安全策略

BuddyCron 在本机持有你所有账号的 access token 与 refresh token。安全问题优先私下处理，
**不要**在公开 issue、讨论区或 PR 里贴漏洞细节、token、账号库或未脱敏的日志。

## 支持范围

只修复最新发布版本（`core/version.py` 里的版本）上的安全问题。旧版本请先升级再复现。

## 怎么报告

优先使用 GitHub 的私密漏洞报告：

1. 打开 <https://github.com/hmilyld/BuddyCron/security/advisories/new>
2. 填写复现步骤与影响

如果该入口不可用，开一个**不含任何细节**的 issue，只说明「有一个安全问题，需要私下渠道」，
维护者会回复联系方式。

报告里请包含：

- 受影响的版本与部署方式（Docker / systemd / 直接运行）
- 复现步骤，尽量最小化
- 影响：能读到什么、能改什么、是否需要已登录
- 你的修复建议（可选）

## 请不要提供

- 真实的 `accessToken` / `refreshToken` / `BUDDYCRON_PASSWORD`
- `accounts.json`、`config.json`、`state.json`
- 未脱敏的日志原文。需要贴日志时，把 token 和昵称替换成 `xxx`

## 响应

这是个人维护的项目，没有固定 SLA，但会尽快确认收到并给出判断。
修复发布后会在 Release 里说明；需要致谢的话请告诉我想用的名字。

## 在范围内

- 登录绕过、会话伪造、口令校验缺陷
- Host / Origin / HTTPS 守卫被绕过
- token 通过日志、错误信息或接口泄露
- 路径穿越、任意文件读写、SSRF
- 数据目录权限问题（应为 0700 / 0600）
- 依赖或镜像的供应链问题

## 不在范围内

- WorkBuddy / CodeBuddy 服务端本身的行为与接口变更
- 因违反官方服务条款使用本工具而导致的封号或数据损失
- 需要物理接触设备、已被入侵的主机或恶意浏览器扩展的攻击
- 单纯的「工具会被服务端检测」这类已知风险（README 的免责声明已覆盖）
