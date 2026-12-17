"""Report and Manager Agent synthesizing multi-agent outputs into Markdown and HTML."""

import os
from datetime import date, datetime
from typing import Dict, Any, List, Optional, Tuple
from config.settings import REPORTS_DIR, settings


class ReportAgent:
    """Aggregates Trend, Entry/Exit, Sizing, and Risk agent results into institutional reports."""

    def __init__(self, reports_dir=REPORTS_DIR):
        self.reports_dir = reports_dir
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def generate_markdown(self, analysis_results: List[Dict[str, Any]], report_date: Optional[str] = None) -> str:
        """Constructs comprehensive Markdown report with summary table and symbol breakdowns."""
        r_date = report_date or date.today().strftime("%Y-%m-%d")

        md_lines = [
            f"# 📊 Institutional Swing Trading Advisory Report — {r_date}",
            "",
            "> [!NOTE]",
            "> **افق معاملاتی**: ۵ تا ۱۰ روز کاری (Swing Trading)",
            "> **ماهیت سیستم**: صرفاً تحلیلی و مشورتی — هیچ معامله‌ای به‌صورت خودکار اجرا نمی‌شود و تصمیم نهایی دستی است.",
            "",
            "## ۱. خلاصه وضعیت واچ‌لیست (Watchlist Executive Summary)",
            "",
            "| نماد | روند هفتگی/روزانه | وضعیت ستاپ | بازه ورود | حد ضرر پویا | حد سود اول | نسبت R:R | حجم (تعداد) | ریسک دلاری | ریسک رویداد | اطمینان |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |"
        ]

        valid_setups_count = 0
        for item in analysis_results:
            sym = item["symbol"]
            trend = item.get("trend", {})
            ee = item.get("entry_exit", {})
            size = item.get("position_size", {})
            risk = item.get("risk", {})

            w_trend = trend.get("weekly_trend", "-")
            d_trend = trend.get("daily_trend", "-")
            setup_status = ee.get("setup", "no_setup")
            if setup_status == "LONG":
                valid_setups_count += 1
                setup_badge = "**🟢 LONG**"
            else:
                setup_badge = "⚪ no_setup"

            def _fmt_price(val, s=sym):
                if val is None or val == 0:
                    return "-"
                prefix = "" if "=X" in s else "$"
                if abs(val) < 10.0:
                    return f"{prefix}{val:.4f}"
                return f"{prefix}{val:.2f}"

            ez = ee.get("entry_zone")
            ez_str = f"{_fmt_price(ez[0])} - {_fmt_price(ez[1])}" if ez else "-"
            sl_str = _fmt_price(ee.get('stop_loss', 0.0))
            tp_str = _fmt_price(ee.get('take_profit_1', 0.0))
            rr_str = f"{ee.get('risk_reward_ratio', 0.0):.2f}" if ee.get("risk_reward_ratio") else "-"
            shares_str = f"{size.get('shares', 0):,} واحد/سهم" if size.get("shares") else "-"
            risk_str = f"${size.get('risk_dollars', 0.0):,.0f}" if size.get("risk_dollars") else "-"
            event_risk_str = "⚠️ بله (High)" if risk.get("event_risk") else "✅ خیر (Low)"
            conf_str = f"{trend.get('confidence', 0)}%"

            md_lines.append(
                f"| **{sym}** | {w_trend} / {d_trend} | {setup_badge} | {ez_str} | {sl_str} | {tp_str} | {rr_str} | {shares_str} | {risk_str} | {event_risk_str} | {conf_str} |"
            )

        md_lines.extend([
            "",
            f"**تعداد کل ستاپ‌های معتبر شناسایی‌شده**: {valid_setups_count} از {len(analysis_results)} نماد",
            "",
            "---",
            "## ۲. تحلیل تفصیلی هر نماد (Detailed Symbol Deep-Dive)",
            ""
        ])

        for item in analysis_results:
            sym = item["symbol"]
            trend = item.get("trend", {})
            ee = item.get("entry_exit", {})
            size = item.get("position_size", {})
            risk = item.get("risk", {})
            metrics_t = trend.get("metrics", {})
            metrics_e = ee.get("metrics", {})

            md_lines.extend([
                f"### {sym} — تحلیل جامع",
                f"- **روند چند زمان‌بندی**: هفتگی: `{trend.get('weekly_trend')}` | روزانه: `{trend.get('daily_trend')}` (همگرایی: `{trend.get('alignment')}`, ضریب اطمینان: `{trend.get('confidence')}%`)",
                f"- **ساختار قیمت و حجم**: ساختار `{metrics_t.get('price_structure')}` با نسبت حجم `{metrics_t.get('volume_ratio')}x` میانگین ۲۰ روزه",
                f"- **شاخص‌های تکنیکال**: RSI(14): `{metrics_e.get('rsi_14', 'N/A')}` | ATR(14): `${metrics_e.get('atr_14', 'N/A')}` | پیوت حمایت: `${metrics_e.get('support_pivot_20', 'N/A')}` | پیوت مقاومت: `${metrics_e.get('resistance_pivot_20', 'N/A')}`",
                f"- **نتیجه ستاپ**: `{ee.get('setup')}`",
                f"- **استدلال تحلیلی (فارسی)**: {ee.get('rationale_fa', '')} {trend.get('rationale_fa', '')}",
                f"- **Rationale (English)**: {ee.get('rationale_en', '')} {trend.get('rationale_en', '')}",
                f"- **ارزیابی ریسک رویداد (۱۰ روز)**: {risk.get('rationale_fa', 'بدون ریسک خاص.')}"
            ])

            if ee.get("setup") == "LONG" and size.get("shares"):
                md_lines.extend([
                    f"- **مدیریت سرمایه پیشنهادی**: خرید `{size.get('shares')}` سهم (سرمایه مورد نیاز: `${size.get('capital_required'):,.2f}`, ریسک معامله: `${size.get('risk_dollars'):,.2f}` یا `{size.get('risk_pct_effective')}%` از سرمایه کل)"
                ])

            md_lines.append("")

        # Disclaimer
        md_lines.extend([
            "---",
            "## ⚠️ سلب مسئولیت و بیانیه ریسک (Disclaimer)",
            "",
            "این گزارش صرفاً جنبه آموزشی، آماری و تصمیم‌یاری برای معاملات سوئینگ دارد و به‌هیچ‌وجه توصیه مالی، مشاوره سرمایه‌گذاری یا سیگنال قطعی خرید/فروش نیست. "
            "معاملات در بازارهای مالی با ریسک ذاتی از دست دادن سرمایه همراه است. تصمیم نهایی ورود به هر معامله، تعیین حجم و مدیریت دقیق ریسک بر عهده شخص کاربر است.",
            "",
            f"*Generated by Multi-Agent Swing Trading Assistant at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*"
        ])

        return "\n".join(md_lines)

    def generate_html(self, analysis_results: List[Dict[str, Any]], report_date: Optional[str] = None) -> str:
        """Constructs modern, responsive HTML dashboard."""
        r_date = report_date or date.today().strftime("%Y-%m-%d")

        rows_html = []
        for item in analysis_results:
            sym = item["symbol"]
            trend = item.get("trend", {})
            ee = item.get("entry_exit", {})
            size = item.get("position_size", {})
            risk = item.get("risk", {})

            is_long = ee.get("setup") == "LONG"
            status_badge = '<span class="badge badge-success">LONG</span>' if is_long else '<span class="badge badge-neutral">no_setup</span>'
            event_badge = '<span class="badge badge-warning">High Risk</span>' if risk.get("event_risk") else '<span class="badge badge-success">Clean</span>'

            def _fmt_price_h(val, s=sym):
                if val is None or val == 0:
                    return "-"
                prefix = "" if "=X" in s else "$"
                if abs(val) < 10.0:
                    return f"{prefix}{val:.4f}"
                return f"{prefix}{val:.2f}"

            ez = ee.get("entry_zone")
            ez_str = f"{_fmt_price_h(ez[0])} - {_fmt_price_h(ez[1])}" if ez else "-"
            sl_str = _fmt_price_h(ee.get('stop_loss', 0.0))
            tp_str = _fmt_price_h(ee.get('take_profit_1', 0.0))
            rr_str = f"{ee.get('risk_reward_ratio', 0.0):.2f}" if ee.get("risk_reward_ratio") else "-"
            shares_str = f"{size.get('shares', 0):,}" if size.get("shares") else "-"
            conf_str = f"{trend.get('confidence', 0)}%"

            rows_html.append(f"""
            <tr>
                <td><strong>{sym}</strong></td>
                <td>{trend.get('weekly_trend', '-')}<br><small style="color:#64748b;">{trend.get('daily_trend', '-')}</small></td>
                <td>{status_badge}</td>
                <td>{ez_str}</td>
                <td style="color:#ef4444; font-weight:600;">{sl_str}</td>
                <td style="color:#10b981; font-weight:600;">{tp_str}</td>
                <td>{rr_str}</td>
                <td>{shares_str}</td>
                <td>{event_badge}</td>
                <td><strong>{conf_str}</strong></td>
            </tr>
            """)

        html_content = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>گزارش دستیار معاملات سوئینگ — {r_date}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Vazirmatn", Tahoma, sans-serif;
            background-color: #0f172a;
            color: #f8fafc;
            margin: 0;
            padding: 24px;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        .header {{
            background: linear-gradient(135deg, #1e293b, #334155);
            padding: 24px;
            border-radius: 12px;
            margin-bottom: 24px;
            border: 1px solid #475569;
        }}
        .header h1 {{ margin: 0 0 8px 0; font-size: 24px; color: #38bdf8; }}
        .header p {{ margin: 0; color: #94a3b8; font-size: 14px; }}
        .table-card {{
            background: #1e293b;
            border-radius: 12px;
            padding: 20px;
            border: 1px solid #334155;
            overflow-x: auto;
            margin-bottom: 24px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            text-align: right;
            font-size: 14px;
        }}
        th, td {{
            padding: 12px 14px;
            border-bottom: 1px solid #334155;
        }}
        th {{
            background-color: #0f172a;
            color: #94a3b8;
            font-weight: 600;
        }}
        tr:hover {{ background-color: #273549; }}
        .badge {{
            display: inline-block;
            padding: 4px 8px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: bold;
        }}
        .badge-success {{ background-color: #065f46; color: #34d399; }}
        .badge-warning {{ background-color: #78350f; color: #fbbf24; }}
        .badge-neutral {{ background-color: #334155; color: #94a3b8; }}
        .disclaimer {{
            background: #182234;
            border-left: 4px solid #f59e0b;
            padding: 16px;
            border-radius: 8px;
            color: #cbd5e1;
            font-size: 13px;
            line-height: 1.6;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>گزارش تحلیلی معاملات سوئینگ — {r_date}</h1>
            <p>افق معاملاتی: ۵ تا ۱۰ روز کاری | معماری چند-ایجنته کاملاً قطعی و بدون اجرای خودکار</p>
        </div>

        <div class="table-card">
            <table>
                <thead>
                    <tr>
                        <th>نماد</th>
                        <th>روند (هفتگی / روزانه)</th>
                        <th>وضعیت ستاپ</th>
                        <th>بازه ورود</th>
                        <th>حد ضرر پویا</th>
                        <th>حد سود اول</th>
                        <th>R:R</th>
                        <th>تعداد سهام</th>
                        <th>ریسک رویداد</th>
                        <th>اطمینان</th>
                    </tr>
                </thead>
                <tbody>
                    {"".join(rows_html)}
                </tbody>
            </table>
        </div>

        <div class="disclaimer">
            <strong>⚠️ بیانیه سلب مسئولیت:</strong> این گزارش صرفاً جهت تحلیل آماری و تصمیم‌یاری برای معاملات سوئینگ ایجاد شده است و به هیچ عنوان توصیه خرید، فروش یا مشاوره سرمایه‌گذاری رسمی تلقی نمی‌شود. مسئولیت اجرای معاملات و مدیریت ریسک به طور کامل بر عهده کاربر است.
        </div>
    </div>
</body>
</html>
        """
        return html_content

    def save_reports(self, analysis_results: List[Dict[str, Any]], report_date: Optional[str] = None) -> Tuple[str, str]:
        """Saves both Markdown and HTML reports to reports/ directory."""
        r_date = report_date or date.today().strftime("%Y-%m-%d")
        md_path = self.reports_dir / f"{r_date}.md"
        html_path = self.reports_dir / f"{r_date}.html"

        md_content = self.generate_markdown(analysis_results, report_date=r_date)
        html_content = self.generate_html(analysis_results, report_date=r_date)

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return str(md_path), str(html_path)
