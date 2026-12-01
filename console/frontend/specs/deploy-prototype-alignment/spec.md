# DeployView 原型对齐 — 收尾规约 (Spec)

## 背景
`src/views/DeployView.vue` 已由前序会话整体重写，模板镜像原型
`console/design/console-refactor-demo.html` 的 `renderDeploy → deployTabbar → deployTabParams`，
并移除了原型中不存在的面板（TemplateSelectBar、节点资源卡、运行时/声明切换表、独立日志面板、
SCENES 场景列表、草稿内联编辑器等）。子组件（MachinePager、三个 Tab、SmartSettingsPanel、
TemplatePanel）已对齐。`prototype.less` 是原型 CSS 的逐字移植（裸 hex → `--s2s-*` token），
经 `src/styles/index.less` 全局引入。

浏览器实测对照（视口 ~835px）后，仅剩少量视觉偏差与一项结构清理待完成。本规约覆盖**最终增量修复
+ 逐项校验门禁**，不重做已完成的重写。

## 目标
使 `/console/deploy` 在布局、间距、字号/字重/颜色、圆角、面板样式、交互上与原型 `#/deploy` 1:1 对齐，
无样式偏差或功能缺失，并通过类型检查 / 构建 / 全量测试。

## 非目标
- 不改动已对齐的子组件（SmartSettingsPanel / TemplatePanel / PKpi）输出。
- 不新增原型中不存在的功能或面板。
- 不重构业务逻辑（viewmodel / store / api），除非为消除死代码。
- 不触碰 voice / topo / layout 壳样式。

## 原型基准（已核对源码行号）
| 元素 | 原型位置 | 目标值 |
|---|---|---|
| `.page-head h1` font-weight | demo L66（无声明，UA 默认粗体=700） | 700 |
| `.card h3` font-weight | demo L71（无声明，UA 默认粗体=700） | 700 |
| `.tabbar` | demo L447 | `display:flex;gap:4px;border-bottom:1px solid var(--line,#2a2f3a);margin:0 0 14px;flex-wrap:wrap` |
| `.tabbtn` | demo L448 | `background:none;border:none;border-bottom:2px solid transparent;color:var(--muted);padding:8px 14px;font-size:13px;cursor:pointer` |
| `.tabbtn.active` | demo L449 | `color:var(--text);border-bottom-color:#1677ff;font-weight:600` |
| KPI 配色 | demo L4113-4116 | params 有漂移→`var(--warning)`；ops→`var(--danger)`；hot→`var(--cyan)`；scene→默认 |
| `.tbl td` font-size | demo L80/L82 | 继承 `table.tbl` 的 13px（无独立声明） |

