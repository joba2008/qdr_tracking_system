# PCDRAM QDR Tracking System 需求文档与系统架构

## 1. 文档目的

本文档基于 `p1.jpg` 与 `p2.jpg` 中展示的需求信息整理而成，用于指导 `PCDRAM QDR Tracking System` 的设计与开发。系统实现框架约定如下：

- 后端框架：Django
- 前端模板：HTML
- 样式实现：CSS
- 数据展示：Django Template 渲染为主，必要时辅以少量原生 JavaScript

本文档优先沉淀当前已明确的业务规则，并对图片中未完全说明的部分给出可执行的系统化设计。

## 2. 项目背景

当前团队通过 PPT 手工记录 PCDRAM QDR case，并手工填写 QDR lot 信息。该方式存在以下问题：

- 数据依赖人工录入，效率低
- 数据转交依赖邮件与手工跟踪，容易遗漏
- 案件状态不透明，难以统一查看
- 手工维护准确性不稳定

因此需要开发一套 Web 系统，实现从源 Excel 自动拉取数据、生成 QDR case、分配 owner、持续更新 action，并替代原有 PPT 记录方式。

## 3. 系统目标

- 实时监控指定共享目录，新文件出现后自动抓取 QDR 原始数据
- 根据业务规则筛选有效记录
- 对原始字段完成标准化、重命名和映射
- 以 case 维度管理 QDR / CQDR 事件
- 支持 `Pending`、`In Progress`、`Complete` 三种状态管理
- 支持 Admin 指派 owner
- 支持 case owner 持续更新 action
- 支持页面化查询、查看和跟踪全量 case
- 支持邮件提醒与系统链接跳转

## 4. 用户角色

### 4.1 Admin

- 查看新导入的 pending case
- 点击 `Start` 进入 case 启动页
- 为 case 指派 owner
- 触发系统邮件通知
- 管理映射表、用户、日志
- 执行 reopen 操作
- 导出数据

### 4.2 Case Owner

- 查看已分配给自己的 in-progress case
- 点击 `Continue` 进入 case 处理页
- 填写 action、进展、结论等内容
- 关闭或完成 case

### 4.3 Viewer

- 只读查看所有 case 列表与明细
- 不具备修改权限

### 4.4 System Job

- 实时监控两个共享目录，检测到新文件后立即触发同步
- 定时兜底扫描共享目录，防止监控遗漏
- 读取 Excel 数据
- 解析、清洗、入库
- 根据规则创建或更新 case
- 发送提醒邮件

## 5. 功能需求

## 5.1 数据源访问

- 系统需要实时监控两个共享目录，当目录中出现新文件时自动触发同步，同时保留手动触发能力
- 监控机制采用 `watchdog` 库对 share folder 进行文件系统事件监听，检测到新增 `.xls` 或 `.xlsx` 文件时立即触发导入流程
- 为保证可靠性，系统同时保留定时兜底扫描机制（建议每 30 分钟一次），防止因网络抖动或监控进程重启导致遗漏
- 数据源路径不应写死在代码中，应放在 `ini` 配置文件中统一维护
- 当前建议配置文件路径为 `config/qdr_tracking.ini`
- QDR 原始数据 share folder 建议配置项为 `qdr_source_folder`
- Reject Code 映射文件所在 share folder 建议配置项为 `mapping_source_folder`
- 仅处理文件名中包含固定关键字 `QDRAndCQDR` 的文件
- 文件格式以 `.xls` 或 `.xlsx` 为主
- 系统应记录每个源文件的导入时间、导入结果和处理状态，避免重复导入
- 监控进程应作为独立的 Django management command 运行，支持以 Windows Service 或后台进程方式常驻

推荐配置示例如下：

```ini
[data_source]
qdr_source_folder = \\tasvmww-84-lif2\MEMDQB2B\ptixian\prod\Inbound\PCDRAM_QDR
qdr_file_keyword = QDRAndCQDR
mapping_source_folder = \\xawoiweb01\Shared\ASM
mapping_file_name = ASM_Yield_Reference.xlsx
mapping_sheet_name = Reject_Code

[file_watcher]
enable_watcher = true
fallback_scan_interval_minutes = 30
file_stable_seconds = 5
watcher_log_level = INFO

[database]
engine = postgresql
name = budget_system
host = 192.168.56.101
port = 5432
user = postgres
password = 0000
schema = public
ssl_mode = prefer
```

数据库连接约束如下：

- 系统预设落地数据库为 `PostgreSQL`
- 当前默认连接参数应与以下配置保持一致：`engine=postgresql`、`name=budget_system`、`host=192.168.56.101`、`port=5432`、`user=postgres`
- 数据库连接参数统一从 `config/qdr_tracking.ini` 读取，不允许写死在代码中
- 若后续扩展接入 `SQL Server`，Python 侧连接方言必须使用 `mssql+pymssql`
- 若接入 `SQL Server`，禁止使用 `pyodbc`、`mssql+pyodbc`、ODBC Driver、DSN 等 ODBC 连接方案

## 5.2 导入筛选规则

- 仅导入 `TrueTrigger` 字段中包含 `True` 的记录
- 如果 `TrueTrigger` 为空或不包含 `True`，则该记录不进入 case 流程
- 系统需要保留原始记录，以支持追溯和排查

## 5.3 数据清洗与标准化

导入后系统需要先完成标准化处理，再生成页面展示字段。

### 5.3.1 字段重命名

- 将 `Code` 中包含 `CRHD` 的内容识别为 `QDR`
- 将 `Code` 中包含 `CQHD` 的内容识别为 `CQDR`

### 5.3.2 外部映射文件

图片说明系统需要读取另一份参考文件进行字段映射，映射文件为 `ASM_Yield_Reference.xlsx`，sheet 为 `Reject_Code`。

该映射文件的 share folder 路径不应写死在程序中，应从 `config/qdr_tracking.ini` 中读取：

- `mapping_source_folder`
- `mapping_file_name`
- `mapping_sheet_name`

映射关系整理如下：

映射分两步执行，映射后写回 basic data 的字段名保持映射表原始列名不变：

**第一步映射（Stage → Station / Type.S）：**

- 用 basic data 的 `MES_Scrap_Location` 匹配映射表的 `Stage`
- 匹配成功后，将映射表的 `Station` 值写回 basic data，字段名为 `Station`
- 匹配成功后，将映射表的 `Type.S` 值写回 basic data，字段名为 `Type.S`

**第二步映射（Stage + PTI Defect Code → Defect Mode）：**

- 用 basic data 的 `MES_Scrap_Location` 匹配映射表的 `Stage`，同时用 `MES_Scrap_Code` 匹配映射表的 `PTI Defect Code`
- 两个条件都匹配成功时，将映射表的 `Defect Mode` 值写回 basic data，字段名为 `Defect Mode`

若映射失败：

- 对应字段允许为空
- 系统记录映射异常日志
- 在后台管理界面中可查看失败原因

## 5.4 Case 合并规则

系统展示与管理不是以单行原始记录为单位，而是以 case 为单位。

- 去掉原始 `Code` 列后，系统将 `QDR` 与 `CQDR` 作为两个布尔展示字段
- 若两条记录拥有相同的 `LotID`、`MES_Scrap_Location`、`MES_Scrap_Code`、`Scrap Qty`，则视为同一 lot 同时触发了 QDR 与 CQDR
- 若同一组记录同时存在 `QDR` 与 `CQDR`，则合并为一条 case
- 合并后字段展示为 `QDR=Y`、`CQDR=Y`
- 若仅存在 `QDR`，则展示为 `QDR=Y`、`CQDR` 为空
- 若仅存在 `CQDR`，则展示为 `CQDR=Y`、`QDR` 为空

## 5.5 Table 页面

Table 页面用于展示所有 case，是系统主入口。

- 页面展示所有 case
- case 按状态分为 `Pending`、`In Progress`、`Complete`
- 页面支持按状态过滤
- 页面支持按日期、LotID、Device、Owner、QDR/CQDR 条件搜索

### 5.5.1 Table 页面展示字段

根据图片与业务整理，主表建议展示以下字段：

