# 任务清单 — DeployView 原型对齐收尾

- [ ] T1. `tokens.ts` 新增 `colorLine #2a2f3a` 与 `colorPrimary #1677ff`（`shellTokens`，`colorBorderStrong` 之后）。
- [ ] T2. `prototype.less`：`.card h3` 加 `font-weight: 700`（保留内部 `.hint` 的 400 覆盖）。
- [ ] T3. `prototype.less`：`.page-head h1` 加 `font-weight: 700`。
- [ ] T4. `prototype.less`：新增全局 `.tabbar` / `.tabbtn` / `.tabbtn.active` 规则（token 化，逐字移植 demo L447-449）。
- [ ] T5. `DeployView.vue`：删除 scoped 中重复的 `.tabbar` / `.tabbtn` / `.tabbtn.active`（保留 `.deploy-page` / `.hint`）。
- [ ] T6. `DeployView.vue`：确认并清理死代码 `pagerSelectedId` setter（grep 无赋值点后，模板改用 `selectedMachine`）。
- [ ] T7. 运行 `npx vue-tsc --noEmit` 无错误。
- [ ] T8. 运行 `npx vite build` 成功。
- [ ] T9. 运行 `npx vitest run` 全绿（重点 hex-ban / tokens）。
- [ ] T10. 浏览器逐项对照：原型 vs 应用，四个 tab 全覆盖（h1/h3 字重、tabbar/tabbtn、KPI、card、tbl、machineCard、chip）。
- [ ] T11. 跨视图回归抽查：overview / traffic 的 `.card h3` 无错位。
- [ ] T12. 收尾：停止 8099 原型服务器；确认无残留 3001 dev server。
