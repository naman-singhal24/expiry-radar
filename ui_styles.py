"""Accessible styling, ARIA-compliant HTML components, and bilingual UI copy for ExpiryRadar."""

from __future__ import annotations

from html import escape

UI_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "nav_home": "Dashboard",
        "nav_count": "Shelf Check",
        "nav_add": "Add Stock",
        "nav_tips": "Proof & Tips",
        "smart_advice": "Smart Advice",
        "cash_at_risk": "Cash at Risk",
        "loss_avoided": "Loss Avoided",
        "action_plan": "Today's Action Plan",
        "action_sub": "Top 3 items to save before expiry. Tap done after handling.",
        "shelf_title": "Weekly Shelf Check",
        "shelf_sub": "Count your shelf once a week instead of logging every sale. We calculate your selling speed automatically.",
        "add_title": "Add New Stock",
        "add_sub": "Import a full wholesale bill at once, scan a strip photo, or enter stock manually.",
        "tips_title": "Buy Smarter & Proof",
        "tips_sub": "Seasonal alerts, reorder cuts to prevent overbuying, and our 6-month simulation.",
    },
    "hi": {
        "nav_home": "डैशबोर्ड",
        "nav_count": "स्टॉक गिनती",
        "nav_add": "नया स्टॉक",
        "nav_tips": "सुझाव और प्रूफ",
        "smart_advice": "मुख्य सलाह",
        "cash_at_risk": "खतरे में पैसा",
        "loss_avoided": "इस महीने बचत",
        "action_plan": "आज के ज़रूरी काम",
        "action_sub": "एक्सपायरी से पहले बचाने के लिए 3 मुख्य दवाइयाँ। पूरा होने पर Done दबाएँ।",
        "shelf_title": "साप्ताहिक स्टॉक गिनती",
        "shelf_sub": "हर बिक्री लिखने की ज़रूरत नहीं — हफ़्ते में एक बार शेल्फ की गिनती दर्ज करें।",
        "add_title": "नया स्टॉक जोड़ें",
        "add_sub": "होलसेल बिल से एक साथ कई दवाइयाँ जोड़ें, स्ट्रिप स्कैन करें या मैन्युअल लिखें।",
        "tips_title": "समझदारी से खरीद और प्रूफ",
        "tips_sub": "मौसमी चेतावनी, ज़्यादा ऑर्डर रोकने के सुझाव और 6 महीने का बैकटेस्ट।",
    },
}