- Case ID
- Design ID
- Device
- Lot ID
- NPI
- Automotive
- QDR
- CQDR
- Type.S
- Defect Mode
- Station
- Scrap Qty
- Input Qty
- Result
- Scrap Date Time
- TrueTrigger
- Case Owner
- Create Ticket Time
- Affected Qty
- Status

### 5.5.2 Table 页面格式规则

- `CQDR=Y` 时需要以 Neo Brutalism 风格高亮显示，建议使用高饱和底色 + 黑色粗边框标签
- `QDR=Y` 需使用明显强调样式，不可弱化，建议使用纯色底块、粗描边或强对比文字标签
- `Pending` 区域展示 `Start` 按钮
- `In Progress` 区域展示 `Continue` 按钮
- `Complete` 区域不展示编辑入口，仅支持查看详情

## 5.6 Pending 状态

新导入且尚未分配 owner 的 case 为 `Pending`。

- 系统在 `Pending` 列表中显示新导入的 case
- 每条 case 提供 `Start` 按钮
- `Start` 按钮仅对 `Admin` 可见
- Admin 点击 `Start` 后跳转到 Start Page
- Admin 需要在 Start Page 指派 case owner
- 系统向 Admin 发送提醒邮件，邮件主题可包含 `PCDRAM QDR trigger, please assign case owner`
- 邮件中需附带系统页面链接

## 5.7 Start Page

Start Page 用于正式启动一个 case。

- 展示 case 的基础信息
- 支持选择或填写 `Case Owner`
- 支持填写启动备注
- 支持确认创建 ticket 时间
- 提交后 case 状态改为 `In Progress`
- 系统写入 `Create Ticket Time`
- 系统记录操作人和操作时间

## 5.8 In Progress 状态

已分配 owner 且尚未关闭的 case 为 `In Progress`。

- 列表中展示 `Case Owner`
- 列表中展示 `Create Ticket Time`
- 列表中展示 `Affected Qty`
- 列表中去掉或弱化原始 `Result` 与 `TrueTrigger` 字段
- 每条记录提供 `Continue` 按钮
- `Continue` 按钮仅对 `Case Owner` 或授权角色可见

## 5.9 Continue Page

Continue Page 用于 case owner 持续跟踪 case。

- 展示 case 的基础信息
- 支持填写最新 action
- 支持填写 root cause
- 支持填写 containment / corrective action
- 支持填写 `Affected Qty`
- 支持填写 remark
- 支持更新状态为 `In Progress` 或 `Complete`
- 支持保留操作历史

## 5.10 Complete 状态

已关闭或处理完成的 case 为 `Complete`。

- 完成后的 case 仍在主表中保留
- 支持按完成时间查询
- 支持查看完整处理过程
- 默认不允许再次编辑，若需 reopen，建议由管理员操作

## 5.11 邮件通知

系统需要具备邮件通知能力。

- 新 case 导入后，向 Admin 发送待分配提醒
- Admin 分配 owner 后，向 case owner 发送处理提醒
- case 被更新或完成时，可按需通知相关人员
- 邮件正文中应包含 case 摘要和系统链接

## 5.12 日志与审计

- 记录每次导入任务的开始时间、结束时间、文件数、成功数、失败数
- 记录每条原始记录的来源文件
- 记录 case 的创建、指派、更新、完成历史
- 记录用户操作人、时间和字段变更

## 5.13 系统界面设计

系统界面采用 `Neo Brutalism` 风格，重点保证高对比、强层次、明确反馈和操作效率。整体视觉避免轻量化、灰度化和过度圆角，要求以粗边框、硬阴影、鲜明色块和大标题建立界面识别度。

### 5.13.1 全局界面结构

所有页面使用统一布局：

- 顶部 Header：系统名称、当前用户、角色、退出入口
- 左侧导航：`Case Table`、`My Cases`、`Import Logs`、`User Management`（仅 Admin 可见）
- 主内容区：列表、表单、详情、状态提示
- 页面底部：版本号、更新时间、技术支持信息

全局视觉规范：

- 主卡片、表格、弹窗、筛选器、按钮统一使用明显黑色粗边框
- 阴影采用硬阴影或等距投影，不使用轻薄模糊阴影
- 主色建议使用高饱和纯色组合，如亮黄、亮蓝、亮红、亮绿，与黑白形成强对比
- 标题和关键数字使用大字号粗体，提升信息块层级
- 按钮、输入框、标签保持规则矩形或小圆角，避免胶囊化和过度柔和
- 页面允许保留较高信息密度，但必须通过块状分区和粗分隔线确保可读性

全局交互规则：

- 当前页面导航高亮
- 重要状态使用颜色区分
- 所有表单提交后显示成功或失败提示
- 关键按钮需要明确禁用条件
- 列表页与表单页均保留返回入口
- Hover、Active、Disabled 状态必须有明显位移、反色或阴影变化，不能只依赖轻微颜色变化

### 5.13.2 登录后首页

登录后默认进入 `Case Table` 页面。

首页需要展示：

- 三类 case 数量卡片：`Pending`、`In Progress`、`Complete`
- 最近导入时间
- 最近导入结果摘要
- 当前用户待处理 case 数量
- 快速筛选入口

首页卡片样式要求：

- 三类状态卡片采用大色块 + 粗边框 + 大数字样式
- 卡片之间保留明显留白和错位层次，可使用轻微交错排版强化 Neo Brutalism 视觉
- 最近导入结果和待处理数量可作为次级信息卡展示，但需保持统一粗边框体系

### 5.13.3 Case Table 页面界面

页面结构建议如下：

- 顶部标题区：页面标题、刷新按钮、导出按钮
- 筛选区：Status、Lot ID、Device、Case Owner、Date Range、QDR/CQDR
- Tab 区：`Pending`、`In Progress`、`Complete`
- 数据表格区：展示当前筛选结果
- 分页区：上一页、下一页、页码、每页条数

表格交互要求：

- 表头固定，支持横向滚动
- 支持按 `Scrap Date Time`、`Create Ticket Time` 排序
- 每行提供 `View` 操作
- `Pending` 行提供 `Start`
- `In Progress` 行提供 `Continue`
- `Complete` 行提供 `Detail`

视觉规则建议：

- 整体表格采用粗黑边框、分明网格和固定表头，不使用轻描淡写的浅灰细线表格
- `Pending` 使用亮黄色标签或色块
- `In Progress` 使用亮蓝色标签或色块
- `Complete` 使用浅灰或白底黑边归档标签
- `CQDR=Y` 使用亮红色标签，需带粗边框
- `QDR=Y` 使用高对比深色或亮色标签，不可仅靠普通文字强调
- 操作按钮采用实体块风格，点击时有明显位移反馈

### 5.13.4 Start Page 界面

Start Page 建议分为左右两栏：

- 左栏：case 基础信息，只读展示
- 右栏：启动表单，供 Admin 填写

页面风格要求：

- 基础信息区与表单区分别使用独立粗边框卡片，避免无边界排版
- 关键信息字段可使用标签块或信息砖块展示，突出 Lot ID、QDR/CQDR、Status
- 主按钮 `Save and Start` 需作为高对比主按钮呈现，`Cancel` 保持次级但仍需清晰描边

基础信息区建议展示：

- Case ID
- Design ID
- Device
- Lot ID
- QDR / CQDR
- Type.S
- Defect Mode
- Station
- Scrap Qty
- Input Qty
- Scrap Date Time
- Result

启动表单区建议包含：

- `Case Owner` 下拉选择
- `Create Ticket Time` 日期时间
- `Start Comment` 多行输入框
- `Notify Owner` 复选框
- `Save and Start` 按钮
- `Cancel` 按钮

页面行为规则：

- 未选择 `Case Owner` 时不可提交
- 提交成功后状态改为 `In Progress`
- 自动写入 `assigned_by`、`assigned_at`
- 如勾选 `Notify Owner`，提交后立即发送邮件

### 5.13.5 Continue Page 界面

Continue Page 建议采用“上方信息摘要 + 下方编辑表单 + 底部历史记录”的布局。

页面主要区域：

- Case 摘要卡片
- 处理信息编辑区
- 历史 Action 时间线

处理信息编辑区建议字段：

