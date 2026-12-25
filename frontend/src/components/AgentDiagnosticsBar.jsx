import React, { useMemo } from "react";
import {
  Activity,
  Cpu,
  ShieldCheck,
  AlertTriangle,
  Database,
} from "lucide-react";

const STAGE_LABELS = {
  intake: "接待",
  verification: "三分支核验",
  draft: "初审草案",
  critic: "对抗 Critic",
};

export function AgentDiagnosticsBar({ caseData, traces }) {
  const summary = useMemo(() => {
    const byStage = new Map();
    let hit = 0;
    let miss = 0;
    let latestMemory = null;

    for (const span of traces || []) {
      const a = span.attributes || {};
      const prev = byStage.get(span.name) || { count: 0, ms: 0 };
      byStage.set(span.name, {
        count: prev.count + 1,
        ms: prev.ms + Number(a.latency_ms || 0),
      });
      hit += Number(a.prompt_cache_hit_tokens || 0);
      miss += Number(a.prompt_cache_miss_tokens || 0);
      if (a.context_budget_chars) {
        latestMemory = {
          compacted: Number(a.compacted_turns || 0),
          recent: Number(a.recent_turns || 0),
          chars: Number(a.context_chars || 0),
          budget: Number(a.context_budget_chars || 3200),
        };
      }
    }

    const totalTokens = hit + miss;
    const cacheRate = totalTokens > 0 ? Math.round((hit / totalTokens) * 100) : null;
    const lastReward = (caseData?.assessment?.rewards || []).at(-1);
    const route = caseData?.assessment?.route;
    const conflicts = caseData?.dossier?.payload?.matrix?.conflicts?.length ?? 0;

    return {
      stages: Array.from(byStage.entries()),
      cacheRate,
      hit,
      totalTokens,
      latestMemory,
      lastReward,
      route,
      conflicts,
    };
  }, [caseData, traces]);

  if (summary.stages.length === 0 && !summary.lastReward) {
    return null;
  }

  const violations = summary.lastReward?.violations || [];
  const passedCount = Math.max(0, 6 - violations.length);

  return (
    <div className="diagnostics-strip" role="status" aria-label="Agent 执行诊断条">
      <div className="diagnostics-group">
        <span className="diagnostics-label">
          <Activity size={12} />
          执行轨迹
        </span>
        {summary.stages.map(([stage, info]) => (
          <span key={stage} className="diag-chip mono">
            {STAGE_LABELS[stage] || stage} · {info.ms.toFixed(1)}ms
          </span>
        ))}
      </div>

      <div className="diagnostics-group">
        {summary.cacheRate !== null && (
          <span className="diag-chip mono" title={`命中 ${summary.hit} / 总输入 ${summary.totalTokens} tokens`}>
            <Cpu size={11} />
            前缀缓存 {summary.cacheRate}%
          </span>
        )}

        {summary.latestMemory && (
          <span
            className="diag-chip mono"
            title="ContextLens 按可见域隔离滑动窗口与早期对话摘要压缩统计"
          >
            <Database size={11} />
            上下文 {summary.latestMemory.chars}/{summary.latestMemory.budget}字 · 压缩{" "}
            {summary.latestMemory.compacted}轮
          </span>
        )}

        {summary.route && (
          <span className={`diag-chip ${summary.route.action === "CRITIC" ? "warn" : "good"}`}>
            Bandit → {summary.route.action === "CRITIC" ? "Critic 复核" : "直通送审"}
          </span>
        )}

        {summary.lastReward && (
          <span className={`diag-chip ${summary.lastReward.passed ? "good" : "danger"}`}>
            {summary.lastReward.passed ? <ShieldCheck size={12} /> : <AlertTriangle size={12} />}
            零 Token 护栏 {passedCount}/6
          </span>
        )}

        {summary.conflicts > 0 && (
          <span className="diag-chip danger">冲突 {summary.conflicts} 项</span>
        )}
      </div>
    </div>
  );
}