def build_theme_css(large_text: bool = False) -> str:
    """Return high-contrast WCAG AA+ dark-mode CSS with explicit keyboard focus rings."""
    base_scale = "1.08rem" if large_text else "0.95rem"
    meta_size = "0.94rem" if large_text else "0.84rem"
    h1_size = "2.25rem" if large_text else "2.05rem"

    return f"""
    <style>
    .stApp {{
        background-color: #0B0C0F !important;
        color: #F3F4F6 !important;
        font-size: {base_scale};
    }}
    .block-container {{
        max-width: 1160px !important;
        padding-top: 1.2rem !important;
        padding-bottom: 3rem !important;
        padding-left: 1.6rem !important;
        padding-right: 1.6rem !important;
    }}
    /* Keep Streamlit header landmark accessible but visually subtle */
    header[data-testid="stHeader"] {{
        background: transparent !important;
    }}
    #MainMenu, footer {{ visibility: hidden; height: 0; }}

    /* Screen-reader only helper class */
    .sr-only {{
        position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
        overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
    }}

    /* Skip-to-content link for keyboard & screen-reader users */
    .skip-link {{
        position: absolute; left: -9999px; top: 8px;
        background: #F9FAFB; color: #0B0C0F; font-weight: 700;
        padding: 10px 16px; border-radius: 10px; z-index: 9999;
        text-decoration: none;
    }}
    .skip-link:focus {{
        left: 16px;
        outline: 3px solid #60A5FA;
    }}

    /* Explicit keyboard focus-visible indicators across all controls */
    button:focus-visible, a:focus-visible, input:focus-visible,
    textarea:focus-visible, select:focus-visible, summary:focus-visible,
    [tabindex]:focus-visible {{
        outline: 3px solid #60A5FA !important;
        outline-offset: 2px !important;
    }}

    /* High-contrast dark surface for all Streamlit form controls */
    textarea, input, [data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input {{
        background-color: #1B1E26 !important;
        color: #F9FAFB !important;
        -webkit-text-fill-color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.22) !important;
        border-radius: 12px !important;
        min-height: 44px !important;
        font-size: {base_scale} !important;
    }}
    [data-baseweb="select"] > div {{
        background-color: #1B1E26 !important;
        color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.22) !important;
        border-radius: 12px !important;
        min-height: 44px !important;
    }}
    [data-baseweb="select"] span, [data-baseweb="select"] input {{
        color: #F9FAFB !important;
        -webkit-text-fill-color: #F9FAFB !important;
    }}
    [data-testid="stExpander"] {{
        background-color: #151820 !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 16px !important;
    }}
    [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p {{
        color: #F9FAFB !important;
        font-weight: 600 !important;
        min-height: 44px !important;
    }}

    /* Main dark floating shell */
    .st-key-app_shell {{
        background: #12141A;
        border-radius: 30px;
        padding: 24px 26px 26px 26px;
        box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
        border: 1px solid rgba(255, 255, 255, 0.10);
    }}

    /* Top Nav Pill Bar */
    .brand-title {{
        font-size: 1.12rem; font-weight: 700; color: #F9FAFB;
        display: flex; align-items: center; gap: 8px; padding-top: 6px;
    }}
    .st-key-nav_pills {{
        background: #1A1D24;
        padding: 5px;
        border-radius: 999px;
        border: 1px solid rgba(255, 255, 255, 0.12);
        gap: 4px !important;
    }}
    .st-key-nav_pills button {{
        border-radius: 999px !important;
        border: none !important;
        font-size: 0.88rem !important;
        font-weight: 600 !important;
        padding: 8px 14px !important;
        min-height: 44px !important;
        box-shadow: none !important;
    }}
    .st-key-pill_idle_home button,
    .st-key-pill_idle_count button,
    .st-key-pill_idle_add button,
    .st-key-pill_idle_tips button {{
        background: transparent !important;
        color: #D1D5DB !important;
    }}
    .st-key-pill_idle_home button:hover,
    .st-key-pill_idle_count button:hover,
    .st-key-pill_idle_add button:hover,
    .st-key-pill_idle_tips button:hover {{
        background: #252932 !important;
        color: #FFFFFF !important;
    }}
    .st-key-pill_active button {{
        background: #F9FAFB !important;
        color: #0B0C0F !important;
    }}

    .status-chip {{
        display: inline-block;
        background: #1A1D24;
        border: 1px solid rgba(255, 255, 255, 0.14);
        color: #E5E7EB;
        font-size: 0.84rem;
        font-weight: 600;
        padding: 8px 14px;
        border-radius: 999px;
        float: right;
        margin-top: 2px;
    }}

    /* Headings & copy with WCAG AA+ contrast */
    .hero-h1 {{
        font-size: {h1_size}; font-weight: 600; color: #F9FAFB;
        letter-spacing: -0.025em; margin: 14px 0 6px 0; line-height: 1.2;
    }}
    .hero-p {{
        font-size: {base_scale}; color: #D1D5DB; margin-bottom: 20px; line-height: 1.5;
    }}
    .hero-p strong {{ color: #FFFFFF; }}

    /* Bento Cards */
    .bento-card {{
        background: #181B22;
        border-radius: 22px;
        padding: 20px 20px 18px 20px;
        border: 1px solid rgba(255, 255, 255, 0.12);
        min-height: 176px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }}
    .bento-gradient {{
        background: radial-gradient(circle at 85% 20%, rgba(224, 122, 95, 0.30), transparent 55%),
                    radial-gradient(circle at 18% 85%, rgba(96, 165, 250, 0.25), transparent 60%),
                    linear-gradient(135deg, #1E2430 0%, #232127 52%, #28201D 100%);
        border: 1px solid rgba(255, 255, 255, 0.18);
        color: #F9FAFB;
    }}
    .bento-top {{ display: flex; justify-content: space-between; align-items: center; }}
    .bento-icon {{
        width: 34px; height: 34px; border-radius: 999px;
        background: rgba(255, 255, 255, 0.12);
        border: 1px solid rgba(255, 255, 255, 0.16);
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.95rem; color: #F9FAFB;
    }}
    .bento-arrow-dark {{
        width: 32px; height: 32px; border-radius: 999px;
        background: rgba(255, 255, 255, 0.14); color: #F9FAFB;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.85rem; font-weight: 700;
    }}
    .bento-arrow-light {{
        width: 32px; height: 32px; border-radius: 999px;
        background: #F9FAFB; color: #0B0C0F;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.85rem; font-weight: 700;
    }}
    .bento-title {{ font-size: 1.0rem; font-weight: 600; color: #F9FAFB; margin: 12px 0 0 0; }}
    .bento-sub {{ font-size: {meta_size}; color: #D1D5DB; margin-top: 4px; line-height: 1.45; }}
    .bento-bottom {{ display: flex; justify-content: space-between; align-items: flex-end; margin-top: 14px; }}
    .bento-num {{ font-size: 2.05rem; font-weight: 600; color: #F9FAFB; letter-spacing: -0.03em; line-height: 1; }}
    .bento-unit {{ font-size: {meta_size}; color: #D1D5DB; font-weight: 500; margin-left: 4px; }}

    /* Action Plan Dock */
    .st-key-dark_dock {{
        background: #0D0F14;
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 26px;
        padding: 22px 22px 20px 22px;
        margin-top: 16px;
    }}
    .dock-header {{ font-size: 1.25rem; font-weight: 600; color: #F9FAFB; margin: 0 0 4px 0; }}
    .dock-sub {{ font-size: {meta_size}; color: #D1D5DB; margin-bottom: 16px; }}

    .glass-card {{
        border-radius: 20px;
        padding: 18px 16px 14px 16px;
        border: 1px solid rgba(255, 255, 255, 0.14);
        min-height: 166px;
        display: flex; flex-direction: column; justify-content: space-between;
        margin-bottom: 10px;
    }}
    .glass-red {{
        background: radial-gradient(circle at 85% 85%, rgba(224, 122, 95, 0.28), transparent 65%), #171A21;
    }}
    .glass-yellow {{
        background: radial-gradient(circle at 85% 85%, rgba(251, 191, 36, 0.22), transparent 65%), #171A21;
    }}
    .glass-green {{
        background: radial-gradient(circle at 85% 85%, rgba(74, 222, 128, 0.20), transparent 65%), #171A21;
    }}
    .glass-expired {{
        background: radial-gradient(circle at 85% 85%, rgba(148, 163, 184, 0.22), transparent 65%), #171A21;
    }}
    .glass-tag {{
        font-size: 0.80rem; font-weight: 600; color: #F3F4F6;
        background: rgba(255, 255, 255, 0.12); padding: 4px 10px; border-radius: 999px;
        display: inline-block;
    }}
    .glass-med {{ font-size: 1.05rem; font-weight: 600; color: #F9FAFB; margin: 10px 0 0 0; }}
    .glass-hint {{ font-size: {meta_size}; color: #E5E7EB; margin-top: 4px; line-height: 1.4; }}
    .glass-val {{ font-size: 1.55rem; font-weight: 600; color: #F9FAFB; margin-top: 10px; letter-spacing: -0.02em; }}
    .glass-bar {{
        width: 100%; height: 6px; background: rgba(255, 255, 255, 0.16);
        border-radius: 999px; margin-top: 8px; overflow: hidden;
    }}
    .glass-fill {{ height: 100%; border-radius: 999px; }}

    .st-key-dark_dock button, .st-key-dark_dock a[data-testid="stLinkButton"] {{
        background: #222631 !important;
        color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.18) !important;
        border-radius: 12px !important;
        font-size: 0.88rem !important;
        font-weight: 600 !important;
        min-height: 44px !important;
    }}
    .st-key-dark_dock button:hover, .st-key-dark_dock a[data-testid="stLinkButton"]:hover {{
        background: #2C3140 !important;
        border-color: rgba(255, 255, 255, 0.30) !important;
    }}

    .st-key-subpage_card {{
        background: #181B22;
        border-radius: 22px;
        padding: 22px;
        border: 1px solid rgba(255, 255, 255, 0.12);
        margin-top: 8px;
    }}
    .st-key-subpage_card button {{
        background: #232732 !important;
        color: #F9FAFB !important;
        border: 1px solid rgba(255, 255, 255, 0.18) !important;
        border-radius: 12px !important;
        font-weight: 600 !important;
        min-height: 44px !important;
    }}

    @media (max-width: 768px) {{
        .block-container {{
            max-width: 480px !important;
            padding: 0.7rem !important;
        }}
        .st-key-app_shell {{ padding: 16px 14px 18px 14px; border-radius: 22px; }}
        .st-key-dark_dock {{ padding: 16px 14px; border-radius: 22px; }}
        .hero-h1 {{ font-size: 1.65rem; }}
        .status-chip {{ display: none; }}
        .bento-card {{ min-height: 148px; margin-bottom: 10px; }}
        .st-key-nav_pills {{ flex-wrap: wrap !important; border-radius: 18px !important; }}
    }}
    </style>
    """


