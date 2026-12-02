# auto-minesweeper

扫雷，使用 AutoLang / AutoUI 开发的独立应用。

本仓是首批产品源码基线；当前能力以导入版本为准，仓库描述中的产品方向不表示全部已实现。

## 运行

安装对应版本的 `auto` CLI 后，从本仓根执行：

```sh
auto run
auto run -r vm
```

### ACE 桌面验收（PLAN-064 B-A07）

使用已构建的候选 `auto-ui-tool`（带 `ace-vue` / `ace-bridge`）运行永久 ACE 验收套件（覆盖固定雷盘揭开/插旗撤旗/坏动作不改棋盘/确定性踩雷判负与复位、三档动态网格切换、双实例隔离、关闭/延迟输入/重开生命期与旧引擎名无回退反例）：

```sh
AUTO_UI_TOOL_BIN=<candidate>/auto-ui-tool.exe python -m unittest discover -s tests -p ace_acceptance.py -v
```

当前支持格边界：
- **ACE Iced/AV（包面）**：`tests/ace_acceptance.py` 已在独立 ACE 包面真窗覆盖上述全业务与生命周期 oracle；AutoOS 桌面宿主 `launch:"ace"` 集成与组合切换在 `auto-os` PLAN-064 HOST/ASSEMBLY 跟踪；
- **ACE Vue（`AUTO_UI_ACE_VUE=1`）**：`auto gen -r vue` 已产出受检 `<AcePackageView />` SFC（31 文件），但上游 `aceBaseDefaults` 对象字面存在双逗号（`,,`）语法缺陷，浏览器构建待上游 `ace_package_sfc` 修复后复验。

前端端口：`17848`。

源码包含原生桌面制品声明；clone 后不附带 exe，使用 `auto build -r rust` 生成后再使用原生制品路径。

## 来源与组合

来源提交、路径与文件 hash 见 `SOURCE-IMPORT.json`。首次导入提交保留在 `source-sync` 分支；完整 v0.5 恢复后从该基线导入差异，再与产品开发线合并。

AutoOS 通过 [`apps/038-minesweeper`](https://github.com/auto-stack/auto-os/tree/v0.6-dev/apps/038-minesweeper) submodule 固定本仓版本；教学 Demo 保留在来源仓。


## 主题

官方主题包正式接入（auto-os/PLAN-060，主合同与宿主策略见 auto-os 仓
`docs/specs/shell/host-theme-policy-and-delivery.md`；本产品表面与合法固定值见
[`docs/specs/theme-adoption.md`](docs/specs/theme-adoption.md)）。pac 无 `theme` 键
= follow 宿主；`vendor/themes` 为 UI 管理渠道固定快照，不可二次编辑。

已有测试随源导入；端口与平台相关测试需要按本仓配置准备运行环境。安装/启动与双端完整功能验收是不同检查项。
