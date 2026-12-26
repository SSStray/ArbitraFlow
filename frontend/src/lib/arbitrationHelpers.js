import { formatMoney, calcRefundLimit } from "./constants.js";

export const CLAIM_TYPE_LABELS = {
  partial_refund: "仅退差价",
  return_refund: "退货退款",
  full_refund: "全额退款",
  resend: "要求补发",
  other: "其他诉求",
};

export const NEGOTIATION_ACTOR_LABELS = {
  BUYER: "买家",
  MERCHANT: "商家",
  PLATFORM: "平台系统",
};

export function calcNegotiationGap(snapshot) {
  const snap = snapshot || {};
  const buyerAmount = Number(snap.requested_amount ?? 0);
  const hasMerchantOffer =
    snap.merchant_offer_amount !== null &&
    snap.merchant_offer_amount !== undefined &&
    !Number.isNaN(Number(snap.merchant_offer_amount));
  const merchantAmount = hasMerchantOffer ? Number(snap.merchant_offer_amount) : 0;
  const gap = Math.max(0, Math.round((buyerAmount - merchantAmount) * 100) / 100);
  const history = Array.isArray(snap.negotiation_history)
    ? snap.negotiation_history
    : [];
  const partyTurns = history.filter(
    (entry) => entry.actor === "BUYER" || entry.actor === "MERCHANT",
  ).length;
  const rounds = Math.max(1, Math.ceil(partyTurns / 2));
  return {
    buyerAmount,
    merchantAmount,
    hasMerchantOffer,
    gap,
    rounds,
    history,
    hasHistory: history.length > 0,
  };
}

export function humanizeConflict(rawText, snapshot = {}) {
  const text = String(rawText || "");
  const lower = text.toLowerCase();
  if (lower.startsWith("weight") || text.includes("称重")) {
    const exp = snapshot?.expected_weight_g;
    const act = snapshot?.shipped_weight_g;
    if (exp && act != null) {
      const diff = act - exp;
      const pct = Math.round((Math.abs(diff) / exp) * 100);
      return {
        tag: "称重异常",
        severity: "danger",
        title: `揽收实测 ${act}g 比商品标准重 ${exp}g 偏轻 ${pct}%（差 ${Math.abs(diff)}g）`,
        detail: "包裹出库/揽收重量显著低于完整套装标准，支持买家关于少件或缺配件的陈述。",
      };
    }
    return {
      tag: "称重异常",
      severity: "danger",
      title: "物流揽收称重与商品标准重量偏差超出 15% 容差",
      detail: text,
    };
  }
  if (lower.startsWith("tracking") || text.includes("运单")) {
    const orderTracking = snapshot?.tracking;
    const match = text.match(/([A-Z]{2}\d{5,})/g) || [];
    const mismatched = match.find((m) => m !== orderTracking);
    return {
      tag: "运单不符",
      severity: "danger",
      title:
        mismatched && orderTracking
          ? `提交单据运单号 ${mismatched} 与订单实际运单 ${orderTracking} 不一致`
          : "举证材料中的运单号与本笔订单实际物流单号不符",
      detail: "跨单据运单不匹配，须重点核查举证归属或要求提交方补充本单对应凭证。",
    };
  }
  if (lower.startsWith("testimony") || text.includes("陈述")) {
    return {
      tag: "口径矛盾",
      severity: "warn",
      title: "买卖双方核心主张直接对立（买家称缺件/受损 vs 商家称出库完好）",
      detail: "口头陈述无法单独采信，需以物流称重、运单一致性及图片凭证为裁决主依据。",
    };
  }
  if (lower.startsWith("timeline") || text.includes("时间")) {
    return {
      tag: "时序异常",
      severity: "danger",
      title: "物流揽收、签收与买家报损时间线存在异常或倒置",
      detail: text,
    };
  }
  if (lower.startsWith("amount") || text.includes("实付") || text.includes("超")) {
    return {
      tag: "金额风险",
      severity: "danger",
      title: "诉求退款金额超过订单实付可退上限",
      detail: text,
    };
  }
  return {
    tag: "核验疑点",
    severity: "warn",
    title: text.replace(/^[a-z_]+\s*[·:]\s*/i, ""),
    detail: "请结合双边举证材料与平台适用规则综合裁决。",
  };
}

