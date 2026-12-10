# 丝径 · 木偶纸模演具尺寸特征兼容

虚构的薄榆小戏社用桌面纸偶模型做室内排练。器材员需要把尺表读数跟换装后的导孔比对。之前厘米、毫米和旧尺量规混投，几乎相同的数据会得到不同片单。丝径接收纸偶装具规格和真实尺表版本，给排练台返回测试用纸偶是否可装配的版本化提示。

查询围绕纸偶演具的线径和导孔量规，交付带特征版本、数据龄和保守误差条的演具装配建议。不可换算的单位、过时量规或硬件换装使旧建议失效，转人工抽检。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call convert-caliper-reading --role viewer --body '{"code":"C-11","reading":0.194,"at":300}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19817/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 纸偶导孔 | `guide-clearance` | 把孔径误差扣成可通过线径，缩放读取时保留实际型号。 |
| 量具台账 | `convert-caliper-reading` | 换算标称单位并应用量具偏移与不确定区间，旧量具不作生产建议。 |
| 线径读数列 | `diameter-at-time` | 保留读数原单位，禁止未来数据回流或换尺后沿用同一读取。 |
| 排练台特征契约 | `project-thread-feature` | 在线双版本投影并给历史数据扩大保守误差区间。 |
| 排练适配判据 | `decide-puppet-fit` | 使用当前投影加上已核对的导孔，在线判定误差带是否完全落入规格。 |
| 季印底图选版 | `submit-season-base-map` / `get-season-base-map` | 一季场单逐场登记导孔、开演时刻、占台分钟与开演时所用尺版；按各版尺场数与分钟汇总，默认以“副图挂次最少”选唯一底图（`policy=least_blocking` 改为副图遮挡分钟最少，也可用 `base_version` 显式指定），返回需挂副图的场数与分钟。首次交单即在同一事务冻结订单与逐场快照；同季同单重试（含 `Idempotency-Key`）与事后尺台账修订都不改变凭季号查到的版别和副图场数、分钟。`submit-season-print`、`get-season-print` 等为同义命令名，`browse-season-print`、`revisions-season-print` 提供列表与证据复核。 |

在线算法采用单位投影、双版本兼容、观测时限和保守区间相交。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
