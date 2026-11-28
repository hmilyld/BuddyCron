## 变更

<!-- 这个 PR 解决什么问题？为什么这样改？ -->

## 类型

- [ ] 修复
- [ ] 新功能
- [ ] 文档
- [ ] 重构（不改变行为）
- [ ] 构建 / CI
- [ ] 其他：

## 验证

- [ ] `python3 -m unittest discover -s tests` 通过
- [ ] 改了界面：`python3 web/build.py` 并提交了 `web/dist/`
- [ ] 用户可见的变更已写入 `CHANGELOG.md` 的 `[Unreleased]`

跑过的其他命令与结果：

```text

```

## 兼容性

<!-- 是否影响 CLI 参数、环境变量、配置文件或数据格式？没有就写「无」。 -->

## 检查

- [ ] 没有提交 `accounts.json` / `config.json` / `state.json` / `logs/`
- [ ] 没有贴入 token、口令、真实昵称或未脱敏日志
- [ ] 没有新增运行时第三方依赖，没有在运行时引入 CDN
- [ ] 提交信息符合 Conventional Commits