export function getEvidencePreviewUrl(caseId, evidenceRow, scope = "ADMIN_AUDIT") {
  if (!evidenceRow) return null;
  if (evidenceRow.parsed?.preview_data_url) {
    return evidenceRow.parsed.preview_data_url;
  }
  if (evidenceRow.item?.kind !== "image") return null;
  const eid = evidenceRow.item?.id || evidenceRow.id;
  if (!caseId || !eid) return null;
  return `/api/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(
    eid,
  )}/content?scope=${encodeURIComponent(scope)}`;
}

export function buildDualPartyNotices({
  caseData,
  decision = "APPROVE",
  amount = 0,
  comment = "",
}) {
  const snap = caseData?.snapshot || {};
  const title = snap.title || "涉案订单商品";
  const tracking = snap.tracking ? `（运单 ${snap.tracking}）` : "";
  const safeAmount = Math.max(
    0,
    Math.min(Number(amount || 0), calcRefundLimit(snap)),
  );
  const moneyStr = formatMoney(safeAmount);
  const reqStr = formatMoney(snap.requested_amount || 0);
  const weightNote =
    snap.expected_weight_g && snap.shipped_weight_g != null
      ? `包裹揽收称重（${snap.shipped_weight_g}g，商品标准重 ${snap.expected_weight_g}g）`
      : "物流轨迹与签收记录";
  const reasonSuffix = comment?.trim() ? `补充说明：${comment.trim()}。` : "";

  if (decision === "APPROVE" || decision === "MODIFY_AND_APPROVE") {
    if (safeAmount > 0) {
      return {
        buyerNotice: `【平台仲裁结果通知】您好，关于您反馈的「${title}」${tracking}售后争议，平台已综合核验您的开箱凭证与${weightNote}，裁决支持退还差价 ${moneyStr}。确认执行后款项将原路退回您的支付账户，预计 1–3 个工作日到账。${reasonSuffix}`,
        merchantNotice: `【平台判责执行通知】您好，关于订单「${title}」${tracking}升级仲裁一案，平台复核${weightNote}及双方提交凭证（含单据运单一致性核验），依据《平台履约争议处理规范》裁决支持买家部分退款 ${moneyStr}。请核查出库复核及面单对应流程；如对判责有异议，可在 48 小时内凭本单快递称重红章证明发起申诉。${reasonSuffix}`,
      };
    }
    return {
      buyerNotice: `【平台仲裁结果通知】您好，关于「${title}」${tracking}争议，平台核验物流及双方材料后暂不支持本次退款申请（裁决退款 ¥0.00）。${reasonSuffix}`,
      merchantNotice: `【平台判责执行通知】您好，关于「${title}」${tracking}争议，平台核验后已裁决维持订单原状，无需向买家退款。${reasonSuffix}`,
    };
  }

  if (decision === "REQUEST_MORE_EVIDENCE") {
    return {
      buyerNotice: `【平台补充举证通知】您好，为准确裁决「${title}」${tracking}争议，请您在 24 小时内补充清晰的开箱全貌照片或外箱面单特写，平台收到后将优先为您推进结案。${reasonSuffix}`,
      merchantNotice: `【平台补充举证通知】您好，针对「${title}」${tracking}争议，当前出库凭证存在运单号或称重核验疑点，请于 24 小时内补充对应运单 ${snap.tracking || "本单"} 的出库复核监控截图或快递揽收称重底单，逾期将依据现有客观材料裁决。${reasonSuffix}`,
    };
  }

  if (decision === "REJECT") {
    return {
      buyerNotice: `【平台仲裁结果通知】您好，关于「${title}」${tracking}（申请退款 ${reqStr}）一案，平台结合物流签收记录与现有凭证综合审核，暂不足以支持本次退款诉求，已予以驳回。若您有新的官方证明材料，可再次联系客服复核。${reasonSuffix}`,
      merchantNotice: `【平台判责结果通知】您好，关于「${title}」${tracking}争议，平台已审核双方举证并驳回买家的退款申请，本案已结案归档。${reasonSuffix}`,
    };
  }

  return {
    buyerNotice: `【平台升级专员处理通知】您好，关于「${title}」${tracking}争议，因案情涉及多项关键证据核验，已为您升级至高级仲裁专员跟进，预计 12 小时内与您同步进展。${reasonSuffix}`,
    merchantNotice: `【平台升级专员处理通知】您好，关于「${title}」${tracking}争议，已升级至平台高级仲裁专员进一步复核物流及出库单据，期间请保持联系方式畅通。${reasonSuffix}`,
  };
}