根因：Ant Design 全局 reset 把 `h1`/`h3` 的 UA 默认粗体覆盖为 500，故需显式声明 700。
原型 `.tabbar`/`.tabbtn` 未移植进 `prototype.less`，当前仅在 DeployView scoped 内定义，
且 active 下划线色误用了 `--s2s-color-accent`(#5b8cff) 而非原型的 `#1677ff`。

## Token 与 hex 禁令约束
- `src/styles/tokens.ts` 是 token 唯一定义源，**被 hex-ban 测试豁免**（`EXEMPT` 含 `styles/tokens.ts`），
  可写裸 hex。
- `TOKEN_ENFORCED_GLOBS` 含 `src/styles/**`，故 `prototype.less` 内**禁止裸 hex**，只能用 `--s2s-*`。
- `applyTokens.ts` 自动把 `shellTokens` 的每个 camelCase 字段注入为 `--s2s-kebab`，新增字段即自动可用。
- `tokens.spec.ts` 仅断言部分 token 被注入、不校验完整形状 → 新增 token 不会破坏该测试。
- `DeployView.vue` **不在** hex 禁令清单内，但其 scoped 样式仍应优先消费 token。

## 变更清单（精确到文件/位置）

### 1. `src/styles/tokens.ts` — 新增 2 个 token
在 `shellTokens` 中新增：
```ts
colorLine: '#2a2f3a',      // 原型 --line：tabbar 底部分隔线
colorPrimary: '#1677ff',   // 原型 .tabbtn.active 下划线色（Ant 主蓝）
```
插入位置：`colorBorderStrong` 之后、`colorText` 之前（保持语义分组）。
自动注入为 `--s2s-color-line` / `--s2s-color-primary`。

### 2. `src/styles/prototype.less` — 3 处编辑
**(a)** `.card h3`（L14-26）：在 `font-size: 14px;` 后加 `font-weight: 700;`。
保留其内部 `.hint { font-weight: 400 }` 覆盖不变。

**(b)** `.page-head h1`（L1248-1251）：在 `font-size: 20px;` 后加 `font-weight: 700;`。

**(c)** 新增全局 `.tabbar` / `.tabbtn` 规则（放在 `.spacer` 定义之后、`/* ---- deploy */` 注释之前），
逐字移植 demo L447-449，hex 替换为 token：
```less
.tabbar {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--s2s-color-line);
  margin: 0 0 14px;
  flex-wrap: wrap;
}
.tabbtn {
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--s2s-color-muted);
  padding: 8px 14px;
  font-size: 13px;
  cursor: pointer;
}
.tabbtn.active {
  color: var(--s2s-color-text);
  border-bottom-color: var(--s2s-color-primary);
  font-weight: 600;
}
```

### 3. `src/views/DeployView.vue` — 移除重复 scoped 规则
删除 `<style scoped>` 中现有的 `.tabbar` / `.tabbtn` / `.tabbtn.active` 三块（当前 L562-582），
因已上移为全局。保留 `.deploy-page` 与 `.hint` scoped 规则（`.hint` 无全局定义，组件自包含）。

### 4. `src/views/DeployView.vue` — 清理死代码（确认后执行）
`pagerSelectedId` computed（L56-64）的 setter 从未被调用：模板用 `:selected-id="pagerSelectedId"`
传 getter 值，同时用内联 `@update:selected-id` 直接写 `selectedMachine`。
- 先 grep 确认无 `pagerSelectedId =` 赋值点。
- 确认后删除该 computed，把模板 `:selected-id="pagerSelectedId"` 改为 `:selected-id="selectedMachine"`。
- 若 MachinePager 期望 `v-model` 语义则保留并改为标准 `v-model:selected-id`；以最小改动为原则。

## 校验（验收门禁，全部通过方可完成）
1. **类型检查**：`npx vue-tsc --noEmit` 无错误。
2. **构建**：`npx vite build` 成功。
3. **全量测试**：`npx vitest run` 全绿，重点：
   - `hex-ban`（`src/styles/hex-ban.spec.ts`）——确认 `prototype.less` 新增规则无裸 hex。
   - `tokens`（`src/styles/tokens.spec.ts`）——确认新增 token 注入正常。
4. **浏览器逐项对照**（用 MCP `integrated_code_mode` → `Exec` → `browser_evaluate` 提取 computed style）：
   视口对齐 ~835px，分别打开原型 `http://127.0.0.1:8099/console-refactor-demo.html#/deploy`
   与应用 `http://localhost:3000/console/deploy`（admin/admin123456），切换四个 tab，逐项核对：
   - `.page-head h1` font-weight = 700；font-size 20px；颜色 #e6e8f0；margin-bottom 6px。
   - `.card h3` font-weight = 700；font-size 14px；margin-bottom 12px；display flex; gap 8px。
   - `.tabbar` flex/gap 4px/border-bottom #2a2f3a/margin-bottom 14px。
   - `.tabbtn` padding 8px 14px / font 13px；`.tabbtn.active` color #e6e8f0 / border-bottom-color #1677ff / font-weight 600。
   - 四个 KPI：padding 14px 16px / radius 10px；label 12px #8b93a7；value 24px / 680 / tabular-nums / margin-top 6px；
     sub 11px #5b6478 / margin-top 4px；value 色与原型一致（params 有漂移→#e8b339，ops→#f0655c，hot→#22d3ee，scene→默认）。
   - `.card` padding 16px 18px / border #232b45 / radius 10px / margin-bottom 16px。
   - `.tbl` 13px；th 12px #5b6478 / 500 / padding 8px 10px / border-bottom #2e3856；td padding 9px 10px / vertical-align middle。
   - machineCard padding 10px 14px / radius 10px；chip active 样式。
   - 无元素溢出、错位、横向滚动异常（`.tscroll` 内表格除外）。
5. **跨视图回归**：因 `.card h3` 改为全局 700，抽查 `/console/overview` 与 `/console/traffic`
   的 `.card h3` 仍与其各自原型一致（原型 h3 本为粗体），无布局错位。
6. **数据态一致**：确保 KPI 配色对照时原型与应用处于相同 drift 状态（避免把数据差异误判为样式差异）。

## 收尾
- 停止背景中的原型静态服务器（`python -m http.server 8099`，命令 ID `yzhixiwdtc`）。
- 确认无冗余 vite dev server（3001 端口）残留。
- 不提交 `dist/` 等构建产物；是否提交由用户后续决定（本规约不自动 commit）。

## 风险与回滚
- 新增 token 向后兼容，仅新增不修改，风险极低。
- `.card h3` 全局变粗体：若某视图依赖非粗体 h3 会出现回归——已在验收 5 覆盖；若发现回归，
  将 `font-weight: 700` 限定到 DeployView scoped 而非全局。
- 所有编辑均为最小 diff，可逐文件回滚。
