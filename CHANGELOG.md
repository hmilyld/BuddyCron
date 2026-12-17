# Changelog

版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

发布时 CI 会从本文件里抽取对应版本的段落作为 Release 说明，所以**每个要发布的版本
必须有对应段落**（格式见下方）。抽取逻辑在 `scripts/changelog.py`，测试会校验
`core/version.py` 里的版本在本文件里存在。

## [0.2.1] - 2026-12-17

### 修复

- **token 刷新自锁导致签到停摆**：`refresh_account()` 持有 `run.lock` 后又调用会
  重新加锁的 `_write_auth()`，同一进程二次 `flock` 永久卡死；access token 到期后
  每次运行都跑满 `TimeoutStartSec` 被杀。改为调用已持锁的写入函数，刷新失败也会
  正常释放锁。
- **刷新后的 token 未传给后续段落**：签到刷新凭证后，成长中心、礼包和积分仍拿旧
  token 请求，礼包接口 401 导致整轮判失败。现在同一轮内各段共享最新凭证，并合并
  多次刷新的字段，避免后一次只返回 accessToken 时把新 refreshToken 写回旧值。
- 刷新链明确失效时标记账号「需重新登录」，Web 页可直接看到原因。

### 工程化

- CI 的界面构建从 Node 20 升到 **Node 24**（Node 20 已 EOL）；README 与 CONTRIBUTING
  的推荐版本同步为 22+。

## [0.2.0] - 2026-11-28

本次没有新增签到能力，主要是工程化、文档与部署修复：补上许可证与协作文件、
建立测试矩阵与密钥扫描、替换含个人信息的文档截图。

### 工程化

- 补 **MIT 许可证**。此前仓库没有 LICENSE，他人无法合法使用或贡献。
- 新增 `SECURITY.md`：漏洞私下报告流程、支持范围与「不要贴 token」的提醒。
- 新增 `CONTRIBUTING.md`、`CODE_OF_CONDUCT.md` 与 issue / PR 模板，贡献流程不再是口口相传。
- 新增 `.editorconfig`，统一缩进、换行与文件编码。
- CI 测试矩阵扩到 Python 3.11 / 3.12 / 3.13，补 ruff 检查与覆盖率报告（只报告，不设门槛）。
  CI 令牌改为只读，同一分支的新推送会取消旧任务。
- 新增 10 个 Web 层测试：Host / Origin / HTTPS / Cookie / 登录限流，以及「接口不外泄 token」。
- 清理 9 个未使用的导入与一个赋值后从未使用的局部变量。
- `tests/test_core.py`（1811 行）按模块拆成 9 个测试文件：http / runner / growth /
  auth / credits / checkin / logs / ui / project。只做移动，用例数与断言不变。
- CI 与发布流程里的 Action 全部固定到 commit SHA，新增 Dependabot（npm /
  github-actions / docker，每周分组更新）与 gitleaks 密钥扫描（push + PR，含历史）。
  仓库侧同时开启了 Dependabot alerts 与 security updates。

### 变更

- README 写明 **Python 3.11+ / Linux+macOS** 的支持范围，并补上贡献、安全与许可证入口。
- `stack.yml` 的镜像仓库改成 `BUDDYCRON_IMAGE`（默认仍是上游 ghcr），fork 后不会
  误拉上游镜像；README 补 `BUDDYCRON_IMAGE` / `BUDDYCRON_TAG` 的说明。
- `deploy/install.sh` 一并安装 `buddycron-web.service`，但**不自动启用**——同一台机器
  跑 Docker 版时启用它会抢端口，脚本会把启用命令打印出来。

### 修复

- 文档截图换成脱敏演示账号。旧图里出现了疑似真实的昵称与手机号，且版本号还停在 0.1.0。
- `deploy/buddycron-daily.service` 与 `buddycron-poll.service` 里各有一行说明没注释，
  systemd 报 `Missing '=', ignoring line`；注释后 `systemd-analyze verify` 无告警。