- `Latest Action`
- `Root Cause`
- `Containment Action`
- `Corrective Action`
- `Affected Qty`
- `Remark`
- `Next Follow-up Date`
- `Status` 下拉框，取值为 `In Progress` / `Complete`

页面按钮建议：

- `Save Draft`
- `Update Case`
- `Mark Complete`
- `Back to Table`

页面行为规则：

- `Mark Complete` 时必须填写 `Latest Action`
- `Affected Qty` 必须为非负数
- 保存后生成一条 `CaseActionLog`
- 完成状态下表单默认只读，管理员可解锁

页面风格要求：

- 顶部 Case 摘要卡片使用大标题和高对比状态块，保持页面第一视觉焦点
- 历史 Action 时间线可采用便签块或厚边框卡片串联，突出每次操作节点
- `Mark Complete` 按钮可采用警示色高亮，但必须与普通更新按钮在视觉权重上明确区分

### 5.13.6 Detail Page 界面

Detail Page 用于查看完整 case 生命周期。

建议包含以下模块：

- 基本信息
- 状态信息
- Owner 信息
- Action 历史
- 导入来源文件信息
- 原始记录对照信息

页面只读展示，默认不提供编辑操作。

### 5.13.7 Import Logs 页面界面

Import Logs 页面用于追踪自动导入任务执行情况。

建议展示：

- 导入时间
- 文件名
- 文件路径
- 导入状态
- 总记录数
- 成功数
- 失败数
- 失败原因

建议提供：

- 按日期筛选
- 按状态筛选
- 查看错误明细

### 5.13.8 User Management 页面界面

User Management 页面用于管理系统用户和角色分配，仅 Admin 角色可访问。

页面结构建议如下：

- 顶部标题区：页面标题、新增用户按钮
- 筛选区：用户名、角色、状态
- 用户列表区：展示所有用户信息
- 分页区

用户列表展示字段：

- 用户名
- 显示名称
- 邮箱
- 角色
- 是否启用
- 创建时间
- 操作（编辑、启用/禁用）

新增/编辑用户表单字段：

- `Username`：登录账号，必填，唯一
- `Display Name`：显示名称
- `Email`：邮箱地址
- `Password`：密码（新增时默认为 `0000`，编辑时可选，留空则不修改）
- `Role`：角色下拉选择（`Admin`、`Case Owner`、`Viewer`）
- `Is Active`：是否启用，复选框

页面行为规则：

- 非 Admin 用户访问该页面时返回无权限提示
- 不允许删除用户，仅支持禁用（`is_active` 设为 false）
- Admin 不可禁用自己的账号
- 用户名创建后不可修改
- 角色变更立即生效，无需重新登录

## 5.14 系统操作逻辑

本节定义系统中用户与系统任务的操作顺序、按钮行为与状态变化。

### 5.14.1 自动导入逻辑

系统采用文件监控（watchdog）+ 定时兜底扫描双机制，确保两个 share folder 下的新文件能被及时同步到数据库。

#### 5.14.1.1 实时监控触发流程

1. 监控进程启动后读取 `config/qdr_tracking.ini`
2. 对 `qdr_source_folder` 和 `mapping_source_folder` 两个目录分别注册文件监控
3. 当 QDR 原始数据目录检测到新增 `.xls` 或 `.xlsx` 文件时：
   a. 等待文件写入完成（文件大小稳定后再处理，默认等待 `file_stable_seconds` 秒）
   b. 检查文件名是否包含 `QDRAndCQDR` 关键字，不匹配则忽略
   c. 通过 `file_hash` 检查文件是否已导入，已导入则跳过
   d. 触发完整导入流程（读取数据 → 筛选 → 标准化 → 映射 → 入库 → 建 case）
4. 当映射文件目录检测到 `ASM_Yield_Reference.xlsx` 被新增或更新时：
   a. 等待文件写入完成
   b. 重新加载映射字典到内存缓存
   c. 记录映射文件更新日志
5. 导入完成后生成导入日志
6. 新 case 状态设为 `Pending`，发送待分配提醒邮件

#### 5.14.1.2 定时兜底扫描流程

作为实时监控的补充，系统保留定时扫描机制，防止监控进程重启或网络中断期间遗漏文件：

1. 按 `fallback_scan_interval_minutes` 配置的间隔定时执行
2. 扫描 QDR 原始数据目录，找到文件名包含 `QDRAndCQDR` 的 Excel 文件
3. 检查文件是否已导入（通过 `file_hash` 去重）
4. 若未导入，则执行与实时监控相同的导入流程
5. 定位 Reject Code 映射文件，检查是否有更新（通过文件修改时间或 hash 比对）
6. 若映射文件有更新，重新加载映射字典

#### 5.14.1.3 手动触发流程

管理员可通过 Django management command 手动触发一次全量扫描：

1. 执行 `python manage.py import_qdr_data`
2. 流程与定时兜底扫描一致

### 5.14.2 Pending 阶段操作逻辑

角色：`Admin`

1. Admin 登录系统进入 `Case Table`
2. 在 `Pending` tab 中查看待处理 case
3. 点击某行的 `Start`
4. 系统跳转到 `Start Page`
5. Admin 选择 `Case Owner`
6. Admin 填写备注并确认 `Create Ticket Time`
7. 点击 `Save and Start`
8. 系统校验必填项
9. 校验通过后更新 case 状态为 `In Progress`
10. 系统记录操作日志并发送 owner 通知邮件

失败处理逻辑：

- 若 `Case Owner` 未选择，页面提示必填
- 若提交失败，状态保持 `Pending`
- 若邮件发送失败，不回滚状态，但需记录错误日志

### 5.14.3 In Progress 阶段操作逻辑

角色：`Case Owner`

1. Owner 登录系统
2. 在 `My Cases` 或 `In Progress` tab 查看分配给自己的 case
3. 点击 `Continue`
4. 系统跳转到 `Continue Page`
5. Owner 填写最新 action、原因与影响数量
6. 点击 `Update Case` 保存
7. 系统记录新的 action log
8. case 状态维持 `In Progress`

当 Owner 需要关闭 case 时：

1. 在 `Continue Page` 中填写最终处理结果
2. 点击 `Mark Complete`
3. 系统校验必要字段
4. 校验通过后将状态更新为 `Complete`
5. 写入完成时间与操作日志

### 5.14.4 Complete 阶段操作逻辑

角色：`Viewer`、`Admin`

1. 用户在 `Complete` tab 查看已完成 case
2. 点击 `Detail` 进入明细页面
3. 页面展示完整处理过程和历史记录

如需 reopen：

1. 仅管理员可执行 reopen
2. 管理员点击 `Reopen`
3. 系统要求填写 reopen reason
4. 状态回退为 `In Progress`
5. 系统记录审计日志

### 5.14.5 按钮权限逻辑

- `Start`：仅 `Admin` 可见，且 case 状态必须为 `Pending`
- `Continue`：仅 case owner、管理员可见，且 case 状态必须为 `In Progress`
- `Mark Complete`：仅 case owner、管理员可执行
- `Reopen`：仅管理员可执行
- `Export`：管理员可执行，Viewer 可按实际权限开放

### 5.14.6 列表筛选逻辑

- 切换 `Pending`、`In Progress`、`Complete` tab 时，默认只展示对应状态数据
- 多条件筛选支持叠加
- 清空筛选后恢复当前 tab 的默认数据
- 用户刷新页面后保留最近一次筛选条件为可选增强项

### 5.14.7 表单校验逻辑

- `Case Owner` 为 Start Page 必填项
- `Latest Action` 为 Complete 操作必填项
- `Affected Qty` 必须为数字，且不能小于 0
- 日期时间字段必须符合系统格式
- 超过字段长度限制时页面实时提示

### 5.14.8 操作日志逻辑

以下操作必须写入日志：

- 文件监控检测到新文件
- 系统导入 case
- Admin 执行 Start
- Owner 更新 action
- Owner 标记 Complete
- Admin 执行 Reopen
- 系统发送邮件

每条日志至少包含：

- case 编号
- 操作类型
- 操作人
- 操作时间
- 变更前状态
- 变更后状态
- 备注

### 5.14.9 异常场景处理逻辑

