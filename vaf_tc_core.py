"""VAF–TC Visualizer の本体。英語版・日本語版の両方の入口 (app.py / app_ja.py) から呼ばれる。

表示言語はサイドバー上部の「言語 / Language」で切り替える。URL に ?lang=ja / ?lang=en を
付けても指定できる。何も指定が無ければ入口ごとの既定言語で開く。
言語は利用者ごとの session_state に持ち、run() の局所変数として使うので、
同時に開いている別の利用者の言語とは混ざらない。
"""
import json

import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import numpy as np
import plotly.graph_objects as go

# Bump both on every release; they are shown under the title and in the footer.
APP_VERSION = "3.8"
APP_UPDATED = "2026-12-13"
LANGS = ("ja", "en")
LANG_NAMES = {"ja": "日本語", "en": "English"}

# Gene reference — Guidelines for GPV/PGPV Handling Procedures in Cancer Gene Panel Testing (2025 Edition)
# がん遺伝子パネル検査におけるGPV/PGPV対応手順に関する指針(2025版)準拠
# gene: (category, English message, Japanese message)
GENE_INFO = {
    # 🔴 Low VAF threshold (VAF >= 10%) — special handling / 低VAF閾値グループ
    "BRCA1":  ("low_threshold",
               "🔴 BRCA1 [GPV/PGPV Guidelines 2025]: **VAF ≥ 10%** threshold (lower than standard). Even low-VAF variants may be GPV. Expert panel review and confirmatory germline testing recommended. HBOC.",
               "🔴 BRCA1 [GPV/PGPV対応指針 2025版]：**VAF ≥ 10%** の低閾値（標準より低い）。低VAFでもGPVの可能性があります。エキスパートパネル検討と生殖細胞系列確認検査を推奨。HBOC。"),
    "BRCA2":  ("low_threshold",
               "🔴 BRCA2 [GPV/PGPV Guidelines 2025]: **VAF ≥ 10%** threshold (lower than standard). Even low-VAF variants may be GPV. Expert panel review and confirmatory germline testing recommended. HBOC.",
               "🔴 BRCA2 [GPV/PGPV対応指針 2025版]：**VAF ≥ 10%** の低閾値（標準より低い）。低VAFでもGPVの可能性があります。エキスパートパネル検討と生殖細胞系列確認検査を推奨。HBOC。"),
    # 🟠 Age-conditional (SNV VAF ≥ 30% / indel ≥ 20% AND onset < 30 y) / 年齢条件付きグループ
    "APC":    ("age_cond",
               "🟠 APC [GPV/PGPV Guidelines 2025]: PGPV disclosure if **SNV VAF ≥ 30% (indel ≥ 20%) AND colorectal polyposis onset < 30 y**. FAP. Phenotype evaluation required (Box_E).",
               "🟠 APC [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)かつ大腸ポリポーシス発症 < 30歳** で開示推奨。家族性大腸腺腫症(FAP)。Box_E：表現型評価が必要。"),
    "CDKN2A": ("age_cond",
               "🟠 CDKN2A [GPV/PGPV Guidelines 2025]: PGPV disclosure if **SNV VAF ≥ 30% (indel ≥ 20%) AND onset < 30 y**. Hereditary melanoma-pancreatic cancer syndrome.",
               "🟠 CDKN2A [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)かつ発症年齢 < 30歳** で開示推奨。遺伝性黒色腫・膵がん症候群。"),
    "PTEN":   ("age_cond",
               "🟠 PTEN [GPV/PGPV Guidelines 2025]: PGPV disclosure if **SNV VAF ≥ 30% (indel ≥ 20%) AND onset < 30 y**. Cowden syndrome. Phenotype evaluation required (Box_E).",
               "🟠 PTEN [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)かつ発症年齢 < 30歳** で開示推奨。Cowden症候群。Box_E：表現型評価が必要。"),
    "RB1":    ("age_cond",
               "🟠 RB1 [GPV/PGPV Guidelines 2025]: PGPV disclosure if **SNV VAF ≥ 30% (indel ≥ 20%) AND onset < 30 y**. Hereditary retinoblastoma. Phenotype evaluation required (Box_E).",
               "🟠 RB1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)かつ発症年齢 < 30歳** で開示推奨。遺伝性網膜芽細胞腫。Box_E：表現型評価が必要。"),
    "TP53":   ("age_cond",
               "🟠 TP53 [GPV/PGPV Guidelines 2025]: PGPV disclosure if **SNV VAF ≥ 30% (indel ≥ 20%) AND onset < 30 y**. Li-Fraumeni syndrome. Phenotype evaluation required (Box_E). Note: clonal hematopoiesis possible at high VAF.",
               "🟠 TP53 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)かつ発症年齢 < 30歳** で開示推奨。Li-Fraumeni症候群。Box_E：表現型評価が必要。注：高VAFではクローン性造血の可能性も考慮。"),
    # 🟡 Standard (SNV VAF ≥ 30% / indel ≥ 20%) — 24 genes / 標準グループ
    "ATM":    ("standard",
               "🟡 ATM [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC, ataxia-telangiectasia.",
               "🟡 ATM [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC・毛細血管拡張性運動失調症。"),
    "BAP1":   ("standard",
               "🟡 BAP1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. BAP1 tumor predisposition syndrome.",
               "🟡 BAP1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。BAP1腫瘍素因症候群。"),
    "BARD1":  ("standard",
               "🟡 BARD1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC.",
               "🟡 BARD1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC。"),
    "BRIP1":  ("standard",
               "🟡 BRIP1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC.",
               "🟡 BRIP1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC。"),
    "CHEK2":  ("standard",
               "🟡 CHEK2 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC.",
               "🟡 CHEK2 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC。"),
    "DICER1": ("standard",
               "🟡 DICER1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. DICER1 syndrome (pleuropulmonary blastoma, etc.).",
               "🟡 DICER1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。DICER1症候群(胸膜肺芽腫など)。"),
    "FH":     ("standard",
               "🟡 FH [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HLRCC (hereditary leiomyomatosis and renal cell cancer).",
               "🟡 FH [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HLRCC(遺伝性平滑筋腫症・腎細胞がん)。"),
    "FLCN":   ("standard",
               "🟡 FLCN [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Birt-Hogg-Dubé syndrome.",
               "🟡 FLCN [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。Birt-Hogg-Dubé症候群。"),
    "MLH1":   ("standard",
               "🟡 MLH1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Lynch syndrome.",
               "🟡 MLH1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。Lynch症候群。"),
    "MSH2":   ("standard",
               "🟡 MSH2 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Lynch syndrome.",
               "🟡 MSH2 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。Lynch症候群。"),
    "MSH6":   ("standard",
               "🟡 MSH6 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Lynch syndrome.",
               "🟡 MSH6 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。Lynch症候群。"),
    "MUTYH":  ("standard",
               "🟡 MUTYH [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**, **bi-allelic only**. MUTYH-associated polyposis.",
               "🟡 MUTYH [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)・両アレル病的バリアントのみ** で開示推奨。MUTYH関連ポリポーシス。"),
    "NF1":    ("standard",
               "🟡 NF1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Neurofibromatosis type 1. Phenotype evaluation required (Box_E).",
               "🟡 NF1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。神経線維腫症1型。Box_E：表現型評価が必要。"),
    "PALB2":  ("standard",
               "🟡 PALB2 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC.",
               "🟡 PALB2 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC。"),
    "PMS2":   ("standard",
               "🟡 PMS2 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Lynch syndrome.",
               "🟡 PMS2 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。Lynch症候群。"),
    "POLD1":  ("standard",
               "🟡 POLD1 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Hereditary colorectal cancer.",
               "🟡 POLD1 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。遺伝性大腸がん。"),
    "POLE":   ("standard",
               "🟡 POLE [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Hereditary colorectal cancer.",
               "🟡 POLE [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。遺伝性大腸がん。"),
    "RAD51C": ("standard",
               "🟡 RAD51C [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC.",
               "🟡 RAD51C [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC。"),
    "RAD51D": ("standard",
               "🟡 RAD51D [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. HBOC.",
               "🟡 RAD51D [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。HBOC。"),
    "RET":    ("standard",
               "🟡 RET [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. MEN2 (multiple endocrine neoplasia type 2).",
               "🟡 RET [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。多発性内分泌腫瘍症2型(MEN2)。"),
    "SDHA":   ("standard",
               "🟡 SDHA [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Hereditary paraganglioma-pheochromocytoma syndrome.",
               "🟡 SDHA [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。遺伝性パラガングリオーマ・褐色細胞腫症候群。"),
    "SDHB":   ("standard",
               "🟡 SDHB [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Hereditary paraganglioma-pheochromocytoma syndrome.",
               "🟡 SDHB [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。遺伝性パラガングリオーマ・褐色細胞腫症候群。"),
    "TSC2":   ("standard",
               "🟡 TSC2 [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. Tuberous sclerosis complex.",
               "🟡 TSC2 [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。結節性硬化症。"),
    "VHL":    ("standard",
               "🟡 VHL [GPV/PGPV Guidelines 2025]: Disclosure at **SNV VAF ≥ 30% (indel ≥ 20%)**. von Hippel-Lindau syndrome.",
               "🟡 VHL [GPV/PGPV対応指針 2025版]：**SNV VAF ≥ 30%(Indel ≥ 20%)** で開示推奨。フォン・ヒッペル・リンダウ症候群。"),
}

