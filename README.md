# MIAN Operations V1.12.5 Full Upgrade

2026-12-17 · 从 V1.12.4 升级 · Flask / SQLite / Railway

## V1.12.5 员工首页和手机表单

- 先备份数据库和附件。保留原 Railway Volume、DATA_DIR、全部变量和密钥，提交解压后的所有文件，包括 onboarding_progress.py。本次从 1.12.4 升级无新增表结构，无需重新发布流程。保存草稿后刷新旧页面。
- 员工首页顶部展示本人入职进度和下一步操作。已提交数包含待审核项，不代表审核通过。未提交的选填项单列。团队进度仍按管理权限查看。
- 调整窄屏表单、日期和时间框、密码显示及键盘避让。上线后请用实际 iPhone 验证横竖屏及键盘切换。

## V1.12.4 手机端更新

- 手机端点击日期栏打开日历，可直接切换年份和月份。点选日期立即写入并关闭，无需再次确认。桌面保留原生日期控件。时间和月份控件保持原样。
- Employee Handbook 新增 “I will read and sign the Employee Handbook later.”。勾选后继续注册，签名和确认会清空。系统单独记录待签，不产生已签记录。HR → Employees 显示 Pending signature。已有手册时，员工可从首页提醒或 My Onboarding 补签最新版本。未发布时需等管理员发布后再签。其他必填项目仍须完成。
- 入职和后续更改银行信息时，Routing Number、Account Number 及确认栏显示数字。原有双重输入、9 位路由号校验、加密存储与档案脱敏保留。请在个人设备上填写，避免屏幕共享。
- 入职附件、证书续交和 Other Document 使用一个 Add File 入口，可选 Take Photo、Photo Library 或 Browse Files。支持 PDF、JPEG 和 PNG，单文件最多 10 MB。拍照取决于设备和浏览器权限。手册管理的上传仍限 PDF。
- 从 V1.12.3 升级时保留原 Volume、DATA_DIR、密钥及其他 Railway Variables。备份后将 ZIP 内全部文件一并提交，包含新增 mobile.py。新增 handbook_later 表由程序启动时自动建立，现有签名不变，不需要重新发布表单。已打开的旧页面请在草稿保存后刷新。

## V1.12.3 功能回顾

### HR → Employees

- 员工总表固定表头和姓名列，横向滚动查看更多字段。点击列标题排序，按门店、员工状态、证书类型、证书状态组合筛选，也可搜索姓名、工号、电话和邮箱。点姓名进入员工档案，点证书进入该员工的证书记录。编辑通过相应档案表单完成。
- Admin 管理全店。Store Lead 仅限本店。Export CSV 导出当前筛选结果，证书分列，适合用 Excel 打开。导出含员工个人信息，请限制访问。证件文件、银行号码、薪资及纪律等受限记录的内容不进入 CSV。管理员可通过表内链接查看原始档案及受限人事记录。
- 总表显示非 Admin 员工，每人一行。证书的 Missing 只表示没有文件，某岗位是否需要该证书由公司确认。

### Certificates

- 默认 Food Handler、Sexual Harassment、ABC RBS。在 Settings → Onboarding Builder 的普通文件项上勾选 Certificate · expiration date 可增加自定义证书，发布后生效。每次提交一类证书的多张附件视作同一证书，使用同一个到期日。
- 入职时上传证书须填写到期日。已入职员工通过 My Onboarding → Certificates 查看或续证。Admin 或本店 Store Lead 可代传和审核，不能自审。点击历史记录里的 Save date 补录或更正日期。修改记录写入员工历史，续证保留旧版。
- 旧证书不推算有效期。Date needed 表示待补日期。升级后先筛选此项，按证书原件补录。旧版自定义文件未标为证书的，请核对类型并按需补传。
- 站内提醒按 America/Los_Angeles 时间在打开或刷新页面时计算。到期前一个自然月的同日开始提醒，前月没有同日则取月末。到期日当天仍显示 Due soon，次日起显示 Expired。续证待审或被退回时，旧批准版本仍参与提醒。停用员工不计入提醒。点提醒可查看筛选结果。员工看本人，Store Lead 看本店，Admin 看全部门店。没有邮件、短信或后台定时推送。