def render_advice_card_html(title: str, advice_html: str, season_headline: str | None) -> str:
    """Build accessible Smart Advice bento card with semantic heading and ARIA label."""
    season_block = (
        f"<p style='margin:8px 0 0 0; font-size:0.84rem; color:#FDE68A;'>🌤 {escape(season_headline)}</p>"
        if season_headline
        else ""
    )
    return f"""
    <section class="bento-card bento-gradient" aria-label="{escape(title)}">
        <div class="bento-top" aria-hidden="true">
            <span class="bento-icon">✦</span>
            <span class="bento-arrow-light">↗</span>
        </div>
        <div>
            <h2 class="bento-title">{escape(title)}</h2>
            <div class="bento-sub" style="margin-top:6px;">
                {advice_html}
                {season_block}
            </div>
        </div>
    </section>
    """


def render_metric_bento_html(
    *,
    title: str,
    subtitle: str,
    value_text: str,
    unit_text: str,
    icon_char: str,
    svg_markup: str,
    aria_summary: str,
) -> str:
    """Build an accessible metric bento card with semantic heading and role=status."""
    return f"""
    <section class="bento-card" aria-label="{escape(title)}: {escape(aria_summary)}">
        <div class="bento-top" aria-hidden="true">
            <span class="bento-icon">{escape(icon_char)}</span>
            <span class="bento-arrow-dark">↗</span>
        </div>
        <div>
            <h2 class="bento-title">{escape(title)}</h2>
            <p class="bento-sub">{escape(subtitle)}</p>
        </div>
        <div class="bento-bottom">
            <div role="status">
                <span class="bento-num">{escape(value_text)}</span>
                <span class="bento-unit">{escape(unit_text)}</span>
            </div>
            {svg_markup}
        </div>
    </section>
    """


