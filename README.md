# MIAN Operations V1.12.2 Full Upgrade

2026-12-17 · 从 V1.12.1 或 V1.12.0 升级 · Flask / SQLite / Railway

## 本次更新

- 入职向导和 My Onboarding → Direct Deposit 共用银行表单。Yes / No 单选按钮与文字间距 16px。选择 Yes 后填写 Bank Name、Account Holder Name、Account Type（Checking 或 Savings）、Routing Number、Account Number 及 Direct Deposit Signature。
- 路由号码必须是 9 位数字，账号保留原有 4–17 位数字限制。两组号码分别输入两次，浏览器和后端均校验一致性。确认栏不随草稿保存，刷新或返回后须重新输入。No 不要求银行号码。此校验不核实银行或账户的真实性。
- 全站页头选择 English、简体中文或 Español。新浏览器默认英文，语言偏好保存在本机浏览器，同一浏览器上的其他用户也会沿用上次选择。切换语言不刷新表单。静态界面词条本地翻译，不向外部服务发送资料。未收录的动态提示和部分后台说明保留英文。自定义内容、历史数据与上传的文件不进行机器翻译。手册 PDF 语言仍按已发布的英文和西班牙语版本单独选择。
- 已运行 V1.12.1 的门店不用重新发布入职流程，部署后刷新页面即可使用新版字段。务必同时提交 deposit_fields.py 和 languages.py。此次升级无新增数据库结构要求。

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