### Other Document

- 首次安装 V1.12.3 时基于当前发布版创建新版本，补入可选 Photo ID 和 SSN Card 上传栏。只补缺少的项目，同时保留旧版和草稿内容。已打开的邀请仍用原版本，可在完成入职后补交。请在 Builder 核对是否需要这些资料和是否设为必填。
- 员工本人通过 My Onboarding → Other Document 上传或查看；Admin 可在总表点击对应状态代传或查看。其他员工、其他门店及 Office Manager 无权查看他人证件。Store Lead 只看本店员工的提交状态。仅收集确有业务需要的证件，不要求在普通文本框填写 SSN。
- 支持 JPEG、PNG 和 PDF。每份文件最多 10 MB，补交单次请求总计不超过 24 MB。新文件使用原 ONBOARDING_ENCRYPTION_KEY 加密，补交保留历史，查看及补交写入审计。上线前核对账号授权、留存与清理流程、HTTPS、备份及密钥访问。不要把真实文件放进代码仓库。
- 部署时必须一并上传新增的 certificates.py、directory.py、identity_docs.py。数据库更新自动执行，原变量及挂载路径不变。请先备份。

## V1.12.2 功能回顾

- 入职向导和 My Onboarding → Direct Deposit 共用银行表单。Yes / No 单选按钮与文字间距 16px。选择 Yes 后填写 Bank Name、Account Holder Name、Account Type（Checking 或 Savings）、Routing Number、Account Number 及 Direct Deposit Signature。
- 路由号码必须是 9 位数字，账号保留原有 4–17 位数字限制。两组号码分别输入两次，浏览器和后端均校验一致性。确认栏不随草稿保存，刷新或返回后须重新输入。No 不要求银行号码。此校验不核实银行或账户的真实性。
- 全站页头选择 English、简体中文或 Español。新浏览器默认英文，语言偏好保存在本机浏览器，同一浏览器上的其他用户也会沿用上次选择。切换语言不刷新表单。静态界面词条本地翻译，不向外部服务发送资料。未收录的动态提示和部分后台说明保留英文。自定义内容、历史数据与上传的文件不进行机器翻译。手册 PDF 语言仍按已发布的英文和西班牙语版本单独选择。
- 已运行 V1.12.1 的门店不用重新发布入职流程，部署后刷新页面即可使用新版字段。务必同时提交 deposit_fields.py 和 languages.py。

## 部署步骤

1. 在原 Railway 服务确认 Volume 已挂载，记录 DATA_DIR 实际路径，确认该路径下存在原 mian.db。安排暂停写入，完成可恢复的 Volume 快照或 SQLite 一致性备份，并保留原 Git 提交号。不要把运行中的数据库单文件直接复制到 GitHub。
2. 保留现有 Variables，特别是 DATA_DIR、SECRET_KEY、ONBOARDING_ENCRYPTION_KEY、Toast 凭据和其他集成参数。不要重新生成密钥或改变 ADMIN_RESET_VERSION。ZIP 不含任何线上密钥或数据库。全新空库可设置 ADMIN_PASSWORD，未配置时首次生成的密码仅存放于 DATA_DIR/.initial-admin，使用后请更改并移除该文件。已有账户不依赖该文件。
3. 解压 ZIP，在原 GitHub 私有仓库的服务根目录一次性提交全部文件。app.py、wizard.py、portal.py、workflow.py、deposit_fields.py、languages.py、toast_bridge.py、requirements.txt、railway.toml 必须在同一层。不要只上传 ZIP 或只替换 app.py。requirements-test.txt 仅用于测试。
4. 使用原 Railway 服务和原 Volume 部署，维持单副本和 railway.toml 中的单 worker。Gunicorn 启动时自动建表、建立原始资料快照并保留旧版本关联，无需手动执行 SQL。原有部署若配置了自定义启动命令，核对其入口为 app:app。
5. 登录后先核对员工数量、在途邀请、旧附件解密、门店授权及 Toast 映射。若出现新空库，立即停止写入，检查卷和 DATA_DIR。不要用新密钥尝试覆盖旧文件。以测试身份验证新邀请和审批后再对员工开放。