def render_action_glass_html(
    *,
    card_cls: str,
    tag: str,
    medicine_name: str,
    action_text: str,
    loss_text: str,
    units_text: str,
    pct: int,
    fill_color: str,
) -> str:
    """Build an accessible glassmorphic action card with semantic article and ARIA progressbar."""
    safe_pct = max(0, min(100, int(pct)))
    aria_label = f"{medicine_name}, {tag}, {loss_text} at risk, recommended action: {action_text}"
    return f"""
    <article class="glass-card {escape(card_cls)}" aria-label="{escape(aria_label)}">
        <div>
            <span class="glass-tag">{escape(tag)}</span>
            <h3 class="glass-med">{escape(medicine_name)}</h3>
            <p class="glass-hint">{escape(action_text)}</p>
        </div>
        <div>
            <div class="glass-val">{escape(loss_text)} <span style="font-size:0.84rem; color:#D1D5DB;">{escape(units_text)}</span></div>
            <div class="glass-bar" role="progressbar" aria-label="Share of batch at expiry risk" aria-valuenow="{safe_pct}" aria-valuemin="0" aria-valuemax="100">
                <div class="glass-fill" style="width:{safe_pct}%; background:{escape(fill_color)};"></div>
            </div>
        </div>
    </article>
    """


def render_seasonal_card_html(
    *,
    is_drop: bool,
    badge: str,
    headline: str,
    advice: str,
) -> str:
    """Build an accessible seasonal demand alert card."""
    cls = "glass-red" if is_drop else "glass-green"
    return f"""
    <article class="glass-card {cls}" style="min-height:146px;" aria-label="{escape(headline)}">
        <div>
            <span class="glass-tag">{escape(badge)}</span>
            <h3 class="glass-med" style="font-size:0.98rem;">{escape(headline)}</h3>
            <p class="glass-hint">{escape(advice)}</p>
        </div>
    </article>
    """
