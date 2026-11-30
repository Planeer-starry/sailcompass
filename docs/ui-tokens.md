# SailCompass 设计令牌（Design Tokens）

> 来源：UI 规范 PDF 第 7 页 / REFACTOR_SPEC §2.5.2。落地文件：`frontend/src/styles/tokens.css`（`:root`，逐字对应 §2.5.2）。
> 使用规则：**所有组件只引用 `var(--*)` 令牌，禁止硬编码色值/字号**；手机端（≤767px）由 `base.css` 覆盖 `--fs-*/--lh-*` 为 `-m` 令牌。

## 颜色

| 令牌 | 值 | 用途 |
| --- | --- | --- |
| `--c-ink` | `#102238` | 正文 / 侧栏文字 |
| `--c-ink-2` | `#516278` | 辅助文字 |
| `--c-bg` | `#F5F7FA` | 应用底色 |
| `--c-card` | `#FFFFFF` | 卡片底 |
| `--c-primary` | `#2459D3` | 主操作 / 焦点 |
| `--c-primary-hover` | `#1C47AC` | 主操作悬停 |
| `--c-line` | `#DCE3EC` | 容器边线 |
| `--c-input-line` | `#7B8A9E` | 输入边线 |
| `--c-disabled` | `#E7ECF3` | 禁用底色 |
| `--c-selected` | `#EBF1FF` | 选中底色 |
| `--c-red` / `--c-red-bg` | `#AB252D` / `#FFF0F1` | 红色风险（文字 + 背景） |
| `--c-yellow` / `--c-yellow-bg` | `#925300` / `#FFF4DD` | 黄色风险 / 演示模式徽标 |
| `--c-green` / `--c-green-bg` | `#216547` / `#E9F6EF` | 绿色提示 / 真实模型徽标 |

## 字号 / 行高（桌面 → 手机 ≤767px）

| 令牌 | 桌面 | 手机 |
| --- | --- | --- |
| 页标题 | `--fs-title: 28px` / `--lh-title: 38px` | `--fs-title-m: 24px` / `--lh-title-m: 32px` |
| 区标题 | `--fs-section: 20px` / `--lh-section: 28px` | `--fs-section-m: 18px` / `--lh-section-m: 26px` |
| 正文 | `--fs-body: 14px` / `--lh-body: 22px` | `--fs-body-m: 15px` / `--lh-body-m: 24px` |

## 间距 / 圆角 / 触控 / 焦点

| 令牌 | 值 | 用途 |
| --- | --- | --- |
| `--sp-1..8` | `4/8/12/16/24/32px`（sp-1=4,sp-2=8,sp-3=12,sp-4=16,sp-6=24,sp-8=32） | 间距 |
| `--r-control` / `--r-card` | `8px` / `10px` | 控件 / 卡片圆角 |
| `--h-control` | `44px` | 按钮/输入触控目标高 |
| `--focus-ring` | `0 0 0 2px var(--c-bg), 0 0 0 4px var(--c-primary)` | 焦点环（2px 外描边 + 2px 间隔） |
| `--font-stack` | `"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",system-ui,sans-serif` | 字体栈 |
| `--sidebar-w` | `212px` | ≥1200px 侧栏固定宽 |

## 断点与布局规则

- **≥1200px**：固定 212px 侧栏（`--sidebar-w`），主内容区并排。
- **768–1199px**：侧栏隐藏，收窄内容边距。
- **<768px**：侧栏收进汉堡菜单（MobileMenu）；页面纵向滚动；375px 下页内边距 16px、卡片内距 12–16px、正文 ≥15px、触控目标 ≥44×44。
- 动画只碰 `transform/opacity`，尊重 `prefers-reduced-motion`。
- 主要文字对比度 ≥4.5:1；风险徽标同时用**颜色 + 文字**。