- 映射文件缺失时，导入任务标记为失败并通知管理员
- Excel 字段缺失时，本次文件导入失败，但不影响历史数据查询
- case 合并冲突时，写入异常日志并进入人工确认队列
- 用户无权限操作按钮时，返回无权限提示页
- case 已被其他人更新时，建议提示用户刷新页面后重试

## 6. 非功能需求

- 页面在公司内网环境下可访问
- 支持常见桌面浏览器
- 支持基础权限控制
- 导入任务失败时不影响已存在 case 查询
- 系统应具备基本异常处理和错误提示
- 导入任务应支持重复执行且避免重复建单

## 7. 业务状态流转

状态流转建议如下：

1. 系统实时监控共享目录，检测到新文件后自动导入原始 Excel
2. 满足 `TrueTrigger contains True` 的记录被清洗并标准化
3. 系统按合并规则生成或更新 case
4. 新 case 进入 `Pending`
5. Admin 在 `Start Page` 指派 owner
6. case 进入 `In Progress`
7. Owner 在 `Continue Page` 持续更新 action
8. case 处理完成后进入 `Complete`

## 7.1 主流程图

以下流程图描述了系统从两个 Excel 数据源读取、映射、入库，到生成 case 并进入业务流转的完整主流程。

```mermaid
flowchart TD
    A[文件监控检测到新文件或定时兜底扫描触发] --> B[读取 config/qdr_tracking.ini]
    B --> C[定位 QDR 原始 Excel share folder]
    B --> D[定位 Reject Code 映射 Excel share folder]
    C --> E[扫描 QDRAndCQDR Excel 文件]
    D --> F[读取 ASM_Yield_Reference.xlsx Reject_Code]
    E --> G[解析原始 Excel 数据]
    G --> H[筛选 TrueTrigger contains True 的记录]
    H --> I[标准化字段并识别 QDR 或 CQDR]
    F --> J1[第一步：用 MES_Scrap_Location 匹配 Stage 补齐 Station 和 Type.S]
    I --> J1
    J1 --> J2[第二步：用 MES_Scrap_Location 匹配 Stage 且 MES_Scrap_Code 匹配 PTI Defect Code 补齐 Defect Mode]
    F --> J2
    J2 --> K[写入 qdr_raw_record]
    K --> L[生成 business_key]
    L --> M[按业务规则合并 QDR 和 CQDR]
    M --> N[创建或更新 qdr_case]
    N --> O{是否为新 case}
    O -->|是| P[状态设为 Pending]
    O -->|否| Q[更新已有 case]
    P --> R[写入 qdr_source_file 导入日志]
    Q --> R
    R --> S[发送待分配提醒邮件给 Admin]
    S --> T[Admin 在 Start Page 指派 Owner]
    T --> U[case 进入 In Progress]
    U --> V[Owner 在 Continue Page 更新 action]
    V --> W{是否完成}
    W -->|否| V
    W -->|是| X[状态更新为 Complete]
```

## 7.2 数据同步流程图

以下流程图细化描述两个 Excel 数据源的同步、映射、入库和建 case 过程。

```mermaid
flowchart TD
    A[watchdog 检测到新文件或定时兜底扫描触发] --> B[读取 qdr_tracking.ini]
    B --> C[获取 qdr_source_folder]
    B --> D[获取 mapping_source_folder]
    B --> E[获取 mapping_file_name 和 mapping_sheet_name]
    C --> F[扫描 QDR 原始 Excel 文件]
    D --> G[定位映射 Excel]
    F --> H{文件是否已导入}
    H -->|是| I[跳过文件]
    H -->|否| J[读取原始 Excel]
    G --> K[读取 Reject_Code Sheet]
    J --> L[逐行解析原始数据]
    L --> M{TrueTrigger 包含 True?}
    M -->|否| N[标记无效或跳过]
    M -->|是| O[识别 QDR 或 CQDR]
    O --> P[标准化字段]
    K --> Q[构建映射字典]
    P --> R1[第一步：用 MES_Scrap_Location 匹配 Stage]
    Q --> R1
    R1 --> S1[补齐 Station 和 Type.S]
    S1 --> R2[第二步：用 MES_Scrap_Location 匹配 Stage 且 MES_Scrap_Code 匹配 PTI Defect Code]
    Q --> R2
    R2 --> S2[补齐 Defect Mode]
    S2 --> T[写入 qdr_raw_record]
    T --> U[生成 business_key]
    U --> V[调用 case_service 进行业务合并]
    V --> W{qdr_case 是否已存在}
    W -->|否| X[创建 qdr_case]
    W -->|是| Y[更新已有 qdr_case]
    X --> Z[写入 qdr_source_file 日志]
    Y --> Z
    N --> Z
    I --> Z
    Z --> AA[结束同步任务]
```

## 7.3 页面操作流程图

以下流程图细化描述 Admin、Case Owner 和 Viewer 在页面中的操作逻辑。该版本采用更直观的可视化分区方式，按角色与页面节点展示主操作路径。

```mermaid
flowchart LR
    classDef role fill:#1f4e79,color:#ffffff,stroke:#163a5a,stroke-width:1px;
    classDef page fill:#eaf3ff,color:#12344d,stroke:#7aa7d9,stroke-width:1px;
    classDef action fill:#fff4d6,color:#5c4400,stroke:#d6b656,stroke-width:1px;
    classDef status fill:#e8f7ea,color:#1f5f2c,stroke:#6eb57a,stroke-width:1px;
    classDef decision fill:#fdeaea,color:#7a1f1f,stroke:#d68a8a,stroke-width:1px;
    classDef endnode fill:#f2f2f2,color:#444444,stroke:#aaaaaa,stroke-width:1px;

    Login[用户登录系统]:::page --> Table[Case Table]:::page

    subgraph PendingFlow[Pending 阶段]
        direction LR
        PendingList[Pending 列表]:::status --> PieCheck{是否为 Admin}:::decision
        PieCheck -->|否| PendingView[仅查看详情]:::action
        PieCheck -->|是| StartBtn[点击 Start]:::action
        StartBtn --> StartPage[Start Page]:::page
        StartPage --> AssignOwner[选择 Case Owner]:::action
        AssignOwner --> FillStart[填写 Comment 和 Create Ticket Time]:::action
        FillStart --> StartValid{表单校验通过}:::decision
        StartValid -->|否| StartPage
        StartValid -->|是| StartSubmit[提交 Start]:::action
        StartSubmit --> ToProgress[状态更新为 In Progress]:::status
    end

    subgraph ProgressFlow[In Progress 阶段]
        direction LR
        ProgressList[In Progress 列表]:::status --> OwnerCheck{是否为 Owner 或 Admin}:::decision
        OwnerCheck -->|否| ProgressView[仅查看详情]:::action
        OwnerCheck -->|是| ContinueBtn[点击 Continue]:::action
        ContinueBtn --> ContinuePage[Continue Page]:::page
        ContinuePage --> FillAction[填写 Action Root Cause Affected Qty Remark]:::action
        FillAction --> ProgressDecision{Update 还是 Complete}:::decision
        ProgressDecision -->|Update Case| SaveProgress[保存并保持 In Progress]:::action
        ProgressDecision -->|Mark Complete| CompleteValid{必填项完整}:::decision
        CompleteValid -->|否| ContinuePage
        CompleteValid -->|是| CompleteSubmit[提交 Complete]:::action
        CompleteSubmit --> ToComplete[状态更新为 Complete]:::status
        SaveProgress --> ProgressList
    end

    subgraph CompleteFlow[Complete 阶段]
        direction LR
        CompleteList[Complete 列表]:::status --> DetailBtn[点击 Detail]:::action
        DetailBtn --> DetailPage[Detail Page]:::page
        DetailPage --> ReopenCheck{是否需要 Reopen}:::decision
        ReopenCheck -->|否| EndNode[流程结束]:::endnode
        ReopenCheck -->|是| AdminCheck{是否为 Admin}:::decision
        AdminCheck -->|否| NoPermission[无权限]:::action
        AdminCheck -->|是| ReopenAction[填写 Reopen Reason 并提交]:::action
        ReopenAction --> BackToProgress[状态回退为 In Progress]:::status
    end

    Table --> PendingList
    Table --> ProgressList
    Table --> CompleteList
    ToProgress --> ProgressList
    ToComplete --> CompleteList
    BackToProgress --> ProgressList
```