- 补回 `tests/test_core.py` 里丢失的 `test_named_volume_permissions` 方法名，
  该检查此前混在 `test_compose_and_stack_agree_on_essentials` 里执行。

## [0.1.3] - 2026-11-28

### 修复

- **本月签到日历归零**：服务端 `checkin-activity-status` 不再返回
  `checkin_dates`（变成 `null`），`week_progress` 也一起变成全 `false`，
  但 `streak_days` 仍然准确。此前保存账号记录时直接用接口返回的空数组覆盖
  本地记录，连签 23 天的账号日历会始终显示 0。
- **签到记录改为只增不减**：服务端没有日期时，用连签天数反推最近连续签到的
  日期；本地已经记录过的日期不会被一次空值抹掉。升级后首次运行会自动回填，
  不需要重新签到。

## [0.1.2] - 2026-11-06

### 修复

- **命名卷权限**：镜像里的 `/data` 是 `mkdir` 之后没 chown，属主为 `root:root`，
  而容器以 `USER 1000` 运行。命名卷首次挂载到空目录时会复制镜像里的属主，
  于是容器写不了 `/data`，报 `PermissionError: /data/.config.json`。
  现在 `mkdir` 时就 chown 成 1000:1000，命名卷初始化会继承正确属主。
  之前只有用绑定挂载才不会踩到这个问题。

### 变更

- **stack.yml 改回命名卷**。镜像修好属主之后，命名卷在 swarm 下比绑定挂载省事
  （不需要每个节点都准备目录）。想用绑定挂载的话，注释里写了怎么换。
- `stack.yml` 的网络不写死 `driver: overlay`，`docker compose` 模式也能跑。

## [0.1.1] - 2026-11-06

### 修复

- **镜像地址大小写**：`github.repository` 保留仓库名的大小写（`hmilyld/BuddyCron`），
  而 Docker 镜像名必须全小写。原先 Release 里写的是 `ghcr.io/hmilyld/BuddyCron`，
  复制那条 `docker pull` 会失败。现在固定为 `ghcr.io/hmilyld/buddycron`。
- **CI 触发分支**：工作流里写的 `main`，而仓库默认分支是 `master`，推送到 master
  不会触发 CI。已改为 `master`。

### 变更

- **发布说明改从 CHANGELOG 生成**。原先用 GitHub 的 `generate_release_notes`，
  它按 commit 列表生成，读者看到的是「fix(ci): ...」这种开发者视角的碎片。
  现在 `CHANGELOG.md` 是唯一来源，`scripts/changelog.py` 负责抽取。
- **CI 增加 CHANGELOG 校验**：tag 对应的版本在 `CHANGELOG.md` 里没有段落时直接失败，
  避免发布出空白说明。

## [0.1.0] - 2026-11-06

首个版本。

### 新增

- **多账号签到**：每个账号独立 OAuth 授权，各自持有独立的 refresh 链，互不影响。
- **成长中心**：旅行领奖与派出、任务接取与领奖、断登补登、连登兑换、抽奖、Buddy 盲盒，
  七段按固定顺序执行。
- **积分看板**：余额、按用途分组、包级到期时间、订阅类型。按账号折叠，点开看明细。
- **每日自动签到**：默认 09:00 起跑（随机延迟 0~60 分），09/13/17/21 点补签兜底。
  关机错过后开机自动补跑。
- **Web 界面**：签到日历、积分合计、账号列表、日志查看，支持明暗主题切换。
- **单口令登录**：PBKDF2-HMAC-SHA256（20 万轮）散列存储，签名 cookie 会话，
  连续 5 次失败锁 5 分钟。
- **结构化日志**：按日分文件，每行一个 JSON，记每段细节，写前脱敏，保留 6 个月。
- **Docker 部署**：多架构镜像（amd64 / arm64），数据目录挂载，容器内自带调度。

### 说明

- 接口契约来自官方前端 bundle 实测，服务端改版可能失效。
- 任务类积分（一次性 1800）需要在客户端里完成真实操作，工具只负责「接取 + 领奖」两端。
- 旅行每天只能派一次，早领礼物不增加收益。