ERROR_MARGIN = 0.10


def get_compatible_models(tc_val, vaf_val):
    # Clamped defensively: with f in [0, 1] the (2 - f) denominators
    # below stay in [1, 2] and can never divide by zero.
    f = min(max(float(tc_val), 0.0), 100.0) / 100.0
    v = min(max(float(vaf_val), 0.0), 100.0) / 100.0
    checks = {
        "germline (cnLOH)":        (1 + f) / 2,
        "germline (LOH with Del)": 1 / (2 - f),
        "germline (Hetero)":       0.5,
        "somatic (LOH with Del)":  f / (2 - f),
        "somatic (Hetero)":        f / 2,
    }
    return [(name, val) for name, val in checks.items() if abs(val - v) <= ERROR_MARGIN]


def _initial_lang(default_lang):
    q = st.query_params.get("lang", "")
    return q if q in LANGS else default_lang


# Access counter — Supabase project "access-counters" (see supabase/access_counter.sql).
# Counted once per browser per day, like the UMIN npc.cgi counters: the browser remembers
# the last counted date in localStorage. The keep-alive bot opens the app with ?keepalive=1
# and is shown the total without being counted.
COUNTER_APP = "vaf-tc"
COUNTER_DATE_SLOT = "vafTcCounterDate"

_COUNTER_HTML = """
<style>html, body { margin: 0; padding: 0; }</style>
<div id="c" style="font-family:'Source Sans Pro','Source Sans 3',sans-serif;font-size:14px;
  color:rgba(49,51,63,0.6);line-height:24px;"></div>
<script>
(async () => {
  const CFG = __CFG__;
  const el = document.getElementById("c");
  const now = new Date();
  const today = now.getFullYear() + "-" + (now.getMonth() + 1) + "-" + now.getDate();
  let counted = false;
  try { counted = localStorage.getItem(CFG.dateSlot) === today; } catch (e) {}
  const doCount = !CFG.readOnly && !counted;
  // Mark first, so a quick rerun (e.g. a language switch) cannot count twice.
  if (doCount) { try { localStorage.setItem(CFG.dateSlot, today); } catch (e) {} }
  const fn = doCount ? "count_visit" : "total_visits";
  const body = doCount ? { p_app: CFG.app, p_lang: CFG.lang } : { p_app: CFG.app };
  const ctrl = new AbortController();
  setTimeout(() => ctrl.abort(), 5000);
  try {
    const r = await fetch(CFG.url + "/rest/v1/rpc/" + fn, {
      method: "POST",
      headers: { "apikey": CFG.key, "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const j = await r.json();
    if (!j || j.total == null) throw new Error("no total");
    const n = Number(j.total).toLocaleString("en-US");
    el.textContent = CFG.lang === "ja"
      ? "訪問数 " + n + "（" + j.since + " から）"
      : "Visits: " + n + " (since " + j.since + ")";
  } catch (e) {
    // The counter is decoration: on any failure show nothing, and let the next visit count.
    if (doCount) { try { localStorage.removeItem(CFG.dateSlot); } catch (e2) {} }
  }
})();
</script>
"""