## 8. Django 系统架构

## 8.1 总体架构

建议采用标准 Django 单体应用架构，满足当前业务规模与内部系统特性。

- 表现层：Django Templates + HTML + CSS
- 业务层：Django Views / Services
- 数据层：Django ORM + PostgreSQL（系统预设数据库）
- 调度层：watchdog 文件监控 + Django management command 定时兜底 + Windows Task Scheduler
- 通知层：Django Email Backend

## 8.2 推荐目录结构

```text
qdr_tracking_system/
|-- manage.py
|-- config/
|   |-- settings.py
|   |-- urls.py
|   `-- wsgi.py
|-- apps/
|   |-- cases/
|   |   |-- models.py
|   |   |-- views.py
|   |   |-- urls.py
|   |   |-- forms.py
|   |   |-- admin.py
|   |   |-- services/
|   |   |   |-- case_service.py
|   |   |   |-- import_service.py
|   |   |   |-- watcher_service.py
|   |   |   `-- mail_service.py
|   |   `-- management/
|   |       `-- commands/
|   |           |-- import_qdr_data.py
|   |           `-- watch_qdr_folders.py
|   `-- users/
|       |-- models.py
|       `-- views.py
|-- templates/
|   |-- base.html
|   |-- cases/
|   |   |-- table.html
|   |   |-- start.html
|   |   |-- continue.html
|   |   `-- detail.html
|   `-- users/
|       `-- user_management.html
|-- static/
|   |-- css/
|   |   `-- app.css
|   `-- js/
|       `-- app.js
`-- docs/
    `-- qdr_system_requirements.md
```

## 8.3 模块划分

### 8.3.1 `cases` app

负责核心业务。

- case 主数据
- 原始导入记录
- 状态流转
- owner 指派
- action 更新
- 主表展示
- 邮件通知

### 8.3.2 `users` app

负责用户与角色控制。

- 用户信息（`qdr_user` 表）
- 角色分配（通过 `role` 字段）
- 权限校验
- User Management 页面

## 8.4 关键数据模型

以下为建议的数据模型，不是最终物理表结构，但足以支撑开发。

### 8.4.1 `SourceFile`

用于记录导入的源文件。

- id
- file_name
- file_path
- file_hash
- imported_at
- import_status
- total_rows
- success_rows
- failed_rows
- remark

### 8.4.2 `RawQdrRecord`

用于保存原始 Excel 记录与清洗后的基础字段。

- id
- source_file
- design_id
- device
- lot_id
- npi
- automotive
- package_type
- die_in_complete
- product_family
- code
- normalized_code
- mes_scrap_location
- mes_scrap_code
- scrap_code_mode
- scrap_qty
- input_qty
- pass_qty
- result
- scrap_datetime
- true_trigger
- type_s
- defect_mode
- station
- import_batch_no
- is_valid
- created_at

### 8.4.3 `Case`

用于保存系统中的主 case。

- id
- case_no
- status
- design_id
- device
- lot_id
- npi
- automotive
- qdr_flag
- cqdr_flag
- type_s
- defect_mode
- station
- scrap_qty
- input_qty
- pass_qty
- result
- scrap_datetime
- true_trigger
- owner
- assigned_by
- assigned_at
- create_ticket_time
- affected_qty
- latest_action
- root_cause
- containment_action
- corrective_action
- completed_at
- created_at
- updated_at

### 8.4.4 `CaseActionLog`

用于保存 case 处理历史。

- id
- case
- action_type
- action_detail
- old_status
- new_status
- operator
- operated_at

## 8.5 页面与 URL 设计

### 8.5.1 主列表页

- URL：`/cases/`
- 功能：展示 `Pending`、`In Progress`、`Complete` 三类 case

### 8.5.2 Start Page

- URL：`/cases/<id>/start/`
- 功能：由 Admin 指派 owner，创建 ticket，推动 case 进入 `In Progress`

### 8.5.3 Continue Page

- URL：`/cases/<id>/continue/`
- 功能：由 owner 更新 action、affected qty、remark、status

### 8.5.4 Detail Page

- URL：`/cases/<id>/`
- 功能：查看 case 基础信息、状态历史、处理日志

### 8.5.5 User Management Page

- URL：`/users/`
- 功能：管理系统用户，新增、编辑、启用/禁用用户，分配角色
- 权限：仅 Admin 可访问

## 8.6 服务层设计

建议不要把核心规则直接堆在 Django view 中，而是拆分为 service。

### 8.6.1 `import_service.py`

- 读取 `ini` 配置文件
- 扫描共享目录
- 识别待处理文件
- 读取 Excel
- 筛选 `TrueTrigger`
- 执行字段映射
- 保存原始记录
- 触发 case 合并逻辑

推荐的配置读取逻辑：

- 从 `config/qdr_tracking.ini` 中读取 `qdr_source_folder`
- 从 `config/qdr_tracking.ini` 中读取 `mapping_source_folder`
- 将 `mapping_source_folder + mapping_file_name` 拼出完整映射文件路径
- 从 `config/qdr_tracking.ini` 中读取数据库连接参数

两个 Excel 的同步逻辑建议集中写在：

- `apps/cases/services/import_service.py`

文件监控逻辑建议写在：

- `apps/cases/services/watcher_service.py`

不要放在：

- `views.py`
- `templates/`
- `forms.py`

推荐拆分为以下函数：

- `load_data_source_config()`：读取 `ini` 配置
- `load_database_config()`：读取数据库连接配置
- `scan_qdr_source_files()`：扫描 QDR 原始 Excel
- `load_mapping_excel()`：读取 Reject Code 映射 Excel
- `parse_qdr_excel()`：解析原始 Excel
- `normalize_raw_record()`：标准化字段与 `QDR/CQDR` 识别
- `apply_reject_code_mapping()`：用映射 Excel 分两步补充字段，字段名保持映射表原始列名：
  - 第一步：用 `MES_Scrap_Location` 匹配映射表 `Stage`，补充 `Station` 和 `Type.S`
  - 第二步：用 `MES_Scrap_Location` 匹配映射表 `Stage` 且 `MES_Scrap_Code` 匹配映射表 `PTI Defect Code`，两个条件都满足时补充 `Defect Mode`
- `save_raw_records()`：写入 `qdr_raw_record`
- `merge_records_to_case()`：按业务规则合并生成 `qdr_case`
- `write_import_log()`：写入 `qdr_source_file`

推荐的调用顺序：

1. `load_data_source_config()`
2. `load_database_config()`
3. `scan_qdr_source_files()`
4. `load_mapping_excel()`
5. `parse_qdr_excel()`
6. `normalize_raw_record()`
7. `apply_reject_code_mapping()`
8. `save_raw_records()`
9. `merge_records_to_case()`
10. `write_import_log()`

两个数据源的合并逻辑建议分两层：

- 第一层，Excel 数据合并逻辑，写在 `import_service.py`
- 第二层，业务 case 合并逻辑，写在 `case_service.py`

具体说明如下：

- `import_service.py` 负责把 QDR 原始 Excel 与 Reject Code 映射 Excel 做字段级合并
- 这里的合并本质是 lookup / mapping，不是 case 合并
- 推荐函数名：`apply_reject_code_mapping()`
- 该函数分两步执行映射：
  - 第一步：用 `MES_Scrap_Location` 匹配映射表 `Stage`，匹配成功后将映射表的 `Station` 和 `Type.S` 写回 basic data，字段名不变
  - 第二步：用 `MES_Scrap_Location` 匹配映射表 `Stage` 且 `MES_Scrap_Code` 匹配映射表 `PTI Defect Code`，两个条件都满足时将映射表的 `Defect Mode` 写回 basic data，字段名不变

- `case_service.py` 负责把已经清洗并补全字段的原始记录，按业务规则合并成 `qdr_case`
- 这里的合并是业务合并，例如同一个 `lot_id + mes_scrap_location + mes_scrap_code + scrap_qty` 下同时出现 `QDR` 和 `CQDR` 时合并为一个 case
- 推荐函数名：`merge_records_to_case()`

### 8.6.2 `case_service.py`

- 判断 case 是否已存在
- 按规则合并 QDR/CQDR
- 创建 case
- 更新 case 状态
- 指派 owner
- 写入处理日志

两个数据源读取完成后，不要直接在 `import_service.py` 里完成最终 case 建单。

推荐流程：

1. `import_service.py` 读取两个 Excel 并完成字段映射
2. `import_service.py` 将结果写入 `qdr_raw_record`
3. `case_service.py` 从 `qdr_raw_record` 读取待处理数据
4. `case_service.py` 按业务规则合并生成或更新 `qdr_case`

### 8.6.3 `mail_service.py`

- 发送待分配邮件
- 发送 owner 通知邮件
- 发送状态更新邮件

## 8.7 文件监控与定时任务设计

### 8.7.1 实时文件监控（主机制）

系统采用 `watchdog` 库对两个 share folder 进行文件系统事件监听，实现新文件的及时同步。

- 监控命令：`python manage.py watch_qdr_folders`
- 监控进程以常驻方式运行，建议注册为 Windows Service 或通过 `nssm` 管理
- 监控目标：
  - `qdr_source_folder`：监听新增 `.xls` / `.xlsx` 文件，文件名匹配 `QDRAndCQDR` 时触发导入
  - `mapping_source_folder`：监听 `ASM_Yield_Reference.xlsx` 的新增或修改，触发映射字典重新加载
- 文件写入保护：检测到新文件后等待 `file_stable_seconds`（默认 5 秒），确认文件大小不再变化后再处理，避免读取到写入中的不完整文件
- 监控进程异常退出时应记录错误日志，建议配合 Windows Service 的自动重启策略

监控入口文件：

- `apps/cases/management/commands/watch_qdr_folders.py`

### 8.7.2 定时兜底扫描（补充机制）

作为文件监控的可靠性补充，保留定时扫描机制。

- 命令名：`python manage.py import_qdr_data`
- 由 Windows Task Scheduler 定时执行
- 默认执行频率建议为每 30 分钟一次（通过 `fallback_scan_interval_minutes` 配置）
- 扫描逻辑与实时监控触发的导入逻辑一致，通过 `file_hash` 去重，不会重复导入

### 8.7.3 手动触发

管理员可随时手动执行 `python manage.py import_qdr_data` 触发一次全量扫描。

同步逻辑的入口文件建议放在：

- `apps/cases/management/commands/import_qdr_data.py`（定时扫描与手动触发）
- `apps/cases/management/commands/watch_qdr_folders.py`（实时文件监控）

职责划分建议如下：

- `watch_qdr_folders.py`：常驻监控入口，负责监听文件事件并触发同步
- `import_qdr_data.py`：扫描入口，负责全量扫描触发同步和打印日志
- `import_service.py`：负责两个 Excel 的全部同步、解析、映射、入库逻辑
- `case_service.py`：负责 case 合并、去重、状态更新

## 8.8 权限控制

采用自建权限表方案，不依赖 Django 内置的 auth 体系，完全自主控制权限逻辑。

### 8.8.1 角色定义

- `Admin`：可执行 `Start`、`Continue`、`Mark Complete`、`Reopen`、`Export`，管理映射表、用户、日志
- `Case Owner`：可执行 `Continue`、`Mark Complete`（仅限自己负责的 case）
- `Viewer`：只读访问所有 case 列表与明细，不可执行任何操作

### 8.8.2 权限数据表设计

将用户、角色、权限整合为一张表 `qdr_user`，通过 `role` 字段区分角色，权限由角色隐含决定。

#### `qdr_user` — 系统用户表

- `id`
- `username`：登录账号，唯一
- `display_name`：显示名称
- `email`：邮箱地址
- `password_hash`：密码哈希，新用户默认密码为 `0000`
- `role`：角色编码（`ADMIN`、`CASE_OWNER`、`VIEWER`）
- `is_active`：是否启用
- `created_at`
- `updated_at`

### 8.8.3 角色权限对照表

权限由 `role` 字段隐含决定，不需要额外的权限关联表：

| 权限 | Admin | Case Owner | Viewer |
|------|-------|------------|--------|
| case:start（启动 case） | ✓ | | |
| case:continue（更新 case） | ✓ | ✓ | |
| case:complete（完成 case） | ✓ | ✓ | |
| case:reopen（重开 case） | ✓ | | |
| case:export（导出数据） | ✓ | | |
| case:view（查看 case） | ✓ | ✓ | ✓ |
| user:manage（管理用户） | ✓ | | |
| log:view（查看日志） | ✓ | | ✓ |

### 8.8.4 权限校验规则

- 页面按钮根据当前用户 `role` 动态显示或隐藏
- 后端接口同样需要校验权限，防止绕过前端直接请求
- Case Owner 的 `case:continue` 和 `case:complete` 权限仅限于自己负责的 case
- 模板中按权限控制按钮显示

### 8.8.5 SQL Server 建表示例

```sql
CREATE TABLE dbo.qdr_user (
    id BIGINT IDENTITY(1,1) PRIMARY KEY,
    username NVARCHAR(50) NOT NULL,
    display_name NVARCHAR(100) NULL,
    email NVARCHAR(200) NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL
        CONSTRAINT CK_qdr_user_role
        CHECK (role IN ('ADMIN', 'CASE_OWNER', 'VIEWER')),
    is_active BIT NOT NULL DEFAULT 1,
    created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_qdr_user_username UNIQUE (username)
);

