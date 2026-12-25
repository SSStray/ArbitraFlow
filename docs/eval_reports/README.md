# 评测方法与本地复现指南 — ArbitraFlow

本目录说明 ArbitraFlow 的离线与在线基准评测协议。公开仓库仅保留方法说明与汇总指标，不提交原始跑批轨迹与私有模型元数据；所有评测均可直接在本地一键复现。

---

## 60 案履约争端基准摘要（离线确定性套件）

评测集位于 `backend/evals/datasets/disputeflow_bench_v1.json`，共 60 个合成履约争端案件，独立核验补救类型、退款金额、时态条款引用与授权证据引用，并在 5 折交叉验证上对比 Direct、Critic、阈值规则与 LinUCB 路由收益：

| 基准指标 | 结果 |
| :--- | ---: |
| 混合检索策略 Recall@4 | **100%** |
| 废旧/过期条款误命中数 | **0** |
| 对抗性校验器违规探针拦截率 | **110 / 110** |
| 测试集跨房间隐私泄漏数 | **0** |
| 直出路径（Direct）连续 3 轮全对率（Pass^3） | 58.33% |
| 对抗复核路径（Critic）连续 3 轮全对率（Pass^3） | **98.33%** |

---

## 本地复现命令

```bash
# 离线完整 60 案评测（无需 API Key）
cd backend
python evals/run_disputeflow_eval.py --mode offline

# 可选：接入自有 OpenAI 兼容模型运行在线评测
ARBITRAFLOW_OFFLINE=false ARBITRAFLOW_LLM_BASE_URL="<your-endpoint>" \
  ARBITRAFLOW_LLM_API_KEY="<your-key>" ARBITRAFLOW_LLM_MODEL="<your-model>" \
  python evals/run_disputeflow_eval.py --mode llm
```
