# Home Network Optimizer Skill

一套面向 **Antigravity / Claude Code / Codex** 的家庭 Wi-Fi、路由器 / 5G CPE 与电脑网络瓶颈排查及优化技能（Skill）。

它把一次完整的网络调优固化成可重复执行的 **5 步严格串行流程**：

1. **射频与信道扫描**：采集当前频段、主信道、协商频宽、信号/底噪/SNR、周边 2.4GHz/5GHz 干扰图谱、DHCP/DNS、代理 `utun*` 路由与 macOS `awdl0`/AirDrop 状态。
2. **串行 Ping（30 包）与 5 跳 Traceroute**：自动识别本机代理 TUN 虚拟网卡对 `1.1.1.1` 的本地伪造应答，并通过物理网卡绑定（`-b en0` / `-i en0`）剥离真实出口链路。
3. **直连物理口 DNS 速度对比**：绕过 TUN 的 `dns-hijack`（Fake-IP / 本地缓存），通过 `IP_BOUND_IF` 实测路由器自带、阿里、腾讯、114、Cloudflare、Google 的真实解析耗时与 CDN 调度准确性。
4. **带宽与缓冲膨胀（Bufferbloat）测试**：串行运行 `networkQuality -v`（同时测默认口与直连物理口 `-I en0`），量化下行、上行与满载响应度 RPM（附 Windows 同类命令方案）。
5. **按影响排序 → 协助落地优化 → 40MHz vs 80MHz A/B 验证 → 自动生成前后对比表与高清配图**。

---

## 实测案例前后对比（Huawei 5G CPE 5s · 中国广电 5G SA N41）

> 环境说明：macOS 15.6.1（Broadcom `0x4387`，最高支持 5GHz 80MHz）连接 Huawei 5G CPE 5s（`H153-381`，中国广电 5G SA `N41 100MHz`，`RSRP -72 dBm`、`SINR 23 dB`、`CQI 15`）。所有隐私标识已脱敏，所有性能数据均为真机严格串行实测。

### 1. 优化前后核心指标全景对比

![家庭 Wi-Fi 与 5G CPE 网络优化前后实测对比](./assets/before-after-dashboard.png)

| 测试维度 | 核心指标 | 优化前（Ch40 / 160MHz） | 优化后（Ch149 / 40MHz） | 改善幅度 |
| :--- | :--- | :--- | :--- | :--- |
| **Wi-Fi 物理层** | 5GHz 信道 / 频宽 | Ch 40 / 路由 160MHz（撞上 4 个低段邻居 + DFS） | **Ch 149 / 40MHz**（0 同频强干扰，且对齐 Mac `awdl0` 社交信道） | SNR `58 → 62–63 dB`，底噪 `-90 → -92 dBm` |
| **局域网 Ping** | 路由器（30 包，0% 丢包） | 均 `48.63 ms`｜峰 `1078.74 ms`｜抖动 `192.56 ms` | **均 `3.88 ms`｜峰 `6.63 ms`｜抖动 `1.13 ms`** | **均值 -92.0%，峰值 -99.4%，抖动 -99.4%** |
| **外网直连 Ping** | `1.1.1.1` 直连 `en0`（30 包） | 均 `284.98 ms`｜峰 `456.77 ms`｜抖动 `53.35 ms` | **均 `274.42 ms`｜峰 `347.07 ms`｜抖动 `31.48 ms`** | **峰值 -24.0%，抖动 -41.0%** |
| **DNS 解析** | 阿里 `223.5.5.5`（全屋 DHCP 主 DNS） | 均 `50.7 ms`（峰值 `106.3 ms`） | **均 `29.4 ms`（峰值 `33.3 ms`）** | **均值 -42.0%，峰值 -68.7%** |
| **吞吐与响应** | 直连 `en0` 下行 / 上行 | `208.95 / 21.16 Mbps` | **`311.21 / 74.52 Mbps`** | **下行 +48.9%，上行 +252.2%（3.5 倍）** |
| **缓冲膨胀** | 直连 `en0` 满载响应度 | `36 RPM`（`1.644 s`） | **`132 RPM`（`453.7 ms`）** | **RPM +266.7%，满载延迟 -72.4%** |
| **代理隧道** | 默认 `utun6` 下行 / 上行 / RPM | `243.06 / 36.60 Mbps`｜`52 RPM` (`1.152 s`) | **`313.57 / 49.67 Mbps`｜`105 RPM` (`569.1 ms`)** | **下行 +29.0%，上行 +35.7%，RPM +101.9%** |

### 2. 5GHz 频宽三方 A/B 实测（40MHz vs 80MHz vs 160MHz）

![5GHz 频宽三方 A/B 实测对比](./assets/channel-width-ab-test.png)

- 在 ~300 Mbps 运营商限速套餐下，把 5GHz 拉宽到 `80MHz` 虽出现瞬时 350 Mbps 脉冲，但持续下行仍被限速卡回 `306.2 Mbps`（不高于 `40MHz` 的 `311.2 Mbps`），且满载响应度从 `132 RPM` 跌至 `61 RPM`（满载延迟翻倍）。
- 实测结论：**不盲目追大频宽，用 A/B 数据回退并锁定 `Ch 149 / 40MHz`**，在零干扰、Mac AWDL 同频与低缓冲膨胀之间拿到综合最优解。

---

## 目录结构

```text
home-network-optimizer/
├── SKILL.md                         # Skill 主说明与 5 步标准工作流
├── README.md                        # 项目介绍与实测前后对比案例
├── assets/
│   ├── before-after-dashboard.png   # 优化前后四维全景对比配图
│   └── channel-width-ab-test.png    # 40MHz vs 80MHz vs 160MHz 三方 A/B 配图
├── references/
│   └── router-playbooks.md          # 华为 5G CPE / 华硕 / OpenWrt / 小米 / Windows 速查手册
└── scripts/
    ├── net_audit.py                 # 严格串行诊断 + TUN 物理口绕行探测 + JSON 快照采集
    └── render_comparison.py         # 基于实测 JSON 自动生成高清前后对比图
```

---

## 安装与使用

### 作为 Agent Skill 安装

将本仓库克隆到你的技能目录并建立软链接即可：

```bash
git clone https://github.com/FIONN191/home-network-optimizer.git ~/skill-source/home-network-optimizer

# Antigravity / Claude Code / Codex（按需创建软链）
ln -s ~/skill-source/home-network-optimizer ~/.gemini/config/skills/home-network-optimizer
ln -s ~/skill-source/home-network-optimizer ~/.claude/skills/home-network-optimizer
ln -s ~/skill-source/home-network-optimizer ~/.codex/skills/home-network-optimizer
```

触发示例：直接对 Agent 说 **「帮我排查优化家里 Wi-Fi 和电脑网络瓶颈，按流程串行测完给我优化并做前后对比」**。

### 直接运行诊断与绘图脚本

```bash
# 1. 优化前严格串行跑完 4 项基线诊断并保存快照
python3 scripts/net_audit.py all --out baseline.json

# 2. 按诊断报告优化路由器与本机后，再串行重测
python3 scripts/net_audit.py all --out after.json

# 3. 生成你本次实测的高清前后对比配图
python3 scripts/render_comparison.py --before baseline.json --after after.json --out-dir ./charts
```