def _counter_config():
    try:
        sb = st.secrets["supabase"]
        return str(sb["url"]).rstrip("/"), str(sb["publishable_key"])
    except Exception:
        return None


def render_access_counter(lang):
    cfg = _counter_config()
    if cfg is None:
        return
    url, key = cfg
    payload = {
        "url": url,
        "key": key,
        "app": COUNTER_APP,
        "lang": lang,
        "dateSlot": COUNTER_DATE_SLOT,
        "readOnly": st.query_params.get("keepalive") == "1",
    }
    # "</" is escaped so the JSON can never close the <script> element.
    cfg_js = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    components.html(_COUNTER_HTML.replace("__CFG__", cfg_js), height=30)


def run(default_lang="en"):
    # 1. Page Configuration
    st.set_page_config(page_title="VAF–TC Visualizer", layout="wide")

    # Language must be settled before any other text is drawn.
    if "lang" not in st.session_state:
        st.session_state["lang"] = _initial_lang(default_lang)
    st.sidebar.radio(
        "言語 / Language", LANGS, key="lang",
        format_func=LANG_NAMES.get, horizontal=True,
    )
    lang = st.session_state["lang"]
    if st.query_params.get("lang") != lang:
        st.query_params["lang"] = lang

    def tr(en, ja):
        return ja if lang == "ja" else en

    # 2. Title — the name used in Kashima M, et al. J Hum Genet (2026),
    #    doi:10.1038/s10038-026-01494-7
    st.title("🧬 VAF–TC Visualizer")
    st.caption(tr(f"ver {APP_VERSION} (updated {APP_UPDATED})", f"ver {APP_VERSION}（{APP_UPDATED} 更新）"))
    st.markdown(tr(
        "Interactive visual tool for germline/somatic variant differentiation in tumor-only sequencing.",
        "腫瘍単独シーケンシングにおける生殖細胞系列・体細胞変異の鑑別を支援するインタラクティブ可視化ツール。",
    ))
    st.caption(tr(
        "⚠️ This tool is intended as a supportive aid for genetic counseling. It does not replace confirmatory germline testing or established clinical guidelines.",
        "⚠️ 本ツールは遺伝カウンセリングの補助ツールです。確認的な生殖細胞系列検査や確立された臨床ガイドラインの代替とはなりません。",
    ))
    st.caption(tr(
        "⚠️ Gene Reference System is based on the **Guidelines for GPV/PGPV Handling Procedures in Cancer Gene Panel Testing (2025 Edition)** (MHLW Research Grant) — T-only PGPV disclosure recommended gene list.",
        "⚠️ 遺伝子リファレンスシステムは **厚生労働科学研究費補助金 がん遺伝子パネル検査におけるGPV/PGPV対応手順に関する指針(2025版)** のT-only検査PGPV開示推奨遺伝子リストに準拠しています。",
    ))

    # 3. Gene-specific message (GPV/PGPV Guidelines 2025)
    def get_gene_message(gene):
        key = gene.upper().strip()
        if key in GENE_INFO:
            category, msg_en, msg_ja = GENE_INFO[key]
            return category, tr(msg_en, msg_ja)
        return ("not_listed", tr(
            f"⬜ {gene}: Not on the 2025 T-only PGPV disclosure recommended gene list (MHLW GPV/PGPV Guidelines). Germline disclosure priority is lower per the guidelines. Consult clinical guidelines and family history for comprehensive assessment.",
            f"⬜ {gene}：GPV/PGPV対応手順指針(2025版)のT-only検査PGPV開示推奨遺伝子リストに含まれていません。本指針における生殖細胞系列開示の優先度は低く、体細胞変異の可能性が高いと考えられます。臨床ガイドラインと家族歴による総合的な評価が必要です。",
        ))

    # 4. Sidebar Input Parameters
    # Inputs carry explicit keys so their values survive a language switch
    # (the labels change, the keys do not).
    st.sidebar.header(tr("📋 Patient Data Input", "📋 患者データ入力"))
    st.sidebar.markdown(tr("👉 **Please enter Gene Name, TC, and VAF.**", "👉 **遺伝子名・TC・VAFを入力してください。**"))

    gene_name = st.sidebar.text_input(tr("Gene Name", "遺伝子名"), value="BRCA2", key="gene")
    tc_input = st.sidebar.slider(tr("Pathological Tumor Content (TC %)", "病理学的腫瘍含有率(TC %)"), 0, 100, 50, key="tc")
    vaf_input = st.sidebar.slider(tr("Variant Allele Fraction (VAF %)", "変異アレル頻度(VAF %)"), 0, 100, 50, key="vaf")

    st.sidebar.markdown("---")

    # Multi-variant Workflow (unified section)
    st.sidebar.subheader(tr("📊 Multi-variant Workflow", "📊 複数変異ワークフロー"))
    st.sidebar.caption(tr(
        "💡 Download the template, replace the sample genes with your own data, then upload.",
        "💡 テンプレートをダウンロードし、サンプル遺伝子を自分のデータに書き換えてから、アップロードしてください。",
    ))

    # Step 1: Download CSV Template
    template_df = pd.DataFrame({
        "Gene": [gene_name, "TP53", "MSH2"],
        "TC":   [tc_input,  tc_input, tc_input],
        "VAF":  [vaf_input, 0.0,      0.0]
    })
    csv_string = template_df.to_csv(index=False)
    st.sidebar.download_button(tr("📥 Download CSV Template", "📥 CSVテンプレートをダウンロード"),
                               csv_string.encode("utf-8"), "VAF_TC_Template.csv", "text/csv")

    # Step 2: Upload CSV
    st.sidebar.caption(tr("CSV format: Gene, TC, VAF", "CSV形式：Gene, TC, VAF"))
    uploaded_file = st.sidebar.file_uploader(tr("Upload CSV", "CSVをアップロード"), type=["csv"], key="csv")

    multi_df = None
    if uploaded_file is not None:
        try:
            uploaded_file.seek(0)
            multi_df = pd.read_csv(uploaded_file)
            required_cols = {"Gene", "TC", "VAF"}
            if not required_cols.issubset(multi_df.columns):
                st.sidebar.error(tr("CSV must have columns: Gene, TC, VAF", "CSVにはGene・TC・VAF列が必要です。"))
                multi_df = None
            else:
                # TC/VAF must be numeric percentages in 0-100. Anything else
                # (text, blanks, out-of-range values) is dropped here so the
                # theoretical formulas below never see an invalid tumor content.
                n_total = len(multi_df)
                multi_df["TC"] = pd.to_numeric(multi_df["TC"], errors="coerce")
                multi_df["VAF"] = pd.to_numeric(multi_df["VAF"], errors="coerce")
                valid = multi_df["TC"].between(0, 100) & multi_df["VAF"].between(0, 100)
                n_dropped = int((~valid).sum())
                multi_df = multi_df[valid].reset_index(drop=True)
                if n_dropped:
                    st.sidebar.warning(tr(
                        f"{n_dropped} of {n_total} row(s) skipped: TC and VAF must be "
                        f"numbers between 0 and 100.",
                        f"{n_total} 行中 {n_dropped} 行を除外しました："
                        f"TCとVAFは0〜100の数値で入力してください。",
                    ))
                if multi_df.empty:
                    st.sidebar.error(tr("No valid rows found in the CSV.", "CSVに有効な行がありません。"))
                    multi_df = None
                else:
                    st.sidebar.success(tr(f"{len(multi_df)} variants loaded.", f"{len(multi_df)} 件の変異を読み込みました。"))
        except Exception as e:
            st.sidebar.error(tr(f"Error reading CSV: {e}", f"CSV読み込みエラー：{e}"))
            multi_df = None

    st.sidebar.caption(tr(
        "⚠️ When a CSV is uploaded, the inputs above (Gene Name, TC, VAF) are disabled.",
        "⚠️ CSVをアップロードすると、上記の入力(遺伝子名・TC・VAF)は無効になります。",
    ))

    st.sidebar.markdown("---")

    # Theoretical Model Data Downloads (sidebar)
    st.sidebar.subheader(tr("📂 Theoretical Model Data", "📂 理論モデルデータ"))
    try:
        with open("VAF_TC_theoretical_model.csv", "rb") as f:
            st.sidebar.download_button(tr("📥 Download Theoretical Model (CSV)", "📥 理論モデルをダウンロード(CSV)"),
                                       f.read(), "VAF_TC_theoretical_model.csv", "text/csv")
    except FileNotFoundError:
        st.sidebar.caption(tr("VAF_TC_theoretical_model.csv not found.", "VAF_TC_theoretical_model.csv が見つかりません。"))
    try:
        with open("VAF-TC theoretical_model.xlsx", "rb") as f:
            st.sidebar.download_button(tr("📥 Download Theoretical Model (Excel)", "📥 理論モデルをダウンロード(Excel)"),
                                       f.read(), "VAF-TC_theoretical_model.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except FileNotFoundError:
        st.sidebar.caption(tr("VAF-TC theoretical_model.xlsx not found.", "VAF-TC theoretical_model.xlsx が見つかりません。"))

    # 5. Mathematical Foundation (diploid model) — 5 theoretical models
    x_range = np.linspace(0.01, 1.0, 100)
    y_germ_cnloh  = (1 + x_range) / 2         # germline (cnLOH)
    y_germ_del    = 1 / (2 - x_range)         # germline (LOH with Del)
    y_germ_hetero = np.full_like(x_range, 0.5) # germline (Hetero)
    y_som_del     = x_range / (2 - x_range)   # somatic (LOH with Del)
    y_som_hetero  = x_range / 2               # somatic (Hetero)

    # 6. Main Layout (Left 1 : Right 2)
    col_alerts, col_graph = st.columns([1, 2])

    # --- LEFT COLUMN: Clinical Interpretation & Alerts ---
    with col_alerts:
        st.info(tr(f"💡 **Analysis Mode:** {gene_name}", f"💡 **解析モード：** {gene_name}"))
        st.subheader(tr("📋 Interpretation & Alerts", "📋 解釈とアラート"))

        reverse_loh_en = ("reverse LOH (loss of the variant allele within tumor cells) "
                          "can make a germline variant appear at low VAF.")
        reverse_loh_ja = ("reverse LOH（腫瘍細胞内で変異アレルが失われる現象）により、"
                          "生殖細胞系列変異が低VAFとして現れることがあります。")

        def get_interpretation(compatible):
            names = [name for name, _ in compatible]
            if not names:
                return "warning", tr(
                    "VAF does not align with any standard model. Consider clonal heterogeneity, aneuploidy, or complex copy number changes.",
                    "VAFはいずれの標準モデルとも一致しません。クローン異質性・異数性・複雑なコピー数変化を考慮してください。",
                )
            germ_cnloh  = "germline (cnLOH)"        in names
            germ_del    = "germline (LOH with Del)" in names
            germ_hetero = "germline (Hetero)"       in names
            som_del     = "somatic (LOH with Del)"  in names
            som_hetero  = "somatic (Hetero)"        in names

            has_germ = germ_cnloh or germ_del or germ_hetero
            has_som  = som_del or som_hetero

            # Ambiguous: both germline and somatic compatible
            if has_germ and has_som:
                return "error", tr(
                    "VAF is compatible with **both germline and somatic** models at this TC. VAF alone **cannot determine the origin**. **Pair-normal germline testing is essential.**",
                    "VAFは **生殖細胞系列・体細胞の両方** のモデルに適合します。このTCではVAFのみで起源を判別できません。**ペア正常検体による生殖細胞系列検査が必須です。**",
                )
            # Pure germline — single model
            if germ_cnloh and not germ_del and not germ_hetero:
                return "success", tr(
                    "Pattern is consistent with a **germline variant that has undergone copy-neutral LOH (UPD)**. Biallelic inactivation via germline + cnLOH.",
                    "**コピー数中立LOH(UPD)を伴う生殖細胞系列変異** のパターンと一致します。生殖細胞系列 + cnLOHによるバイアレリック不活化。",
                )
            if germ_del and not germ_cnloh and not germ_hetero:
                return "success", tr(
                    "Pattern is consistent with a **germline variant with LOH by deletion**. Biallelic inactivation via germline + deletion.",
                    "**欠失によるLOHを伴う生殖細胞系列変異** のパターンと一致します。生殖細胞系列 + 欠失によるバイアレリック不活化。",
                )
            if germ_hetero and not germ_cnloh and not germ_del:
                return "success", tr(
                    "Pattern is consistent with a **heterozygous germline variant without LOH**. Only one allele is affected.",
                    "**LOHを伴わないヘテロ接合性生殖細胞系列変異** のパターンと一致します。1つのアレルのみが影響を受けています。",
                )
            # Multiple germline models
            if has_germ:
                return "info", tr(
                    "Multiple germline models are compatible. Germline origin is likely, but the LOH mechanism cannot be determined from VAF alone.",
                    "複数の生殖細胞系列モデルが該当します。生殖細胞系列起源の可能性が高いですが、LOH機構はVAFのみでは判別できません。",
                )
            # Pure somatic — single model
            if som_del and not som_hetero:
                return "info", tr(
                    "Pattern is consistent with a **somatic variant with LOH by deletion**. Germline origin is less likely at this TC, but **cannot be excluded**: " + reverse_loh_en,
                    "**欠失によるLOHを伴う体細胞変異** のパターンと一致します。このTCでは生殖細胞系列の可能性は低いものの、**除外はできません**。" + reverse_loh_ja,
                )
            if som_hetero and not som_del:
                return "info", tr(
                    "Pattern is consistent with a **somatic heterozygous variant (without LOH)**. Germline origin is less likely at this TC, but **cannot be excluded**: " + reverse_loh_en,
                    "**LOHを伴わないヘテロ接合性体細胞変異** のパターンと一致します。このTCでは生殖細胞系列の可能性は低いものの、**除外はできません**。" + reverse_loh_ja,
                )
            # Multiple somatic models
            if has_som:
                return "info", tr(
                    "Multiple somatic models are compatible. Somatic origin is more likely at this TC, but germline origin **cannot be excluded**: " + reverse_loh_en,
                    "複数の体細胞モデルが該当します。このTCでは体細胞起源の可能性が高いですが、**生殖細胞系列を除外はできません**。" + reverse_loh_ja,
                )
            return "info", tr(
                "Clinical correlation and pair-normal testing are recommended.",
                "臨床的文脈との照合とペア正常検査を推奨します。",
            )

        def show_variant_interpretation(g, t, v):
            compatible = get_compatible_models(t, v)
            st.markdown(tr(f"**{g}** (TC {t:.0f}%, VAF {v:.0f}%)", f"**{g}**(TC {t:.0f}%、VAF {v:.0f}%)"))
            if compatible:
                for name, val in compatible:
                    st.markdown(tr(f"- **{name}** — theoretical VAF {val*100:.1f}%", f"- **{name}** ― 理論VAF {val*100:.1f}%"))
            level, msg = get_interpretation(compatible)
            if level == "success":
                st.success(f"➡️ {msg}")
            elif level == "error":
                st.error(f"➡️ {msg}")
            elif level == "warning":
                st.warning(f"➡️ {msg}")
            else:
                st.info(f"➡️ {msg}")
            # TC-based alerts
            if t <= 20:
                st.warning(tr(
                    "⚠️ **Low TC (≤ 20%):** At low tumor content, theoretical lines are compressed into a narrow VAF range and model matching is less reliable. Subclonal variants, admixture with normal tissue, or technical noise may dominate.",
                    "⚠️ **低TC(≤ 20%)：** 低TCでは理論線が狭いVAF範囲に圧縮され、モデルマッチングの信頼性が低下します。サブクローン変異・正常組織の混入・技術的ノイズが支配的になる可能性があります。",
                ))
            if t >= 60:
                st.warning(tr(
                    "⚠️ **High TC (≥ 60%): High VAF does not exclude a somatic origin.** "
                    "At high tumor content, germline and somatic LOH lines converge, and "
                    "variants with somatic LOH can reach VAF values typical of germline variants.",
                    "⚠️ **高TC(≥ 60%)：高VAFであっても体細胞起源は否定できません。** "
                    "高TCでは生殖細胞系列と体細胞のLOH線が収束するため、体細胞変異でも"
                    "LOHを伴えば生殖細胞系列変異に典型的なVAF値に達しうるためです。",
                ))

            # TC-band alerts — evaluated per variant so they stay correct for
            # every row of an uploaded CSV, not just the sidebar sliders.
            # Thresholds (≤20% / ≥60%) follow the published description of this
            # software in J Hum Genet (2026). The TC ≥90% alert below is an
            # addition not described in the paper.
            f = min(max(float(t), 0.0), 100.0) / 100.0
            som_del_vaf = f / (2 - f) * 100
            germ_del_vaf = 1 / (2 - f) * 100
            if t >= 60 and v >= som_del_vaf:
                st.error(tr(
                    f"🔴 **LOH Convergence Alert:** At TC {t:.0f}% and VAF {v:.0f}%, "
                    f"the variant falls at or above the somatic (LOH with Del) line "
                    f"({som_del_vaf:.1f}%). In this region, germline (LOH with Del) = "
                    f"{germ_del_vaf:.1f}% and somatic (LOH with Del) = {som_del_vaf:.1f}% "
                    f"overlap — origin cannot be determined by VAF alone. "
                    f"Germline confirmation is essential.",
                    f"🔴 **LOH収束アラート：** TC {t:.0f}%、VAF {v:.0f}%では、"
                    f"変異が somatic (LOH with Del) ライン({som_del_vaf:.1f}%)以上に位置します。"
                    f"この領域では germline (LOH with Del) = {germ_del_vaf:.1f}% と "
                    f"somatic (LOH with Del) = {som_del_vaf:.1f}% が重なり、"
                    f"VAFのみでは起源を判別できません。生殖細胞系列確認検査が必須です。",
                ))
            if t >= 90:
                st.warning(tr(
                    f"⚠️ **Extreme Tumor Purity:** At TC {t:.0f}%, all theoretical "
                    f"models compress into a narrow VAF range. Variants may still be "
                    f"of somatic origin even at high VAF. "
                    f"Family history review and germline testing are essential.",
                    f"⚠️ **極高腫瘍純度：** TC {t:.0f}%では、すべての理論モデルが"
                    f"狭いVAF範囲に圧縮されます。高VAFでも体細胞起源の可能性があります。"
                    f"家族歴の確認と生殖細胞系列検査が必須です。",
                ))

            # Gene-specific message (GPV/PGPV Guidelines 2025)
            _, gene_msg = get_gene_message(g)
            st.info(gene_msg)
            st.caption(tr(
                "💡 Note: VAF–TC interpretation is based on mathematical models only. Gene-specific germline likelihood is provided separately per the GPV/PGPV Guidelines (2025 Edition).",
                "💡 注：この解釈はVAF-TCの数理モデルのみに基づいています。遺伝子別の生殖細胞系列確率はGPV/PGPV対応手順指針(2025版)に準拠して別途提示しています。",
            ))

        if multi_df is not None:
            for _, row in multi_df.iterrows():
                show_variant_interpretation(str(row["Gene"]), float(row["TC"]), float(row["VAF"]))
                st.divider()
        else:
            show_variant_interpretation(gene_name, tc_input, vaf_input)

        st.divider()

        # Multi-variant table display
        if multi_df is not None:
            st.subheader(tr("📋 Uploaded Variants", "📋 アップロードされた変異"))
            st.dataframe(multi_df, use_container_width=True)
            st.divider()

        # Important Note — Mathematical model assumptions and limitations
        st.subheader(tr("⚠️ Important Note", "⚠️ 重要な注意事項"))
        st.markdown(tr("""
**The five theoretical VAF-TC curves are derived from *Knudson's two-hit hypothesis* under a strict diploid model.**

1. **Diploid assumption (Knudson's two-hit model)**: Each theoretical line represents a specific biallelic inactivation scenario assuming a diploid (2-copy) baseline. The five models are idealized mathematical references, not an exhaustive catalog of all possible mechanisms.

2. **Aneuploidy is not accounted for**: Real tumors frequently exhibit aneuploidy, whole-chromosome gains/losses, and subclonal heterogeneity. In such cases, observed VAF may deviate substantially from the theoretical lines, and the model matching must be interpreted with caution.

3. **Tumor content estimation carries ±10–20% error**: Pathological TC estimation is subject to **±10–20% variability** due to histological heterogeneity, sampling region, and inter-observer agreement. This tool applies a ±10% matching margin, but clinical interpretation should consider the full uncertainty range.

4. **Not a diagnostic tool**: This is a visual aid for genetic counseling. Confirmatory germline testing remains the standard for any clinical decision.
""", """
**本ツールで可視化される5つの理論的VAF-TC曲線は、二倍体モデルにおける *Knudsonの二段階発癌説* から導出されています。**

1. **二倍体仮定(Knudsonの二段階発癌説)**：各理論線は、二倍体(2コピー)をベースラインとした特定のバイアレリック不活化シナリオを表しています。5つのモデルは理想化された数学的リファレンスであり、すべての可能な機構を網羅するものではありません。

2. **異数性は考慮されない**：実腫瘍ではしばしば異数性、染色体全体のゲイン/ロス、サブクローン異質性を示します。これらの場合、観測されるVAFは理論線から大きく乖離する可能性があり、モデルマッチングは慎重に解釈する必要があります。

3. **TC推定には ±10〜20% の誤差がある**：病理学的腫瘍含有率推定は、組織学的異質性・サンプリング部位・観察者間一致度により、通常 **±10〜20% の変動** を伴います。本ツールのモデルマッチングには ±10% マージンを適用していますが、臨床解釈では全体の不確実性を考慮する必要があります。

4. **診断ツールではありません**：本ツールは遺伝カウンセリングの視覚的補助ツールです。臨床判断には確認的な生殖細胞系列検査が標準です。
"""))

    # --- RIGHT COLUMN: Visualization ---
    with col_graph:
        st.subheader(tr("📈 VAF-TC Projection", "📈 VAF-TC 投影グラフ"))
        fig = go.Figure()

        fig.add_trace(go.Scatter(x=x_range*100, y=y_germ_cnloh*100,  name="germline (cnLOH)",        line=dict(color='#d4af37', width=2)))
        fig.add_trace(go.Scatter(x=x_range*100, y=y_germ_del*100,    name="germline (LOH with Del)", line=dict(color='#e41a1c', width=2)))
        fig.add_trace(go.Scatter(x=x_range*100, y=y_germ_hetero*100, name="germline (Hetero)",       line=dict(color='#a65628', width=2)))
        fig.add_trace(go.Scatter(x=x_range*100, y=y_som_del*100,     name="somatic (LOH with Del)",  line=dict(color='#377eb8', dash='dot')))
        fig.add_trace(go.Scatter(x=x_range*100, y=y_som_hetero*100,  name="somatic (Hetero)",        line=dict(color='#4daf4a', dash='dash')))

        if multi_df is not None:
            colors = ['#e41a1c','#377eb8','#4daf4a','#984ea3','#ff7f00',
                      '#a65628','#f781bf','#999999','#66c2a5','#fc8d62']
            for i, row in multi_df.iterrows():
                fig.add_trace(go.Scatter(
                    x=[row["TC"]], y=[row["VAF"]],
                    mode='markers+text',
                    name=str(row["Gene"]),
                    text=[f"{row['Gene']}<br>TC:{row['TC']}%<br>VAF:{row['VAF']}%"],
                    textposition="top right",
                    marker=dict(color=colors[i % len(colors)], size=14, symbol='circle'),
                    showlegend=True
                ))
        else:
            fig.add_trace(go.Scatter(
                x=[tc_input], y=[vaf_input],
                mode='markers+text',
                name=tr(f"Current: {gene_name}", f"現在：{gene_name}"),
                text=[f"{gene_name}<br>TC:{tc_input}%<br>VAF:{vaf_input}%"],
                textposition="top right",
                marker=dict(color='black', size=14, symbol='circle')
            ))

        # Shaded bands and area labels reproduce Fig. 1 of the published paper.
        fig.add_vrect(x0=0, x1=20, fillcolor="gray", opacity=0.1, layer="below", line_width=0,
                      annotation_text=tr("Low Confidence Zone", "低信頼ゾーン"), annotation_position="top left")
        fig.add_vrect(x0=60, x1=100, fillcolor="#f2d492", opacity=0.25, layer="below", line_width=0)

        # "Germline (LOH with gain)" is the region above the germline (cnLOH) line;
        # "Subclone" is the region below the somatic (Hetero) line.
        fig.add_annotation(x=40, y=90, text="Germline (LOH with gain)", showarrow=False,
                           font=dict(size=13, color="#444"))
        fig.add_annotation(x=78, y=10, text="Subclone", showarrow=False,
                           font=dict(size=13, color="#444"))

        fig.update_layout(
            xaxis_title=tr("Pathological Tumor Content (%)", "病理学的腫瘍含有率(%)"),
            yaxis_title=tr("Variant Allele Fraction (%)", "変異アレル頻度(%)"),
            yaxis=dict(range=[0, 105]), xaxis=dict(range=[0, 105]),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            template="simple_white", height=600
        )
        st.plotly_chart(fig, use_container_width=True)
        st.caption(tr(
            "⬜ TC ≤ 20%: Low confidence in classification　"
            "🟨 TC ≥ 60%: High VAF does not exclude a somatic origin.",
            "⬜ TC ≤ 20%：分類の信頼性が低い領域　"
            "🟨 TC ≥ 60%：高VAFであっても体細胞起源は否定できない領域",
        ))

        # Gene Reference Table (GPV/PGPV Guidelines 2025)
        st.subheader(tr("📖 Gene Reference (GPV/PGPV Guidelines 2025)", "📖 遺伝子リファレンス(GPV/PGPV対応指針 2025版)"))
        st.markdown(tr("**🔴 Low VAF threshold (VAF ≥ 10%):**", "**🔴 低VAF閾値(VAF ≥ 10%)：**"))
        st.caption("BRCA1, BRCA2")
        st.markdown(tr("**🟠 Age-conditional (onset < 30 y):**", "**🟠 年齢条件付き(発症年齢 < 30歳)：**"))
        st.caption(tr("APC (colorectal polyposis), CDKN2A, PTEN, RB1, TP53", "APC(大腸ポリポーシス), CDKN2A, PTEN, RB1, TP53"))
        st.markdown(tr("**🟡 Standard (SNV VAF ≥ 30%, indel ≥ 20%):**", "**🟡 標準(SNV VAF ≥ 30%, Indel ≥ 20%)：**"))
        st.caption("ATM, BAP1, BARD1, BRIP1, CHEK2, DICER1, FH, FLCN, MLH1, MSH2, MSH6, MUTYH(bi), NF1, PALB2, PMS2, POLD1, POLE, RAD51C, RAD51D, RET, SDHA, SDHB, TSC2, VHL")
        st.caption(tr("⬜ Genes not listed: not on the 2025 T-only PGPV list.", "⬜ リスト外の遺伝子：2025年版のT-only PGPVリストに含まれません。"))
        st.caption(tr(
            "Reference: MHLW Research Grant — Guidelines for GPV/PGPV Handling Procedures in Cancer Gene Panel Testing (2025 Edition)",
            "出典：厚生労働科学研究費補助金 がん遺伝子パネル検査におけるGPV/PGPV対応手順に関する指針(2025版)",
        ))

    # 7. Footer
    st.divider()
    st.caption(f"VAF–TC Visualizer | Clinical Genetics Suite | ver {APP_VERSION} ({APP_UPDATED}) ✅")
    render_access_counter(lang)