export function buildDemoEvidenceSvgDataUrl(kind) {
  const encode = (svg) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  if (kind === "buyer_unboxing") {
    return encode(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 480">
      <rect width="760" height="480" fill="#E7E2D8"/>
      <rect width="760" height="40" fill="#1F2429"/>
      <text x="18" y="25" fill="#F5F3EE" font-family="system-ui,sans-serif" font-size="14" font-weight="600">买家开箱实拍凭证 · 2026-12-22 10:42:18</text>
      <text x="560" y="25" fill="#FBBF24" font-family="monospace" font-size="14" font-weight="700">运单 SF52006177</text>
      <rect x="28" y="60" width="378" height="380" rx="14" fill="#FAF8F4" stroke="#C8C2B8" stroke-width="2"/>
      <rect x="44" y="76" width="346" height="36" rx="4" fill="#1E293B"/>
      <text x="58" y="99" fill="#F8FAFC" font-family="system-ui,sans-serif" font-size="14" font-weight="600">无线降噪耳机 Pro · 原装内托</text>
      <rect x="46" y="126" width="342" height="294" rx="10" fill="#EAE6DE" stroke="#D4CEC3" stroke-width="2"/>
      <rect x="68" y="148" width="128" height="100" rx="12" fill="#DCD6CB" stroke="#C5BEB2" stroke-width="2"/>
      <rect x="236" y="148" width="128" height="100" rx="12" fill="#DCD6CB" stroke="#C5BEB2" stroke-width="2"/>
      <circle cx="132" cy="196" r="24" fill="#26292E"/>
      <rect x="125" y="206" width="14" height="30" rx="5" fill="#26292E"/>
      <text x="78" y="168" fill="#166534" font-family="system-ui,sans-serif" font-size="12" font-weight="700">左耳 L 完好</text>
      <circle cx="300" cy="196" r="24" fill="#26292E"/>
      <rect x="293" y="206" width="14" height="30" rx="5" fill="#26292E"/>
      <text x="246" y="168" fill="#166534" font-family="system-ui,sans-serif" font-size="12" font-weight="700">右耳 R 完好</text>
      <rect x="82" y="274" width="268" height="118" rx="16" fill="#D5CFC4" stroke="#B91C1C" stroke-width="3" stroke-dasharray="8 5"/>
      <rect x="108" y="314" width="216" height="38" rx="6" fill="#FEF2F2" stroke="#DC2626" stroke-width="2"/>
      <text x="216" y="338" text-anchor="middle" fill="#B91C1C" font-family="system-ui,sans-serif" font-size="15" font-weight="700">充电盒槽位为空 · 缺件</text>
      <rect x="428" y="60" width="304" height="176" rx="14" fill="#F4F3F0" stroke="#B8B2A7" stroke-width="2"/>
      <text x="446" y="86" fill="#475569" font-family="system-ui,sans-serif" font-size="13" font-weight="600">电子秤整包复称读数</text>
      <rect x="446" y="98" width="268" height="80" rx="8" fill="#0F172A"/>
      <text x="580" y="152" text-anchor="middle" fill="#F87171" font-family="monospace" font-size="42" font-weight="700">310.0 g</text>
      <rect x="446" y="190" width="268" height="30" rx="6" fill="#FEF2F2" stroke="#FECACA"/>
      <text x="580" y="210" text-anchor="middle" fill="#B91C1C" font-family="system-ui,sans-serif" font-size="13" font-weight="600">标准套装重量 620g（偏差 -50%）</text>
      <rect x="428" y="258" width="304" height="182" rx="10" fill="#C5A880" stroke="#A68A62" stroke-width="2"/>
      <rect x="442" y="272" width="276" height="154" rx="4" fill="#FFFFFF" stroke="#CBD5E1"/>
      <rect x="442" y="272" width="276" height="32" fill="#111827"/>
      <text x="456" y="293" fill="#FFFFFF" font-family="system-ui,sans-serif" font-size="13" font-weight="600">顺丰速运 · 外箱面单实拍</text>
      <text x="456" y="324" fill="#64748B" font-family="system-ui,sans-serif" font-size="11">运单号（与订单一致）</text>
      <text x="456" y="352" fill="#0F172A" font-family="monospace" font-size="24" font-weight="700">SF52006177</text>
      <text x="638" y="350" fill="#B91C1C" font-family="monospace" font-size="13" font-weight="700">0.31 KG</text>
      <g fill="#1C1917">
        <rect x="456" y="370" width="4" height="42"/><rect x="464" y="370" width="2" height="42"/>
        <rect x="470" y="370" width="6" height="42"/><rect x="480" y="370" width="2" height="42"/>
        <rect x="488" y="370" width="4" height="42"/><rect x="498" y="370" width="6" height="42"/>
        <rect x="510" y="370" width="2" height="42"/><rect x="518" y="370" width="4" height="42"/>
        <rect x="528" y="370" width="6" height="42"/><rect x="540" y="370" width="2" height="42"/>
        <rect x="548" y="370" width="4" height="42"/><rect x="558" y="370" width="2" height="42"/>
        <rect x="566" y="370" width="6" height="42"/><rect x="578" y="370" width="4" height="42"/>
        <rect x="588" y="370" width="2" height="42"/><rect x="596" y="370" width="6" height="42"/>
        <rect x="608" y="370" width="4" height="42"/><rect x="618" y="370" width="2" height="42"/>
        <rect x="626" y="370" width="6" height="42"/><rect x="638" y="370" width="4" height="42"/>
        <rect x="648" y="370" width="2" height="42"/><rect x="656" y="370" width="6" height="42"/>
        <rect x="668" y="370" width="4" height="42"/><rect x="678" y="370" width="6" height="42"/>
      </g>
    </svg>`);
  }
  if (kind === "merchant_wms") {
    return encode(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 480">
      <rect width="760" height="480" fill="#D6D9DF"/>
      <rect x="34" y="22" width="684" height="426" rx="8" fill="#FDFDFB" stroke="#CBD5E1" stroke-width="2"/>
      <rect x="34" y="22" width="684" height="56" rx="6" fill="#1E293B"/>
      <text x="54" y="56" fill="#F8FAFC" font-family="system-ui,sans-serif" font-size="18" font-weight="700">商家 WMS 仓库出库装箱与质检复核单</text>
      <text x="610" y="56" fill="#93C5FD" font-family="monospace" font-size="15" font-weight="700">WH-SH-02</text>
      <rect x="54" y="96" width="644" height="100" fill="#F8FAFC" stroke="#CBD5E1"/>
      <line x1="376" y1="96" x2="376" y2="196" stroke="#CBD5E1"/>
      <line x1="54" y1="146" x2="698" y2="146" stroke="#CBD5E1"/>
      <text x="68" y="114" fill="#64748B" font-family="system-ui,sans-serif" font-size="11">对应运单号（注意核对一致性）</text>
      <rect x="68" y="120" width="168" height="22" rx="4" fill="#FEF3C7" stroke="#D97706"/>
      <text x="78" y="136" fill="#92400E" font-family="monospace" font-size="15" font-weight="700">SF52006178</text>
      <text x="392" y="114" fill="#64748B" font-family="system-ui,sans-serif" font-size="11">SKU 商品编码</text>
      <text x="392" y="136" fill="#0F172A" font-family="monospace" font-size="14" font-weight="600">ANC-EARBUDS-PRO-2026</text>
      <text x="68" y="164" fill="#64748B" font-family="system-ui,sans-serif" font-size="11">出库打包时间</text>
      <text x="68" y="185" fill="#0F172A" font-family="monospace" font-size="14">2026-12-20 07:35:11</text>
      <text x="392" y="164" fill="#64748B" font-family="system-ui,sans-serif" font-size="11">系统标准毛重（无快递实称图）</text>
      <text x="392" y="185" fill="#0F172A" font-family="system-ui,sans-serif" font-size="14">620 g（目录理论值）</text>
      <rect x="54" y="212" width="644" height="30" fill="#E2E8F0" stroke="#CBD5E1"/>
      <text x="68" y="232" fill="#334155" font-family="system-ui,sans-serif" font-size="13" font-weight="600">复核清单明细</text>
      <text x="430" y="232" fill="#334155" font-family="system-ui,sans-serif" font-size="13" font-weight="600">数量</text>
      <text x="540" y="232" fill="#334155" font-family="system-ui,sans-serif" font-size="13" font-weight="600">扫描状态</text>
      <rect x="54" y="242" width="644" height="34" fill="#FFFFFF" stroke="#E2E8F0"/>
      <text x="68" y="264" fill="#0F172A" font-family="system-ui,sans-serif" font-size="13">[✓] 无线降噪耳机本体（左+右）</text>
      <text x="430" y="264" fill="#334155" font-family="monospace" font-size="13">1 套</text>
      <text x="540" y="264" fill="#15803D" font-family="monospace" font-size="13" font-weight="700">SCAN OK</text>
      <rect x="54" y="276" width="644" height="34" fill="#FFFFFF" stroke="#E2E8F0"/>
      <text x="68" y="298" fill="#0F172A" font-family="system-ui,sans-serif" font-size="13">[✓] MagSafe 无线充电盒</text>
      <text x="430" y="298" fill="#334155" font-family="monospace" font-size="13">1 件</text>
      <text x="540" y="298" fill="#15803D" font-family="monospace" font-size="13" font-weight="700">SCAN OK</text>
      <rect x="54" y="310" width="644" height="34" fill="#FFFFFF" stroke="#E2E8F0"/>
      <text x="68" y="332" fill="#0F172A" font-family="system-ui,sans-serif" font-size="13">[✓] USB-C 数据线与替换耳塞</text>
      <text x="430" y="332" fill="#334155" font-family="monospace" font-size="13">1 套</text>
      <text x="540" y="332" fill="#15803D" font-family="monospace" font-size="13" font-weight="700">SCAN OK</text>
      <text x="54" y="368" fill="#475569" font-family="monospace" font-size="12">MANIFEST BARCODE: SF52006178</text>
      <g fill="#1C1917">
        <rect x="54" y="380" width="4" height="44"/><rect x="64" y="380" width="6" height="44"/>
        <rect x="76" y="380" width="2" height="44"/><rect x="84" y="380" width="4" height="44"/>
        <rect x="94" y="380" width="6" height="44"/><rect x="106" y="380" width="2" height="44"/>
        <rect x="116" y="380" width="4" height="44"/><rect x="128" y="380" width="6" height="44"/>
        <rect x="142" y="380" width="2" height="44"/><rect x="150" y="380" width="4" height="44"/>
        <rect x="162" y="380" width="6" height="44"/><rect x="176" y="380" width="2" height="44"/>
        <rect x="184" y="380" width="4" height="44"/><rect x="196" y="380" width="6" height="44"/>
        <rect x="210" y="380" width="4" height="44"/><rect x="222" y="380" width="2" height="44"/>
        <rect x="230" y="380" width="6" height="44"/><rect x="244" y="380" width="4" height="44"/>
        <rect x="256" y="380" width="2" height="44"/><rect x="266" y="380" width="6" height="44"/>
        <rect x="280" y="380" width="4" height="44"/><rect x="292" y="380" width="6" height="44"/>
      </g>
      <circle cx="600" cy="392" r="44" fill="none" stroke="#B91C1C" stroke-width="3"/>
      <circle cx="600" cy="392" r="38" fill="none" stroke="#DC2626" stroke-width="1"/>
      <text x="600" y="385" text-anchor="middle" fill="#B91C1C" font-family="system-ui,sans-serif" font-size="13" font-weight="700">出库质检通过</text>
      <text x="600" y="403" text-anchor="middle" fill="#B91C1C" font-family="monospace" font-size="11">WH-SH-02</text>
      <text x="600" y="418" text-anchor="middle" fill="#B91C1C" font-family="monospace" font-size="10">2026-12-20</text>
    </svg>`);
  }
  return encode(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 480">
    <rect width="760" height="480" fill="#ECE7DF"/>
    <rect width="760" height="40" fill="#1F2429"/>
    <text x="18" y="25" fill="#F5F3EE" font-family="system-ui,sans-serif" font-size="14" font-weight="600">生鲜开箱验货实拍 · 2026-12-23 19:45</text>
    <text x="560" y="25" fill="#FBBF24" font-family="monospace" font-size="14" font-weight="700">运单 JD88412093</text>
    <rect x="44" y="68" width="672" height="370" rx="14" fill="#FAF8F4" stroke="#C8C2B8" stroke-width="2"/>
    <text x="72" y="114" fill="#1E293B" font-family="system-ui,sans-serif" font-size="18" font-weight="700">智利车厘子 JJ 级 5 斤装 · 冰袋融化发霉实拍</text>
    <rect x="72" y="138" width="290" height="260" rx="12" fill="#FEF2F2" stroke="#FCA5A5" stroke-width="2"/>
    <text x="217" y="182" text-anchor="middle" fill="#991B1B" font-family="system-ui,sans-serif" font-size="15" font-weight="700">约 40% 果实软烂 / 表面白霉</text>
    <circle cx="148" cy="255" r="26" fill="#7F1D1D"/><circle cx="204" cy="270" r="24" fill="#991B1B"/>
    <circle cx="264" cy="248" r="26" fill="#7F1D1D"/><circle cx="176" cy="322" r="25" fill="#450A0A"/>
    <circle cx="242" cy="318" r="25" fill="#991B1B"/>
    <circle cx="196" cy="262" r="8" fill="#E5E7EB"/><circle cx="258" cy="244" r="9" fill="#E5E7EB"/>
    <circle cx="170" cy="316" r="10" fill="#E5E7EB"/>
    <rect x="394" y="138" width="290" height="260" rx="12" fill="#EFF6FF" stroke="#93C5FD" stroke-width="2"/>
    <text x="539" y="182" text-anchor="middle" fill="#1E40AF" font-family="system-ui,sans-serif" font-size="15" font-weight="700">冷链保温袋与冰袋状态</text>
    <rect x="434" y="214" width="210" height="96" rx="14" fill="#DBEAFE" stroke="#3B82F6" stroke-width="2"/>
    <text x="539" y="256" text-anchor="middle" fill="#1D4ED8" font-family="system-ui,sans-serif" font-size="16" font-weight="700">生物冰袋已完全化水</text>
    <text x="539" y="282" text-anchor="middle" fill="#1E40AF" font-family="monospace" font-size="13">箱内实测温度: 16.4°C</text>
    <text x="539" y="356" text-anchor="middle" fill="#B91C1C" font-family="system-ui,sans-serif" font-size="13" font-weight="600">冷链派送延迟 18 小时</text>
  </svg>`);
}
