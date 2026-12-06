# 机器关联视图设计（2026-12-03）

## 目标

把 `bas_machine` 提升为父实体，在 console 机器管理页重建"机器 → node 实例 → Pipeline / 引擎快照 → 模型与服务 → 集群 / 配置参数"的关联视图与下发闭环。页面从静态列表升级为可下钻、可判断、可干预的运维工作台。

## 关联口径（唯一真源）

```
bas_machine
 ├─ bas_instance        .machine_id = machine_id          展示与下发目标
 ├─ profile             machine.profile ?? cluster.baseline_profile ?? "prod"
 │                      （agent_config_service.resolve_machine_profile）
 ├─ pipe_pipeline       .profile == profile AND is_template == false
 ├─ pipe_engine_snapshot.machine_id（一机一行）
 ├─ mdl_service → mdl_card / mdl_deployment
 │                 + ops_workload.model / params_json（真实生效值）
 ├─ cfg_machine_value   （agent 上报实际值）
 │  cfg_machine_draft   （可编辑草稿）
 └─ bas_cluster         → name / baseline_profile
```

**明确不做**：不给 `bas_instance` 加 profile 列；管线归属由机器 profile 决定，UI 上标注"来自机器 profile"。

发布台账 `cfg_version` 已下线，管线不展示 `version/status/publishedAt` 伪字段，改为 `revision + compare + publishedUnsupported`。

## 状态语义

| 状态 | 判定 |
|---|---|
| snapshot `online` | 有快照且 `reported_at` 在 180s 内 |
| snapshot `stale` | 有快照但超过 180s |
| snapshot `offline` | 没有快照行 |
| snapshot `unknown` | 有行但 `reported_at` 缺失 |
| pipeline `match` | 快照 ack 时间在管线文档 revision 之后且 digest 一致 |
| pipeline `drift` | 快照早于 revision 或 digest 不一致 |
| pipeline `offline` / `unknown` | 快照离线 / 缺判定依据 |

`spec_hash` 只作展示字段，**不参与比对**（用户 2026-12-03 确认）。无 ack 时比对结论为 `unknown`，不伪装成 match。

参数状态：`clean / drift / pending / unknown`。热更白名单以 `hot_update_service.WHITELIST` 为准，命中标注"热更新生效"，其余按 catalog `effect` 标注"重启生效"。

## 契约

- `GET /api/v1/machines/relation`：批量查询后内存拼装，只回计数与关键标识 + 徽标；无 N+1；静态路由注册在 `/{machine_id}` 之前。
- `GET /api/v1/machines/{machine_id}/relation?all_params=true`：抽屉详情，回实例、快照三段摘要、管线、模型 + 部署参数、服务 + 验证态、参数三态、集群。缺失一律 `null` + 徽标，不填 0 或"正常"。
- `machine_relation_status.py` 是状态口径唯一来源；前端 `machines.viewmodel.ts` 的枚举与色调映射一一对应。

## 下发闭环

```
查看关联 → 定位机器/实例/服务节点 → 编辑草稿 → 后端 validate_param
 → POST /machines/{id}/deploy → agent pull → ack → report → 回查 drift
```

不新建写路径。`cfg_front_setting_service.update_front` 已修为真实调用 `hot_update_service.update`：白名单外字段落库后进入 `notApplied` 并返回重启提示，下发失败保留库值但清空 `applied`。前端设置页不再二次推送。

## 回归风险

1. 快照 `reported_at` 不随上报刷新 → 180s 后误判 offline；已在 `handle_report` 与模型 `onupdate` 双重修复。
2. `modelsSummary` 曾从不存在的 `engine_info.capabilities.models` 取值；现改取 `ops_workload.model`。
3. 首请求 JIT 导致超时（声纹链路历史问题）；详情端点为只读聚合，不引入新推理。
4. 白名单外音色字段（如 `audio.output.voice`）保存成功但下发被拒；必须显示 `notApplied`，不得显示"已生效"。
5. 提示词 2000 字上限由前端与后端双重校验。
6. 下发失败不回滚已落库草稿，必须通过 `hotUpdateError` 与状态徽标显式呈现。
7. `operator` 看不到需要 `console:template:create` 的"保存为模板"入口。

## 非目标

- 不引入新组件库、不换 antd 表格；沿用 `styles/tokens.ts` 与自绘 proto 组件。
- 不实现 Egress 服务端录制、不新增 agent 命令类型之外的写链路。
