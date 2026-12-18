# 汽车消费税计算助手

面向汽车经销门店的 Windows 桌面应用。导入销售 Excel 后，按税款所属月计算新车零售环节消费税、复核异常记录，并导出可追溯到源表行号的 Excel 底稿。应用使用 PySide6 界面和本地 SQLite 台账，运行时可离线使用。

## 主要功能

- **导入 Excel**　支持拖入 `.xls` 和 `.xlsx`。可批量导入销售明细、厂家车辆资料和开票明细。遇到新的表头格式可手动映射列并保存模板，重复导入同一工作表会去重。
- **逐车计税**　匹配车型、排量、制造或进口日期，按所属月及适用政策计算。可维护车款和相关费用的含税换算口径。底稿记录采用的排量取值、税率及规则版本。
- **异常复核**　集中处理资料缺失、跨月开票、红冲退车和计税口径冲突。支持补录车辆资料和更正单笔所属月，保存后自动重算。
- **导出底稿**　一键导出整月的分税目税率汇总、逐车明细与待复核清单。可配置在当月无待复核或另行处理记录时自动导出。

## 从源码运行

需要 Windows 和 Python 3.12。用 PowerShell 进入仓库目录，执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## 每月操作

1. 在「本月计算」选中税款所属月，导入当月销售表。厂家车辆资料可一起导入或事后补充，开票明细按需导入。销售表应包含售价，建议也提供车架号、发票号、车系和车型。厂家表按车架号匹配制造日期、进口日期和排量等资料。
2. 核对批次月份，点击「确认所属月并计算」。发现待复核记录时，点击「去复核」，核对凭证或补充缺失字段。排量以合格证的实际毫升数为准，使用标称排量的记录会在明细中标注。
3. 点击「导出 Excel 底稿」。还有未处理记录时，可以导出待复核底稿。汇总仅计入已确认金额。如需自动导出，在确认月份时勾选「无待复核时自动导出」并选择目录。

按 `F1` 查看窗口内操作指引，按 `Ctrl+O` 选择 Excel，按 `Ctrl+E` 导出当月底稿。红冲、退车、自用和特殊进口等业务需要按实际凭证另行复核。申报前请核对底稿、凭证和适用政策。

## 本地台账

Windows 默认台账路径为 `%LOCALAPPDATA%\TaxDesk\VehicleConsumptionTax\ledger.sqlite3`。可在启动前设置环境变量 `VEHICLE_TAX_DATA_DIR`，指定其他台账目录。应用读取导入的 Excel，并将底稿写入用户选择的路径。备份台账前请退出应用。

## 构建 Windows 可执行程序

使用 64 位 Python 3.12，并在完成上述依赖安装后运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
powershell -ExecutionPolicy Bypass -File .\build.ps1 -Python .\.venv\Scripts\python.exe
```

构建成功后，在 `发布\汽车消费税计算助手\` 中双击 `汽车消费税计算助手.exe` 启动。分发时请打包整个应用目录，确保 `_internal` 和可执行文件位于同一目录。

## 源码结构

| 路径 | 用途 |
| --- | --- |
| `app.py` | 桌面程序入口和台账初始化 |
| `taxdesk/ui.py`、`taxdesk/appearance.py` | 界面和操作流程 |
| `taxdesk/workbooks.py`、`taxdesk/profiles.py` | Excel 识别、字段解析和车型识别 |
| `taxdesk/tax.py`、`taxdesk/store.py` | 计税规则、记录匹配和 SQLite 台账 |
| `taxdesk/export.py` | Excel 底稿生成 |
| `build.ps1` | Windows 可执行程序构建 |