## 后台设置与员工操作

- **Settings → Onboarding Builder** 展开步骤编辑。创建账户位于首步，姓名和邮箱必填，密码至少 10 位。其他步骤可删除、隐藏或用箭头调整顺序，可添加普通表单、银行授权或手册。单个流程最多 60 步。可添加文本、日期、数字、电话、邮箱、下拉字段，选择 Required。下拉选项用英文逗号分隔。模板支持 PDF、JPEG、PNG，每个文件最多 10 MB，单次请求总限额 24 MB。大模板可分次保存草稿。
- **条件** 在 Show if 填 dept、role、store、direct_deposit 或前一步显示的字段 ID，Equals 填精确值，如 FOH 或 yes。空白表示始终显示。条件支持步骤、字段与附件。预览列出所有步骤，包括隐藏项，实际邀请按条件过滤。文档名称须唯一。银行步骤的附件只对 Yes 显示。员工每类可传 10 个文件。
- **版本** Save draft 不影响员工。Save & preview 保存后可逐页查看。Publish 创建新版本。首次打开邀请时锁定版本，旧草稿继续原流程。Restore to draft 后需重新发布才会生效。首步密码设置前请在同一浏览器操作，换设备可能重置未保护的首步草稿。设置密码后可重新打开原链接恢复。旧草稿升级后可能需再次输入密码。
- **Settings → Delivery Notes access** 可对个人选择 Default、Enabled、Disabled。默认允许 Admin、Store Lead 及原有门店授权人员。显式开关优先，保留原有门店范围。Manage stores 管理额外门店。普通员工查看自己提交的单据。
- **My Onboarding** 展示原始资料、附件和签名历史。银行账号和路由号掩码显示。历史员工缺少原始向导时，以升级时现存 intake 为快照，无法补回旧版未保存或已覆盖的内容。新手册在 HR → Employee Handbook 发布，员工登录或刷新页面后按最近签署语言收到站内提醒，签署后保留历史版本。没有签署记录时提示最新发布的版本。默认流程首次使用前先发布手册。
- **My Profile** 修改登录名或密码需要当前密码。员工 ID、档案关联及邀请历史保持原值。登录名改变后使用新名称登录。
- **Direct Deposit** 在 My Onboarding 进入。修改需要当前密码、签名、授权。新申请独立加密，保留历史。Admin 在员工档案中设置 Office Manager 角色。该角色可查看所有门店的完整银行申请，应只分配给获授权的薪资人员。两类审核人在系统内看到待办，依次 Approve 和 Mark active 或 Return，禁止自审。新请求替代旧待审请求。旧向导银行数据继续保存在原加密档案，不自动生成新的付款指令。站内通知不发送短信或邮件，审核状态不会自动修改 Toast Payroll 或执行银行转账。
- **工时** 注册后选择 Yes 可添加多条未打卡班次，提交进入原有打卡审核流程。选择 No 直接进入首页。

## 回滚

停止写入，先保存当前数据库副本。回退旧代码前评估新版本邀请和新增记录。旧版无法解释新流程、登录别名和独立权限，需配套恢复升级前快照及同一套密钥。恢复会丢失快照之后的写入，先核对并安排补录。仅切换 Git 提交无法回滚数据库。

## 测试

详见 TEST-REPORT.md。升级包包含 verify.py。请在独立环境执行测试，避免真实员工资料进入测试库。