CREATE INDEX IX_qdr_user_role ON dbo.qdr_user(role);
```

### 8.8.6 PostgreSQL 建表示例

```sql
CREATE TABLE qdr_user (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    display_name VARCHAR(100),
    email VARCHAR(200),
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL
        CHECK (role IN ('ADMIN', 'CASE_OWNER', 'VIEWER')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX ix_qdr_user_role ON qdr_user(role);
```

## 8.9 前端设计建议

由于当前前端技术栈为 Django Template + HTML + CSS，前端视觉风格统一采用 `Neo Brutalism`。

- 页面顶部显示系统标题和当前用户，标题区可采用大字号粗体与高对比底色
- 列表页使用分区块或 tab 显示三种状态，tab 本身需具备实体按钮感
- `Pending` 使用亮黄背景强调待处理
- `In Progress` 使用亮蓝背景强调处理中
- `Complete` 使用白底黑边或浅灰背景表示归档
- `CQDR=Y` 的字段使用亮红色块强调
- 列表表头固定，支持横向滚动，并保持粗边框网格风格
- 表单页面优先保证信息密度和录入效率，同时保持强视觉分区
- 全站组件建议统一使用粗边框、硬阴影、少量圆角和高饱和配色
- 禁止采用玻璃拟态、极简留白风、Material 风格轻阴影或通用企业后台灰白配色作为默认方案

## 8.10 数据库表设计与建表 SQL

数据库连接信息不应写死在 Django 代码中，建议统一放在 `config/qdr_tracking.ini` 的 `[database]` 段中。

建议配置项如下：

- `engine`
- `name`
- `host`
- `port`
- `user`
- `password`
- `schema`
- `ssl_mode`

说明如下：

- `engine`：系统预设为 `postgresql`
- `name`：当前预设数据库名为 `budget_system`
- `host`：当前预设数据库地址为 `192.168.56.101`
- `port`：当前预设端口为 `5432`
- `user`：当前预设账号为 `postgres`
- `password`：当前预设密码为 `0000`
- `schema`：PostgreSQL 默认使用 `public`
- `ssl_mode`：保留为可选扩展配置，是否启用按实际 PostgreSQL 部署环境决定

推荐 PostgreSQL 配置示例如下：

```ini
[database]
engine = postgresql
name = budget_system
host = 192.168.56.101
port = 5432
user = postgres
password = 0000
schema = public
ssl_mode = prefer
```

若使用 SQLAlchemy 风格连接字符串，PostgreSQL 标准格式如下：

```text
postgresql://user:password@host:port/name
```

若后续需要切换到 SQL Server，连接实现约束如下：

- 必须使用 `pymssql` 驱动完成连接
- 连接方言固定为 `mssql+pymssql`
- 禁止使用 `pyodbc`、`mssql+pyodbc`、ODBC Driver 17/18 for SQL Server、系统 DSN 或其他 ODBC 桥接方式
- 数据访问层、脚本任务、后台作业均需遵循同一连接约束

如果系统需要在读取 Excel 后将数据持久化到数据库，系统预设应优先按 PostgreSQL 建表，建议至少建立以下 5 张核心表：

- `qdr_source_file`：记录每次导入的源文件
- `qdr_raw_record`：保存 Excel 原始数据和清洗后的字段
- `qdr_case`：保存按业务规则合并后的 case 主表
- `qdr_case_action_log`：保存 case 生命周期内的操作日志
- `qdr_user`：保存系统用户与角色信息

如需把外部映射文件也纳入系统维护，可再增加：

- `qdr_reject_code_mapping`

### 8.10.1 表设计原则

- 原始 Excel 行数据与业务 case 数据分层存储，不直接混用
- 导入文件单独建表，便于追踪重复导入、失败重试和文件审计
- case 表只保存当前业务状态，历史过程放入日志表
- 使用业务唯一键 `business_key` 防止重复建 case

建议的 `business_key` 组成方式：

- `lot_id`
- `mes_scrap_location`
- `mes_scrap_code`
- `scrap_qty`

可由应用层拼接为字符串，例如：

```text
{lot_id}|{mes_scrap_location}|{mes_scrap_code}|{scrap_qty}
```

### 8.10.2 推荐表结构

#### A. `qdr_source_file`

字段建议：

- `id`
- `file_name`
- `file_path`
- `file_hash`
- `import_status`
- `total_rows`
- `success_rows`
- `failed_rows`
- `error_message`
- `imported_at`
- `created_at`

#### B. `qdr_raw_record`

字段建议：

- `id`
- `source_file_id`
- `row_no`
- `design_id`
- `device`
- `lot_id`
- `npi`
- `automotive`
- `package_type`
- `die_in_complete`
- `product_family`
- `code_raw`
- `code_normalized`
- `mes_scrap_location`
- `mes_scrap_code`
- `scrap_code_mode`
- `scrap_qty`
- `input_qty`
- `pass_qty`
- `result_text`
- `scrap_datetime`
- `true_trigger_text`
- `true_trigger_flag`
- `type_s`
- `defect_mode`
- `station`
- `is_valid`
- `created_at`
- `updated_at`

#### C. `qdr_case`

字段建议：

- `id`
- `case_no`
- `business_key`
- `status`
- `design_id`
- `device`
- `lot_id`
- `npi`
- `automotive`
- `qdr_flag`
- `cqdr_flag`
- `mes_scrap_location`
- `mes_scrap_code`
- `type_s`
- `defect_mode`
- `station`
- `scrap_qty`
- `input_qty`
- `pass_qty`
- `result_text`
- `scrap_datetime`
- `true_trigger_text`
- `true_trigger_flag`
- `owner_name`
- `assigned_by`
- `assigned_at`
- `create_ticket_time`
- `affected_qty`
- `latest_action`
- `root_cause`
- `containment_action`
- `corrective_action`
- `remark`
- `completed_at`
- `created_at`
- `updated_at`

#### D. `qdr_case_action_log`

字段建议：

- `id`
- `case_id`
- `action_type`
- `old_status`
- `new_status`
- `action_detail`
- `operator_name`
- `operated_at`

### 8.10.3 SQL Server 建表示例

```sql
CREATE TABLE dbo.qdr_source_file (
    id BIGINT IDENTITY(1,1) PRIMARY KEY,
    file_name NVARCHAR(255) NOT NULL,
    file_path NVARCHAR(1000) NOT NULL,
    file_hash VARCHAR(64) NOT NULL,
    import_status VARCHAR(20) NOT NULL
        CONSTRAINT CK_qdr_source_file_status
        CHECK (import_status IN ('NEW', 'SUCCESS', 'FAILED', 'PARTIAL')),
    total_rows INT NOT NULL DEFAULT 0,
    success_rows INT NOT NULL DEFAULT 0,
    failed_rows INT NOT NULL DEFAULT 0,
    error_message NVARCHAR(2000) NULL,
    imported_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_qdr_source_file_hash UNIQUE (file_hash)
);

CREATE TABLE dbo.qdr_raw_record (
    id BIGINT IDENTITY(1,1) PRIMARY KEY,
    source_file_id BIGINT NOT NULL,
    row_no INT NOT NULL,
    design_id NVARCHAR(50) NULL,
    device NVARCHAR(100) NULL,
    lot_id NVARCHAR(100) NULL,
    npi NVARCHAR(20) NULL,
    automotive NVARCHAR(20) NULL,
    package_type NVARCHAR(50) NULL,
    die_in_complete NVARCHAR(50) NULL,
    product_family NVARCHAR(100) NULL,
    code_raw NVARCHAR(100) NULL,
    code_normalized VARCHAR(10) NULL
        CONSTRAINT CK_qdr_raw_record_code_normalized
        CHECK (code_normalized IN ('QDR', 'CQDR')),
    mes_scrap_location NVARCHAR(100) NULL,
    mes_scrap_code NVARCHAR(100) NULL,
    scrap_code_mode NVARCHAR(100) NULL,
    scrap_qty DECIMAL(18,4) NULL,
    input_qty DECIMAL(18,4) NULL,
    pass_qty DECIMAL(18,4) NULL,
    result_text NVARCHAR(2000) NULL,
    scrap_datetime DATETIME2(0) NULL,
    true_trigger_text NVARCHAR(100) NULL,
    true_trigger_flag BIT NOT NULL DEFAULT 0,
    type_s NVARCHAR(100) NULL,
    defect_mode NVARCHAR(100) NULL,
    station NVARCHAR(100) NULL,
    is_valid BIT NOT NULL DEFAULT 1,
    created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_qdr_raw_record_source_file
        FOREIGN KEY (source_file_id) REFERENCES dbo.qdr_source_file(id),
    CONSTRAINT UQ_qdr_raw_record_file_row UNIQUE (source_file_id, row_no)
);

CREATE TABLE dbo.qdr_case (
    id BIGINT IDENTITY(1,1) PRIMARY KEY,
    case_no VARCHAR(50) NOT NULL,
    business_key VARCHAR(300) NOT NULL,
    status VARCHAR(20) NOT NULL
        CONSTRAINT CK_qdr_case_status
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETE')),
    design_id NVARCHAR(50) NULL,
    device NVARCHAR(100) NULL,
    lot_id NVARCHAR(100) NULL,
    npi NVARCHAR(20) NULL,
    automotive NVARCHAR(20) NULL,
    qdr_flag BIT NOT NULL DEFAULT 0,
    cqdr_flag BIT NOT NULL DEFAULT 0,
    mes_scrap_location NVARCHAR(100) NULL,
    mes_scrap_code NVARCHAR(100) NULL,
    type_s NVARCHAR(100) NULL,
    defect_mode NVARCHAR(100) NULL,
    station NVARCHAR(100) NULL,
    scrap_qty DECIMAL(18,4) NULL,
    input_qty DECIMAL(18,4) NULL,
    pass_qty DECIMAL(18,4) NULL,
    result_text NVARCHAR(2000) NULL,
    scrap_datetime DATETIME2(0) NULL,
    true_trigger_text NVARCHAR(100) NULL,
    true_trigger_flag BIT NOT NULL DEFAULT 0,
    owner_name NVARCHAR(100) NULL,
    assigned_by NVARCHAR(100) NULL,
    assigned_at DATETIME2(0) NULL,
    create_ticket_time DATETIME2(0) NULL,
    affected_qty DECIMAL(18,4) NULL,
    latest_action NVARCHAR(MAX) NULL,
    root_cause NVARCHAR(MAX) NULL,
    containment_action NVARCHAR(MAX) NULL,
    corrective_action NVARCHAR(MAX) NULL,
    remark NVARCHAR(MAX) NULL,
    completed_at DATETIME2(0) NULL,
    created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_qdr_case_case_no UNIQUE (case_no),
    CONSTRAINT UQ_qdr_case_business_key UNIQUE (business_key)
);

CREATE TABLE dbo.qdr_case_action_log (
    id BIGINT IDENTITY(1,1) PRIMARY KEY,
    case_id BIGINT NOT NULL,
    action_type VARCHAR(30) NOT NULL,
    old_status VARCHAR(20) NULL,
    new_status VARCHAR(20) NULL,
    action_detail NVARCHAR(MAX) NULL,
    operator_name NVARCHAR(100) NULL,
    operated_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_qdr_case_action_log_case
        FOREIGN KEY (case_id) REFERENCES dbo.qdr_case(id)
);

CREATE INDEX IX_qdr_raw_record_lot_id
    ON dbo.qdr_raw_record(lot_id);

CREATE INDEX IX_qdr_raw_record_scrap_datetime
    ON dbo.qdr_raw_record(scrap_datetime);

CREATE INDEX IX_qdr_case_status
    ON dbo.qdr_case(status);

CREATE INDEX IX_qdr_case_owner_name
    ON dbo.qdr_case(owner_name);

CREATE INDEX IX_qdr_case_lot_id
    ON dbo.qdr_case(lot_id);
```

### 8.10.4 PostgreSQL 建表示例

```sql
CREATE TABLE qdr_source_file (
    id BIGSERIAL PRIMARY KEY,
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(1000) NOT NULL,
    file_hash VARCHAR(64) NOT NULL UNIQUE,
    import_status VARCHAR(20) NOT NULL
        CHECK (import_status IN ('NEW', 'SUCCESS', 'FAILED', 'PARTIAL')),
    total_rows INTEGER NOT NULL DEFAULT 0,
    success_rows INTEGER NOT NULL DEFAULT 0,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    imported_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE qdr_raw_record (
    id BIGSERIAL PRIMARY KEY,
    source_file_id BIGINT NOT NULL REFERENCES qdr_source_file(id),
    row_no INTEGER NOT NULL,
    design_id VARCHAR(50),
    device VARCHAR(100),
    lot_id VARCHAR(100),
    npi VARCHAR(20),
    automotive VARCHAR(20),
    package_type VARCHAR(50),
    die_in_complete VARCHAR(50),
    product_family VARCHAR(100),
    code_raw VARCHAR(100),
    code_normalized VARCHAR(10)
        CHECK (code_normalized IN ('QDR', 'CQDR')),
    mes_scrap_location VARCHAR(100),
    mes_scrap_code VARCHAR(100),
    scrap_code_mode VARCHAR(100),
    scrap_qty NUMERIC(18,4),
    input_qty NUMERIC(18,4),
    pass_qty NUMERIC(18,4),
    result_text TEXT,
    scrap_datetime TIMESTAMPTZ,
    true_trigger_text VARCHAR(100),
    true_trigger_flag BOOLEAN NOT NULL DEFAULT FALSE,
    type_s VARCHAR(100),
    defect_mode VARCHAR(100),
    station VARCHAR(100),
    is_valid BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (source_file_id, row_no)
);

CREATE TABLE qdr_case (
    id BIGSERIAL PRIMARY KEY,
    case_no VARCHAR(50) NOT NULL UNIQUE,
    business_key VARCHAR(300) NOT NULL UNIQUE,
    status VARCHAR(20) NOT NULL
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETE')),
    design_id VARCHAR(50),
    device VARCHAR(100),
    lot_id VARCHAR(100),
    npi VARCHAR(20),
    automotive VARCHAR(20),
    qdr_flag BOOLEAN NOT NULL DEFAULT FALSE,
    cqdr_flag BOOLEAN NOT NULL DEFAULT FALSE,
    mes_scrap_location VARCHAR(100),
    mes_scrap_code VARCHAR(100),
    type_s VARCHAR(100),
    defect_mode VARCHAR(100),
    station VARCHAR(100),
    scrap_qty NUMERIC(18,4),
    input_qty NUMERIC(18,4),
    pass_qty NUMERIC(18,4),
    result_text TEXT,
    scrap_datetime TIMESTAMPTZ,
    true_trigger_text VARCHAR(100),
    true_trigger_flag BOOLEAN NOT NULL DEFAULT FALSE,
    owner_name VARCHAR(100),
    assigned_by VARCHAR(100),
    assigned_at TIMESTAMPTZ,
    create_ticket_time TIMESTAMPTZ,
    affected_qty NUMERIC(18,4),
    latest_action TEXT,
    root_cause TEXT,
    containment_action TEXT,
    corrective_action TEXT,
    remark TEXT,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE qdr_case_action_log (
    id BIGSERIAL PRIMARY KEY,
    case_id BIGINT NOT NULL REFERENCES qdr_case(id),
    action_type VARCHAR(30) NOT NULL,
    old_status VARCHAR(20),
    new_status VARCHAR(20),
    action_detail TEXT,
    operator_name VARCHAR(100),
    operated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX ix_qdr_raw_record_lot_id
    ON qdr_raw_record(lot_id);

CREATE INDEX ix_qdr_raw_record_scrap_datetime
    ON qdr_raw_record(scrap_datetime);

CREATE INDEX ix_qdr_case_status
    ON qdr_case(status);

CREATE INDEX ix_qdr_case_owner_name
    ON qdr_case(owner_name);

CREATE INDEX ix_qdr_case_lot_id
    ON qdr_case(lot_id);
```

### 8.10.5 与 Django 的对应建议

如果系统以 Django 为主框架，推荐顺序如下：

1. 先在 `models.py` 中定义 `SourceFile`、`RawQdrRecord`、`QdrCase`、`CaseActionLog`、`QdrUser`
2. 使用 `python manage.py makemigrations`
3. 使用 `python manage.py migrate`

如果数据库由 DBA 先手工创建，也可直接采用本节 SQL 作为初版 DDL，再由 Django 映射到已有表。

## 9. 关键实现规则

## 9.1 去重规则

- 同一文件重复导入时不可重复创建原始记录
- 同一业务 case 重复出现时应更新现有 case，而不是盲目新增
- 去重主键建议组合以下字段：
- `lot_id`
- `mes_scrap_location`
- `mes_scrap_code`
- `scrap_qty`

## 9.2 合并规则

- 同一个业务主键下出现 `QDR` 与 `CQDR` 两种记录时，系统合并为一个 case
- case 中分别设置 `qdr_flag` 与 `cqdr_flag`
- 同时命中时两个字段都置为 `Y`

## 9.3 状态更新规则

- 系统导入的新 case 默认状态为 `Pending`
- Admin 提交 Start 表单后状态变更为 `In Progress`
- Owner 提交 Continue 并选择完成后状态变更为 `Complete`
- 所有状态切换必须写入 `CaseActionLog`

## 10. 建议开发顺序

1. 搭建 Django 基础项目结构与登录权限
2. 完成 `QdrUser`、`Case`、`RawQdrRecord`、`SourceFile` 模型
3. 完成 User Management 页面
4. 完成 Excel 导入与映射逻辑
5. 完成文件监控服务（watchdog）与定时兜底扫描
6. 完成 Table 页面
7. 完成 Start Page
8. 完成 Continue Page
9. 完成邮件通知
10. 完成后台管理与日志审计

## 11. 当前待确认项

以下内容图片中未完全明确，开发前建议业务确认：

- 源 Excel 的准确列名和数据类型
- 映射文件 `ASM_Yield_Reference.xlsx` 的真实路径与维护人
- `Affected Qty` 的计算方式是手填还是系统计算
- `Complete` 状态是否允许 reopen
- 邮件收件人规则与抄送规则
- `Result` 字段在 `In Progress` 页面是否继续展示
- 是否需要导出 Excel
- 是否需要按 owner、device、date 做统计看板

## 12. 结论

该系统本质上是一个面向内部质量跟踪的 case management 平台。核心链路为：

- 实时监控共享目录，新文件出现后自动同步 QDR 数据到数据库
- 对原始记录进行规则清洗与字段映射
- 以 case 形式统一展示 QDR / CQDR
- 通过 `Pending -> In Progress -> Complete` 完成全流程闭环

采用 Django + HTML + CSS 实现是合适的，原因如下：

- 适合以 Neo Brutalism 风格快速搭建高辨识度内部系统界面
- 数据模型和后台管理能力成熟
- 适合快速构建列表、表单、权限和定时任务
- 后续可平滑扩展 API、统计报表和邮件通知能力
