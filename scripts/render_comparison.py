#!/usr/bin/env python3
"""
Home Network Optimizer — Before/After & Channel-Width A/B Comparison Chart Generator.

Usage:
  # Generate showcase charts from verified real-world dataset:
  python3 scripts/render_comparison.py --showcase --out-dir assets

  # Generate charts from your own net_audit.py JSON snapshots:
  python3 scripts/render_comparison.py --before baseline.json --after after.json --out-dir ./charts
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np


# Palette: Dark Slate Engineering Dashboard
BG_FIG = "#0B1120"
BG_CARD = "#131C31"
BORDER = "#24324D"
GRID = "#1F2D46"
TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"

COL_BEFORE = "#F43F5E"   # Rose red — Baseline / Before
COL_AFTER = "#10B981"    # Emerald — Optimized Winner (40MHz)
COL_ALT = "#F59E0B"      # Amber — 80MHz A/B Test
COL_ACCENT = "#38BDF8"   # Sky blue — Callout accent


def configure_fonts() -> None:
    plt.rcParams["font.sans-serif"] = [
        "Hiragino Sans GB",
        "PingFang SC",
        "STHeiti",
        "Noto Sans CJK SC",
        "Microsoft YaHei",
        "SimHei",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.facecolor"] = BG_FIG
    plt.rcParams["axes.facecolor"] = BG_CARD
    plt.rcParams["text.color"] = TEXT_PRIMARY
    plt.rcParams["axes.labelcolor"] = TEXT_SECONDARY
    plt.rcParams["xtick.color"] = TEXT_SECONDARY
    plt.rcParams["ytick.color"] = TEXT_SECONDARY


def showcase_data() -> dict[str, Any]:
    """Verified, anonymized real-world benchmark dataset (Huawei 5G CPE 5s + 5G SA N41)."""
    return {
        "title": "家庭 Wi-Fi 与 5G CPE 网络优化前后实测对比",
        "subtitle": "Huawei 5G CPE 5s (5G SA N41 · RSRP -72 dBm / SINR 23 dB)  |  Ch40 160MHz → Ch149 40MHz  |  DHCP 阿里+腾讯 DNS  |  关闭 AirDrop 扫描",
        "ping_router": {
            "before": {"avg": 48.63, "max": 1078.74, "stddev": 192.56},
            "after": {"avg": 3.88, "max": 6.63, "stddev": 1.13},
        },
        "throughput": {
            "labels": ["直连 en0\n下行", "直连 en0\n上行", "默认 utun6\n下行", "默认 utun6\n上行"],
            "before": [208.95, 21.16, 243.06, 36.60],
            "after": [311.21, 74.52, 313.57, 49.67],
        },
        "responsiveness": {
            "labels": ["直连物理口 (en0)", "默认代理口 (utun6)"],
            "before_rpm": [36, 52],
            "after_rpm": [132, 105],
            "before_ms": [1644, 1152],
            "after_ms": [454, 569],
        },
        "dns": {
            "labels": [
                "阿里 223.5.5.5 (主)",
                "路由器 192.168.8.1",
                "114 DNS",
                "腾讯 119.29.29.29 (备)",
                "Google 8.8.8.8*",
                "Cloudflare 1.1.1.1",
            ],
            "before": [50.7, 46.4, 77.0, 80.6, 172.8, 285.1],
            "after": [29.4, 40.1, 51.1, 75.6, 80.0, 245.5],
        },
        "ab_test": {
            "configs": ["优化前\nCh40 · 160MHz", "最终保留\nCh149 · 40MHz", "A/B 已回退\nCh149 · 80MHz"],
            "dl_en0": [208.95, 311.21, 306.20],
            "ul_en0": [21.16, 74.52, 79.51],
            "dl_utun": [243.06, 313.57, 296.63],
            "ul_utun": [36.60, 49.67, 63.91],
            "rpm_en0": [36, 132, 61],
            "rpm_utun": [52, 105, 75],
            "ms_en0": [1644, 454, 976],
            "ms_utun": [1152, 569, 792],
        },
    }


def extract_from_snapshots(before_path: Path, after_path: Path) -> dict[str, Any]:
    b = json.loads(before_path.read_text(encoding="utf-8"))
    a = json.loads(after_path.read_text(encoding="utf-8"))

    b_cur = b.get("step1", {}).get("wifi", {}).get("current", {})
    a_cur = a.get("step1", {}).get("wifi", {}).get("current", {})

    b_gw = b.get("step2", {}).get("router", {})
    a_gw = a.get("step2", {}).get("router", {})

    b_nq_phys = b.get("step4", {}).get("direct_physical", {})
    a_nq_phys = a.get("step4", {}).get("direct_physical", {})
    b_nq_def = b.get("step4", {}).get("default", {})
    a_nq_def = a.get("step4", {}).get("default", {})

    b_dns_map = {s["ip"]: s for s in b.get("step3", {}).get("servers", [])}
    a_dns_map = {s["ip"]: s for s in a.get("step3", {}).get("servers", [])}
    dns_labels, dns_before, dns_after = [], [], []
    for s in a.get("step3", {}).get("servers", []):
        ip = s["ip"]
        bv = b_dns_map.get(ip, {}).get("avg_ms")
        av = s.get("avg_ms")
        if bv is not None and av is not None:
            dns_labels.append(f"{s['label']} ({ip})")
            dns_before.append(bv)
            dns_after.append(av)

    return {
        "title": "家庭 Wi-Fi 与电脑网络优化前后实测对比",
        "subtitle": (
            f"5GHz Ch{b_cur.get('channel', '?')}/{b_cur.get('width_mhz', '?')}MHz → "
            f"Ch{a_cur.get('channel', '?')}/{a_cur.get('width_mhz', '?')}MHz  |  "
            f"SNR {b_cur.get('snr_db', '?')} dB → {a_cur.get('snr_db', '?')} dB  |  全项严格串行实测"
        ),
        "ping_router": {
            "before": {
                "avg": b_gw.get("avg_ms", 0.1),
                "max": b_gw.get("max_ms", 0.1),
                "stddev": b_gw.get("stddev_ms", 0.1),
            },
            "after": {
                "avg": a_gw.get("avg_ms", 0.1),
                "max": a_gw.get("max_ms", 0.1),
                "stddev": a_gw.get("stddev_ms", 0.1),
            },
        },
        "throughput": {
            "labels": ["直连物理口\n下行", "直连物理口\n上行", "默认路由\n下行", "默认路由\n上行"],
            "before": [
                b_nq_phys.get("downlink_mbps", 0.0),
                b_nq_phys.get("uplink_mbps", 0.0),
                b_nq_def.get("downlink_mbps", 0.0),
                b_nq_def.get("uplink_mbps", 0.0),
            ],
            "after": [
                a_nq_phys.get("downlink_mbps", 0.0),
                a_nq_phys.get("uplink_mbps", 0.0),
                a_nq_def.get("downlink_mbps", 0.0),
                a_nq_def.get("uplink_mbps", 0.0),
            ],
        },
        "responsiveness": {
            "labels": ["直连物理口", "默认路由"],
            "before_rpm": [b_nq_phys.get("responsiveness_rpm", 0), b_nq_def.get("responsiveness_rpm", 0)],
            "after_rpm": [a_nq_phys.get("responsiveness_rpm", 0), a_nq_def.get("responsiveness_rpm", 0)],
            "before_ms": [round(b_nq_phys.get("responsiveness_ms", 0)), round(b_nq_def.get("responsiveness_ms", 0))],
            "after_ms": [round(a_nq_phys.get("responsiveness_ms", 0)), round(a_nq_def.get("responsiveness_ms", 0))],
        },
        "dns": {
            "labels": dns_labels,
            "before": dns_before,
            "after": dns_after,
        },
    }


def style_axes(ax: plt.Axes, title: str, subtitle: str = "") -> None:
    ax.set_facecolor(BG_CARD)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(BORDER)
        ax.spines[spine].set_linewidth(1.0)
    ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.8, alpha=0.85)
    ax.set_axisbelow(True)
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=9.5)
    ax.set_title(title, loc="left", fontsize=12.5, fontweight="bold", color=TEXT_PRIMARY, pad=24)
    if subtitle:
        ax.text(0.0, 1.025, subtitle, transform=ax.transAxes, fontsize=9, color=TEXT_MUTED, va="bottom")


def pct_str(before: float, after: float) -> str:
    if before == 0:
        return "N/A"
    pct = (after - before) / before * 100.0
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.1f}%"


def draw_before_after_dashboard(data: dict[str, Any], out_path: Path) -> None:
    configure_fonts()
    fig = plt.figure(figsize=(15.5, 9.8), dpi=180, facecolor=BG_FIG)

    # Header
    fig.text(0.035, 0.955, data["title"], fontsize=20, fontweight="bold", color=TEXT_PRIMARY, va="top")
    fig.text(0.035, 0.916, data["subtitle"], fontsize=10.2, color=TEXT_SECONDARY, va="top")

    # Global Legend in header right
    leg_before = mpatches.Patch(color=COL_BEFORE, label="优化前（基线）")
    leg_after = mpatches.Patch(color=COL_AFTER, label="优化后（最终配置）")
    fig.legend(
        handles=[leg_before, leg_after],
        loc="upper right",
        bbox_to_anchor=(0.968, 0.962),
        ncol=2,
        frameon=True,
        facecolor=BG_CARD,
        edgecolor=BORDER,
        fontsize=10.5,
        labelcolor=TEXT_PRIMARY,
    )

    # Top KPI Ribbon (4 cards)
    pr_b, pr_a = data["ping_router"]["before"], data["ping_router"]["after"]
    tp_b, tp_a = data["throughput"]["before"], data["throughput"]["after"]
    rp_b, rp_a = data["responsiveness"]["before_rpm"], data["responsiveness"]["after_rpm"]
    dns_b0 = data["dns"]["before"][0] if data["dns"]["before"] else 0
    dns_a0 = data["dns"]["after"][0] if data["dns"]["after"] else 0

    kpis = [
        ("局域网 Wi-Fi 抖动 (StdDev)", f"{pr_b['stddev']:.1f} → {pr_a['stddev']:.2f} ms", pct_str(pr_b["stddev"], pr_a["stddev"])),
        ("直连物理口上行吞吐", f"{tp_b[1]:.1f} → {tp_a[1]:.1f} Mbps", pct_str(tp_b[1], tp_a[1])),
        ("直连满载响应度 (RPM)", f"{rp_b[0]} → {rp_a[0]} RPM", pct_str(rp_b[0], rp_a[0])),
        ("主 DNS 阿里均值耗时", f"{dns_b0:.1f} → {dns_a0:.1f} ms", pct_str(dns_b0, dns_a0)),
    ]

    card_w = 0.217
    gap = 0.021
    start_x = 0.035
    for i, (label, val, delta) in enumerate(kpis):
        x0 = start_x + i * (card_w + gap)
        rect = mpatches.FancyBboxPatch(
            (x0, 0.805),
            card_w,
            0.082,
            boxstyle="round,pad=0.008,rounding_size=0.012",
            transform=fig.transFigure,
            facecolor=BG_CARD,
            edgecolor=BORDER,
            linewidth=1.2,
        )
        fig.patches.append(rect)
        fig.text(x0 + 0.012, 0.870, label, fontsize=9.2, color=TEXT_SECONDARY, va="top")
        fig.text(x0 + 0.012, 0.838, val, fontsize=13.0, fontweight="bold", color=TEXT_PRIMARY, va="top")
        fig.text(x0 + card_w - 0.010, 0.838, delta, fontsize=11.5, fontweight="bold", color=COL_AFTER, ha="right", va="top")

    # 2x2 Grid
    gs = fig.add_gridspec(2, 2, left=0.06, right=0.965, top=0.735, bottom=0.065, wspace=0.22, hspace=0.36)

    # --- Panel 1: Router Ping Latency & Jitter (Log Scale) ---
    ax1 = fig.add_subplot(gs[0, 0])
    style_axes(ax1, "1. 路由器局域网 Ping 延迟与抖动（越低越稳）", "30 个包串行实测 · 对数坐标以兼顾 1078 ms 尖峰与 1.1 ms 稳态")
    p_labels = ["平均延迟\nAvg", "最大毛刺\nMax", "抖动标准差\nStdDev"]
    p_before = [pr_b["avg"], pr_b["max"], pr_b["stddev"]]
    p_after = [pr_a["avg"], pr_a["max"], pr_a["stddev"]]
    x = np.arange(len(p_labels))
    w = 0.34
    b1 = ax1.bar(x - w / 2, p_before, w, color=COL_BEFORE, alpha=0.92, edgecolor="none", zorder=3)
    b2 = ax1.bar(x + w / 2, p_after, w, color=COL_AFTER, alpha=0.95, edgecolor="none", zorder=3)
    ax1.set_yscale("log")
    ax1.set_ylim(0.5, max(p_before) * 3.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(p_labels, color=TEXT_PRIMARY, fontsize=10)
    ax1.set_ylabel("毫秒 (ms, 对数刻度)", fontsize=9.5)
    for rect, val in zip(b1, p_before):
        ax1.text(rect.get_x() + rect.get_width() / 2, val * 1.18, f"{val:.1f}", ha="center", va="bottom", fontsize=9, color="#FDA4AF", fontweight="bold")
    for rect, val, bv in zip(b2, p_after, p_before):
        ax1.text(rect.get_x() + rect.get_width() / 2, val * 1.18, f"{val:.2f}\n({pct_str(bv, val)})", ha="center", va="bottom", fontsize=8.5, color="#6EE7B7", fontweight="bold")

    # --- Panel 2: Throughput (Mbps) ---
    ax2 = fig.add_subplot(gs[0, 1])
    style_axes(ax2, "2. networkQuality 实测带宽吞吐（越高越快）", "同测 Apple 东京节点 · 同时剥离物理口 (en0) 与代理口 (utun6)")
    x2 = np.arange(len(data["throughput"]["labels"]))
    t1 = ax2.bar(x2 - w / 2, tp_b, w, color=COL_BEFORE, alpha=0.92, zorder=3)
    t2 = ax2.bar(x2 + w / 2, tp_a, w, color=COL_AFTER, alpha=0.95, zorder=3)
    ax2.set_ylim(0, max(tp_a + tp_b) * 1.28)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(data["throughput"]["labels"], color=TEXT_PRIMARY, fontsize=9.5)
    ax2.set_ylabel("吞吐量 (Mbps)", fontsize=9.5)
    for rect, val in zip(t1, tp_b):
        ax2.text(rect.get_x() + rect.get_width() / 2, val + 6, f"{val:.1f}", ha="center", va="bottom", fontsize=8.8, color="#FDA4AF", fontweight="bold")
    for rect, val, bv in zip(t2, tp_a, tp_b):
        ax2.text(rect.get_x() + rect.get_width() / 2, val + 6, f"{val:.1f}\n({pct_str(bv, val)})", ha="center", va="bottom", fontsize=8.5, color="#6EE7B7", fontweight="bold")

    # --- Panel 3: Loaded Responsiveness (RPM) ---
    ax3 = fig.add_subplot(gs[1, 0])
    style_axes(ax3, "3. 满载响应度 RPM 与缓冲膨胀（越高越跟手）", "满载并发下的交互响应速率 · 括号内为满载延迟 ms")
    x3 = np.arange(len(data["responsiveness"]["labels"]))
    r1 = ax3.bar(x3 - w / 2, rp_b, w, color=COL_BEFORE, alpha=0.92, zorder=3)
    r2 = ax3.bar(x3 + w / 2, rp_a, w, color=COL_AFTER, alpha=0.95, zorder=3)
    ax3.set_ylim(0, max(rp_a + rp_b) * 1.35)
    ax3.set_xticks(x3)
    ax3.set_xticklabels(data["responsiveness"]["labels"], color=TEXT_PRIMARY, fontsize=10)
    ax3.set_ylabel("响应度 (RPM)", fontsize=9.5)
    for rect, rpm, ms in zip(r1, rp_b, data["responsiveness"]["before_ms"]):
        ax3.text(rect.get_x() + rect.get_width() / 2, rpm + 4, f"{rpm} RPM\n({ms} ms)", ha="center", va="bottom", fontsize=9, color="#FDA4AF", fontweight="bold")
    for rect, rpm, ms, brpm in zip(r2, rp_a, data["responsiveness"]["after_ms"], rp_b):
        ax3.text(rect.get_x() + rect.get_width() / 2, rpm + 4, f"{rpm} RPM ({pct_str(brpm, rpm)})\n({ms} ms)", ha="center", va="bottom", fontsize=9, color="#6EE7B7", fontweight="bold")

    # --- Panel 4: Direct-Interface DNS Latency (Horizontal Bar) ---
    ax4 = fig.add_subplot(gs[1, 1])
    style_axes(ax4, "4. 各组 DNS 物理口直连均值对比（越低越快）", "绑定 en0 绕过代理劫持 · 1.1.1.1 不仅最慢还会把国内站解析去海外")
    ax4.grid(axis="y", visible=False)
    ax4.grid(axis="x", color=GRID, linestyle="--", linewidth=0.8, alpha=0.85)
    d_labels = data["dns"]["labels"]
    d_before = data["dns"]["before"]
    d_after = data["dns"]["after"]
    y4 = np.arange(len(d_labels))
    h = 0.36
    ax4.barh(y4 - h / 2, d_before, h, color=COL_BEFORE, alpha=0.90, zorder=3)
    ax4.barh(y4 + h / 2, d_after, h, color=COL_AFTER, alpha=0.95, zorder=3)
    ax4.invert_yaxis()
    ax4.set_xlim(0, max(d_before + d_after) * 1.24)
    ax4.set_yticks(y4)
    ax4.set_yticklabels(d_labels, color=TEXT_PRIMARY, fontsize=9)
    ax4.set_xlabel("平均解析耗时 (ms)", fontsize=9.5)
    for idx, (bv, av) in enumerate(zip(d_before, d_after)):
        ax4.text(bv + 4, idx - h / 2, f"{bv:.1f} ms", va="center", ha="left", fontsize=8.3, color="#FDA4AF")
        ax4.text(av + 4, idx + h / 2, f"{av:.1f} ms ({pct_str(bv, av)})", va="center", ha="left", fontsize=8.3, color="#6EE7B7", fontweight="bold")

    fig.text(
        0.035,
        0.015,
        "注：所有数据均为真机逐项串行实测；*Google 8.8.8.8 重测中 5 次查询有 1 次超时（按成功 4 次计均值）。Generated by home-network-optimizer.",
        fontsize=8.3,
        color=TEXT_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, facecolor=BG_FIG)
    plt.close(fig)
    print(f"Generated: {out_path}")


def draw_ab_width_chart(data: dict[str, Any], out_path: Path) -> None:
    if "ab_test" not in data:
        return
    configure_fonts()
    ab = data["ab_test"]
    fig = plt.figure(figsize=(14.5, 6.8), dpi=180, facecolor=BG_FIG)

    fig.text(0.04, 0.945, "5GHz 频宽三方 A/B 实测：为什么 40MHz 综合完胜 80MHz 与 160MHz", fontsize=17.5, fontweight="bold", color=TEXT_PRIMARY, va="top")
    fig.text(0.04, 0.892, "同机同卡同位置严格串行对比  |  证实广电 5G 套餐持续下行封顶 ~300 Mbps，盲目拉宽频宽反而让满载延迟翻倍", fontsize=10, color=TEXT_SECONDARY, va="top")

    handles = [
        mpatches.Patch(color=COL_BEFORE, label="优化前：Ch40 / 160MHz（强同频干扰 + DFS）"),
        mpatches.Patch(color=COL_AFTER, label="最终保留：Ch149 / 40MHz（0 干扰 + 最高 RPM）"),
        mpatches.Patch(color=COL_ALT, label="A/B 回退：Ch149 / 80MHz（下行封顶 + RPM 暴跌）"),
    ]
    fig.legend(
        handles=handles,
        loc="upper center",
        bbox_to_anchor=(0.50, 0.862),
        ncol=3,
        frameon=True,
        facecolor=BG_CARD,
        edgecolor=BORDER,
        fontsize=9.6,
        labelcolor=TEXT_PRIMARY,
    )

    gs = fig.add_gridspec(1, 2, left=0.06, right=0.965, top=0.695, bottom=0.12, wspace=0.20)

    # Left: Throughput across 3 configs
    ax1 = fig.add_subplot(gs[0, 0])
    style_axes(ax1, "A. 持续吞吐量对比 (Mbps)", "80MHz 虽有瞬时 350M 脉冲，但持续下行被运营商限速卡回 306M")
    metrics = ["直连 en0\n下行", "直连 en0\n上行", "代理 utun6\n下行", "代理 utun6\n上行"]
    v_160 = [ab["dl_en0"][0], ab["ul_en0"][0], ab["dl_utun"][0], ab["ul_utun"][0]]
    v_40 = [ab["dl_en0"][1], ab["ul_en0"][1], ab["dl_utun"][1], ab["ul_utun"][1]]
    v_80 = [ab["dl_en0"][2], ab["ul_en0"][2], ab["dl_utun"][2], ab["ul_utun"][2]]
    x = np.arange(len(metrics))
    w = 0.25
    b0 = ax1.bar(x - w, v_160, w, color=COL_BEFORE, alpha=0.92, zorder=3)
    b1 = ax1.bar(x, v_40, w, color=COL_AFTER, alpha=0.95, zorder=3)
    b2 = ax1.bar(x + w, v_80, w, color=COL_ALT, alpha=0.92, zorder=3)
    ax1.axhline(300, color=COL_ACCENT, linestyle=":", linewidth=1.3, alpha=0.85, zorder=2)
    ax1.text(3.42, 305, "套餐 ~300M 限速带", color=COL_ACCENT, fontsize=8.5, ha="right", va="bottom", fontweight="bold")
    ax1.set_ylim(0, 380)
    ax1.set_xticks(x)
    ax1.set_xticklabels(metrics, color=TEXT_PRIMARY, fontsize=9.8)
    ax1.set_ylabel("吞吐量 (Mbps)", fontsize=9.5)
    for bars, col in ((b0, "#FDA4AF"), (b1, "#6EE7B7"), (b2, "#FCD34D")):
        for rect in bars:
            val = rect.get_height()
            ax1.text(rect.get_x() + rect.get_width() / 2, val + 5, f"{val:.0f}", ha="center", va="bottom", fontsize=8.5, color=col, fontweight="bold")

    # Right: Responsiveness RPM across 3 configs
    ax2 = fig.add_subplot(gs[0, 1])
    style_axes(ax2, "B. 满载响应度 RPM 对比（越高越不卡）", "40MHz 在直连与代理路径均稳居第一，满载响应领先 80MHz 达 2.16 倍")
    r_labels = ["直连物理口 (en0)", "默认代理口 (utun6)"]
    xr = np.arange(len(r_labels))
    w2 = 0.24
    r0 = ax2.bar(xr - w2, [ab["rpm_en0"][0], ab["rpm_utun"][0]], w2, color=COL_BEFORE, alpha=0.92, zorder=3)
    r1 = ax2.bar(xr, [ab["rpm_en0"][1], ab["rpm_utun"][1]], w2, color=COL_AFTER, alpha=0.95, zorder=3)
    r2 = ax2.bar(xr + w2, [ab["rpm_en0"][2], ab["rpm_utun"][2]], w2, color=COL_ALT, alpha=0.92, zorder=3)
    ax2.set_ylim(0, 175)
    ax2.set_xticks(xr)
    ax2.set_xticklabels(r_labels, color=TEXT_PRIMARY, fontsize=10.5)
    ax2.set_ylabel("响应度 (RPM)", fontsize=9.5)

    ms_groups = [
        ([ab["ms_en0"][0], ab["ms_utun"][0]], "#FDA4AF"),
        ([ab["ms_en0"][1], ab["ms_utun"][1]], "#6EE7B7"),
        ([ab["ms_en0"][2], ab["ms_utun"][2]], "#FCD34D"),
    ]
    for bars, (ms_list, col) in zip((r0, r1, r2), ms_groups):
        for rect, ms in zip(bars, ms_list):
            val = rect.get_height()
            ax2.text(rect.get_x() + rect.get_width() / 2, val + 3.5, f"{int(val)} RPM\n({ms} ms)", ha="center", va="bottom", fontsize=8.8, color=col, fontweight="bold")

    fig.text(
        0.04,
        0.025,
        "结论：在 ~300 Mbps 运营商限速下，Ch149 / 40MHz 兼顾 0 同频干扰、Apple AWDL 社交信道同频与最低缓冲膨胀，是长期使用的最佳解。",
        fontsize=9.0,
        color=TEXT_SECONDARY,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180, facecolor=BG_FIG)
    plt.close(fig)
    print(f"Generated: {out_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Home Network Optimizer Before/After Comparison Charts")
    parser.add_argument("--showcase", action="store_true", help="Render showcase charts from verified benchmark dataset")
    parser.add_argument("--before", type=Path, help="Before JSON snapshot produced by net_audit.py")
    parser.add_argument("--after", type=Path, help="After JSON snapshot produced by net_audit.py")
    parser.add_argument("--out-dir", type=Path, default=Path("assets"), help="Directory to save PNG charts")
    args = parser.parse_args()

    if args.showcase:
        data = showcase_data()
        draw_before_after_dashboard(data, args.out_dir / "before-after-dashboard.png")
        draw_ab_width_chart(data, args.out_dir / "channel-width-ab-test.png")
        return 0

    if not args.before or not args.after:
        parser.error("Provide --showcase OR both --before and --after JSON snapshot paths.")

    data = extract_from_snapshots(args.before, args.after)
    draw_before_after_dashboard(data, args.out_dir / "before-after-dashboard.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
