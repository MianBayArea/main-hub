"""Local, offline UI strings. No form values are sent to translation services."""
import json
SWITCH = """<style>
header{height:auto!important;min-height:64px;flex-wrap:wrap;padding:10px 18px!important;gap:9px!important}
header #ui-language{width:auto;max-width:132px;border-radius:8px;margin:0;padding:6px 9px;min-height:36px;font-size:15px;color:#852d2d;background:#fff;border:1px solid #ddcac9}
main label.pay-choice,#wizard label.pay-choice{display:flex;align-items:center;gap:16px;padding:14px 16px;border-radius:10px;border:1px solid #dccfcd;margin:10px 0;font-size:16px;cursor:pointer;line-height:1.45}
main label.pay-choice:has(input:checked){background:#fff4f2;border-color:#9b3633}
main .pay-choice input[type=radio],#wizard .pay-choice input[type=radio]{margin:0!important;padding:0!important;flex:0 0 24px;height:24px!important;min-height:24px!important;width:24px!important;accent-color:#942f30}
.bank-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 16px;margin:16px 0}
.bank-grid label{min-width:0;display:block}.bank-grid small{font-weight:400;color:#706463}
.bank-wide{grid-column:1/-1}.bank-warning{color:#942f30;font-weight:600}.bank-warning:empty{display:none}
.bank-grid input,.bank-grid select{width:100%;margin-bottom:2px!important}
@media(max-width:570px){.bank-grid{grid-template-columns:1fr}header span{width:100%;font-size:13px}header b{font-size:15px!important}header #ui-language{font-size:16px}}
</style><select id="ui-language" aria-label="Language / 语言 / Idioma" translate="no"><option value="en">English</option><option value="zh-CN">简体中文</option><option value="es">Español</option></select>"""
STRINGS = """Your next steps|需要你处理|Tus próximos pasos
Waiting for review|等待审核|En espera de revisión
Other items|其他项目|Otros elementos
No action needed|目前无需操作|No se requiere ninguna acción
If applicable|如适用|Si corresponde
Optional|选填|Opcional
Signature required|待签署|Firma requerida
Signed|已签署|Firmado
Contact HR|联系人事|Contactar a RR. HH.
Use at least 10 characters.|密码至少需要 10 个字符。|Usa al menos 10 caracteres.
Passwords do not match.|两次输入的密码不一致。|Las contraseñas no coinciden.
Show|显示|Mostrar
Hide|隐藏|Ocultar
Menu|菜单|Menú
ZIP Code|邮政编码|Código postal
I will read and sign the Employee Handbook later.|我会稍后阅读并签署员工手册。|Leeré y firmaré el manual del empleado más tarde.
You can sign later in My Onboarding.|之后可在“我的入职档案”中完成签署。|Puedes firmar después en Mi incorporación.
Pending signature|待签署|Firma pendiente
Take Photo|拍照|Tomar foto
Photo Library|从相册选择|Fototeca
Browse Files|浏览文件|Explorar archivos
Select date|选择日期|Seleccionar fecha
Year|年份|Año
Clear|清除|Borrar
Today|今天|Hoy
Selected files|已选文件|Archivos seleccionados
Choose a file first.|请先选择文件。|Selecciona un archivo primero.
Certificates|证书|Certificados
Expiration date|到期日期|Fecha de vencimiento
Required when a certificate is attached.|上传证书后须填写到期日期。|Obligatorio si adjuntas un certificado.
Other Document|其他证件|Otros documentos
Photo ID|带照片的身份证件|Identificación con foto
SSN Card|社会安全卡|Tarjeta del Seguro Social
Upload only the documents requested by HR.|仅上传人事要求的证件。|Sube solo los documentos solicitados por RR. HH.
Only the employee and Admin can view these files.|仅员工本人和管理员可查看这些文件。|Solo el empleado y el administrador pueden ver estos archivos.
Upload|上传|Subir
Current|有效期内|Vigente
Expired|已过期|Vencido
Due soon|一个月内到期|Vence en un mes
Date needed|待补日期|Falta fecha
Missing|未提交|Falta
Certificate status|证书状态|Estado del certificado
All certificates|全部证书|Todos los certificados
Search employees|搜索员工|Buscar empleados
Reset|重置|Restablecer
Employee ID|员工编号|ID del empleado
Training signatures|培训签署数|Firmas de capacitación
First hours|首次工时申报|Declaración de horas
Upload or renew|上传或续证|Subir o renovar
Save date|保存日期|Guardar fecha
Certificate · expiration date|证书 · 到期日期|Certificado · Fecha de vencimiento
Emergency Contact|紧急联系人|Contacto de emergencia
Emergency Phone|紧急联系电话|Teléfono de emergencia
Handbook language|手册语言|Idioma del manual
Active employees (current)|在职员工人数|Empleados activos
Add Field|添加字段|Agregar campo
Add Information|添加信息|Agregar información
Add Store|添加门店|Agregar tienda
Admin Only|仅管理员|Solo administración
Administrator|管理员|Administrador
All Employees|全体员工|Todos los empleados
Assistant Store Lead|门店副负责人|Subencargado de tienda
BOH|后厨|Cocina
FOH|前厅|Sala
Both|前厅和后厨|Ambos
Back to Hr Dashboard|返回人事看板|Volver al panel de RR. HH.
Back to Operations Dashboard|返回运营看板|Volver al panel de operaciones
Break Area|休息区|Área de descanso
Business Hours|营业时间|Horario comercial
Cardboard|纸板|Cartón
Closing Procedures|收班流程|Procedimientos de cierre
Compost|厨余垃圾|Residuos orgánicos
Course & Onboarding Setup|课程与入职设置|Cursos e incorporación
Default · Store Leads and employees with existing store grants.|默认允许门店负责人和已有门店授权的员工。|Por defecto se permite a encargados y empleados con acceso a tiendas.
Delivery & Receiving|送货与收货|Entrega y recepción
Delivery Entrance|送货入口|Entrada de entregas
Delivery Instructions|送货说明|Instrucciones de entrega
Delivery Notes permissions|收货单权限|Permisos de notas de entrega
Delivery Records|收货记录|Registro de entregas
Delivery Store Access|收货门店权限|Acceso a entregas por tienda
Direct deposit requests in month|当月直接存款申请|Solicitudes de depósito del mes
Edit active onboarding workflow|编辑入职流程|Editar proceso de incorporación
Electrical Panel Location|配电箱位置|Ubicación del panel eléctrico
Emergency Contacts|紧急联系人|Contactos de emergencia
Emergency Maintenance|紧急维修|Mantenimiento urgente
Emergency Services|紧急服务|Servicios de emergencia
Employee Entrance|员工入口|Entrada de personal
Employee Illness Reporting|员工疾病报告|Reporte de enfermedades del personal
Employee Management|员工管理|Gestión de empleados
Employee Meals|员工餐|Comidas del personal
Employee Parking|员工停车|Estacionamiento del personal
Employment Information|雇佣信息|Información laboral
Equipment & Facilities|设备与设施|Equipos e instalaciones
Fetch Toast Locations|获取 Toast 门店|Obtener tiendas de Toast
Field name|字段名称|Nombre de campo
Fire Extinguisher Location|灭火器位置|Ubicación de extintores
First Aid Kit Location|急救箱位置|Ubicación del botiquín
Food Safety & Health|食品安全与卫生|Inocuidad y salud
Food Safety Manager|食品安全负责人|Responsable de inocuidad
Friday – Saturday|周五至周六|Viernes a sábado
Gas Shut-off Location|燃气总阀位置|Ubicación de la llave del gas
General|通用|General
General Information|基本信息|Información general
Grant access|授权|Conceder acceso
Gross purchases|采购总额|Compras brutas
Health Department|卫生部门|Departamento de Salud
Health Permit Location|卫生许可证位置|Ubicación del permiso sanitario
Holiday Hours|节假日营业时间|Horario festivo
Inactive|已停用|Inactivo
Incomplete onboarding (current)|未完成入职|Incorporaciones incompletas
Incorrect Punch Time|打卡时间错误|Hora de fichaje incorrecta
Inventory counts|库存盘点|Conteos de inventario
Invitations with hire date in month|当月入职邀请|Invitaciones con fecha de contratación este mes
Invite Employee|邀请员工|Invitar empleado
Last Order Time|最后点单时间|Hora del último pedido
Legacy settings|旧版设置|Configuración anterior
Legal Name|法定姓名|Nombre legal
Lost & Found|失物招领|Objetos perdidos
Manage Integration|管理集成|Gestionar integración
Management Only|仅管理层|Solo gerencia
Mapped Stores|已关联门店|Tiendas vinculadas
Meal Break Correction|用餐休息更正|Corrección de descanso para comer
Missing Clock In|漏打上班卡|Entrada no registrada
Missing Clock Out|漏打下班卡|Salida no registrada
Missing Entire Shift|整班未打卡|Turno completo sin registrar
Monday – Thursday|周一至周四|Lunes a jueves
Monthly Overview & Records|月度概览与记录|Resumen y registros mensuales
Monthly Product Analysis (approved items)|月度商品分析（已审核）|Análisis mensual de artículos aprobados
My Requests|我的申请|Mis solicitudes
Net purchases|净采购额|Compras netas
No approved item data.|暂无审核通过的商品。|No hay artículos aprobados.
No changes yet.|暂无修改。|Sin cambios.
No employees found.|未找到员工。|No se encontraron empleados.
No invitations yet.|暂无邀请。|Sin invitaciones.
No items published yet.|暂无已发布内容。|Sin publicaciones.
No mapped stores.|暂无关联门店。|Sin tiendas vinculadas.
No records.|暂无记录。|Sin registros.
No signatures yet.|暂无签名。|Sin firmas.
No synced data for this selection.|所选范围暂无同步数据。|Sin datos sincronizados para esta selección.
Not set|未设置|Sin configurar
Not synced|尚未同步|Sin sincronizar
Onboarding Documents|入职文件|Documentos de incorporación
Onboarding Progress|入职进度|Progreso de incorporación
Onboarding Settings|入职设置|Configuración de incorporación
Opening Procedures|开店流程|Procedimientos de apertura
Operations Manager|运营经理|Gerente de operaciones
Other|其他|Otro
PDF templates|PDF 模板|Plantillas PDF
Pending review in month|当月待审核|Pendientes de revisión del mes
Property Management|物业管理|Administración del inmueble
Publish item / new version|发布项目或新版|Publicar artículo o versión
Purchase cost (net receipts)|采购成本（净额）|Costo de compra neto
Receiving Hours|收货时间|Horario de recepción
Required for employee login, even when sending by SMS.|即使用短信发送邀请，员工登录也需要邮箱。|Se requiere para iniciar sesión incluso si se envía por SMS.
Returns|退货|Devoluciones
Review & History|审核及记录|Revisión e historial
Revoke extra access|取消额外权限|Revocar acceso adicional
SMS & Email|短信和邮件|SMS y correo
Sales Report|销售报表|Informe de ventas
Save fields|保存字段|Guardar campos
Security|安全|Seguridad
Special Store Instructions|门店特别说明|Instrucciones especiales
Step|步骤|Paso
Storage Locations|存储位置|Lugares de almacenamiento
Store Address|门店地址|Dirección de tienda
Store Email|门店邮箱|Correo de tienda
Store Phone Number|门店电话|Teléfono de tienda
Store Shared Drive|门店共享云盘|Unidad compartida
Store-Specific SOPs|门店专用操作规范|Procedimientos de la tienda
Submitted By|提交人|Enviado por
Submitted attachments|已提交附件|Adjuntos enviados
Sunday|周日|Domingo
Supplier Management|供应商管理|Gestión de proveedores
Supplier invoices|供应商发票|Facturas de proveedores
Sync Business Day|同步营业日|Sincronizar día de ventas
Synced orders|已同步订单|Pedidos sincronizados
Systems & Resources|系统与资源|Sistemas y recursos
Take photo or upload JPEG/PNG (up to 5).|拍照或上传 JPEG/PNG，最多 5 张。|Toma fotos o sube hasta 5 archivos JPEG/PNG.
Text Message (SMS)|短信|Mensaje de texto
Time Punch Requests|打卡申请|Solicitudes de fichaje
Time clock requests in month|当月打卡申请|Solicitudes de fichaje del mes
Toast Integration|Toast 系统集成|Integración con Toast
Toast check amounts (preliminary)|Toast 账单金额（初步）|Importes preliminares de Toast
Training Materials|培训资料|Materiales de capacitación
Transfers|调拨|Transferencias
Trash Room|垃圾房|Cuarto de basura
Upload version|上传版本|Subir versión
Waste Management|垃圾处理|Gestión de residuos
Waste Oil|废油|Aceite usado
Water Shut-off Location|水源总阀位置|Ubicación de la llave de agua
3 Days|3 天|3 días
7 Days (Default)|7 天（默认）|7 días (predeterminado)
14 Days|14 天|14 días
30 Days|30 天|30 días
Sign in|登录|Iniciar sesión
Sign out|退出登录|Cerrar sesión
Username|用户名|Nombre de usuario
Password|密码|Contraseña
Incorrect username or password. Please try again.|用户名或密码错误，请重试。|Usuario o contraseña incorrectos. Inténtalo de nuevo.
My Account|我的账户|Mi cuenta
Dashboard|仪表板|Panel
Home|首页|Inicio
My Training|我的培训|Mi capacitación
Training|培训|Capacitación
Time Punch Correction|打卡更正|Corrección de fichajes
Time Punch|打卡|Fichaje
Delivery Notes|收货单|Notas de entrega
Store Fact Sheet|门店资料|Información de la tienda
My Onboarding|我的入职档案|Mi incorporación
My Profile|我的账户资料|Mi perfil
Profile|个人资料|Perfil
Assigned courses and signatures|指定课程和签名|Cursos asignados y firmas
Submit and track requests|提交并跟踪申请|Enviar y seguir solicitudes
Submit and view delivery receipts|提交和查看收货单|Enviar y ver recibos de entrega
Store information and resources|门店信息和资源|Información y recursos de la tienda
View onboarding records|查看入职档案|Ver registros de incorporación
Account and password|账户与密码|Cuenta y contraseña
Account Settings|账户设置|Configuración de cuenta
Login username|登录用户名|Usuario de acceso
Current password|当前密码|Contraseña actual
New password · leave blank to keep|新密码（留空则不更改）|Nueva contraseña · dejar en blanco para conservarla
Confirm new password|确认新密码|Confirmar nueva contraseña
Save account|保存账户|Guardar cuenta
Account updated ✓|账户已更新 ✓|Cuenta actualizada ✓
Personal Information|个人信息|Información personal
First Name|名|Nombre
Last Name|姓|Apellido
Middle Name|中间名|Segundo nombre
Preferred Name|常用名|Nombre preferido
Email|电子邮箱|Correo electrónico
Phone|电话|Teléfono
Phone Number|电话号码|Número de teléfono
Address|地址|Dirección
Unit|房间号|Unidad
State|州|Estado
Zip|邮政编码|Código postal
City|城市|Ciudad
Dob|出生日期|Fecha de nacimiento
Date of Birth|出生日期|Fecha de nacimiento
Create Your Account|创建账户|Crea tu cuenta
Confirm Password|确认密码|Confirmar contraseña
Resume Onboarding|继续入职|Continuar incorporación
Enter the password you previously created to restore your saved progress.|请输入之前设置的密码以恢复进度。|Ingresa la contraseña creada para recuperar tu progreso.
Direct Deposit|工资直接存款|Depósito directo
Yes, I would like direct deposit.|是，我希望工资直接存入银行账户。|Sí, quiero recibir mi sueldo por depósito directo.
No, I prefer to receive a paper check.|否，我希望收到纸质支票。|No, prefiero recibir un cheque en papel.
Bank Name|银行名称|Nombre del banco
Account Holder Name|账户持有人姓名|Nombre del titular de la cuenta
Account Type|账户类型|Tipo de cuenta
Select account type|选择账户类型|Selecciona el tipo de cuenta
Checking|支票账户|Cuenta corriente
Savings|储蓄账户|Cuenta de ahorros
Routing Number|银行路由号码|Número de ruta bancaria
Confirm Routing Number|再次输入银行路由号码|Confirmar número de ruta bancaria
Account Number|银行账号|Número de cuenta
Confirm Account Number|再次输入银行账号|Confirmar número de cuenta
Exactly 9 digits|必须是 9 位数字|Exactamente 9 dígitos
4–17 digits|4 至 17 位数字|De 4 a 17 dígitos
Routing Number must be exactly 9 digits.|银行路由号码必须是 9 位数字。|El número de ruta debe tener exactamente 9 dígitos.
Account Number must contain 4–17 digits.|银行账号必须为 4 至 17 位数字。|El número de cuenta debe tener de 4 a 17 dígitos.
Routing numbers do not match.|两次输入的银行路由号码不一致。|Los números de ruta no coinciden.
Account numbers do not match.|两次输入的银行账号不一致。|Los números de cuenta no coinciden.
Direct Deposit Signature|工资直接存款授权签名|Firma de autorización de depósito directo
I authorize voluntary direct deposit of my net pay.|我自愿授权将实发工资直接存入我的银行账户。|Autorizo voluntariamente el depósito directo de mi sueldo neto.
Voided Check|作废支票|Cheque anulado
Voided Check or Account & Routing Number Picture|作废支票或显示账号和银行路由号码的图片|Cheque anulado o imagen con los números de cuenta y de ruta
Change payment instructions|修改工资支付方式|Cambiar instrucciones de pago
Changes require payroll review.|变更须通过薪资审核。|Los cambios requieren revisión de nómina.
I authorize this payment change.|我授权此次付款方式变更。|Autorizo este cambio de pago.
Submit for review|提交审核|Enviar para revisión
Request history|申请记录|Historial de solicitudes
Direct Deposit Review|直接存款审核|Revisión de depósito directo
Review instructions|查看付款指示|Ver instrucciones
Paper check|纸质支票|Cheque en papel
Submitted|已提交|Enviado
Employment & Tax Documents|雇佣与税务文件|Documentos laborales y fiscales
Training & Certificates|培训与证书|Capacitación y certificados
Food Handler|食品从业人员证书|Manipulación de alimentos
Sexual Harassment|防性骚扰培训|Prevención del acoso sexual
Employee Handbook|员工手册|Manual del empleado
Handbook|手册|Manual
Employee Handbook · Signature required ›|员工手册 · 需要签署 ›|Manual del empleado · Firma requerida ›
Read Employee Handbook|阅读员工手册|Leer manual del empleado
I acknowledge receipt and reading of the handbook.|我确认已收到并阅读员工手册。|Confirmo que recibí y leí el manual.
I acknowledge that I have received, read and understand the Employee Handbook|我确认已收到、阅读并理解员工手册|Confirmo que recibí, leí y comprendí el manual del empleado
I acknowledge and confirm this submission|我确认本次提交的信息|Confirmo este envío
Administrator must publish a handbook first.|管理员须先发布员工手册。|El administrador debe publicar el manual primero.
Electronic signature|电子签名|Firma electrónica
Signature|签名|Firma
Full name / signature|全名 / 签名|Nombre completo / firma
Sign & submit|签署并提交|Firmar y enviar
Open PDF|打开 PDF|Abrir PDF
Date|日期|Fecha
Add Photo|添加照片|Agregar foto
Add File|添加文件|Agregar archivo
View|查看|Ver
Replace|替换|Reemplazar
Delete|删除|Eliminar
Download template|下载模板|Descargar plantilla
Draft restored|草稿已恢复|Borrador recuperado
Saving…|正在保存…|Guardando…
All changes saved|更改已保存|Cambios guardados
Back|上一步|Atrás
Save & Continue|保存并继续|Guardar y continuar
Complete Registration|完成注册|Completar registro
Registration Successful!|注册成功！|¡Registro completado!
Unrecorded Work Hours|未记录工时|Horas de trabajo no registradas
Have you worked any hours not recorded in the time clock?|你是否有未打卡的工作时间？|¿Has trabajado horas que no se registraron en el reloj?
Select|请选择|Seleccionar
Yes|是|Sí
No|否|No
Store|门店|Tienda
Work date|工作日期|Fecha de trabajo
Clock in|上班打卡|Entrada
Clock out|下班打卡|Salida
Meal break|用餐休息|Descanso para comer
Meal break start/end or none|用餐开始和结束时间，或填无|Inicio y fin de comida o ninguno
+ Add Another Shift|+ 添加班次|+ Agregar otro turno
Submit & Continue|提交并继续|Enviar y continuar
Original record · Read only|原始档案 · 只读|Registro original · Solo lectura
Submission & signature history|提交与签署记录|Historial de envíos y firmas
Original forms are read only. Contact HR for corrections.|原始表格为只读。如需更正，请联系人事。|Los formularios originales son de solo lectura. Contacta a RR. HH. para corregirlos.
New version — signature required|新版需要重新签署|Nueva versión · Se requiere firma
Employee Information|员工信息|Información del empleado
Attachment|附件|Archivo adjunto
Completed|已完成|Completado
Pending|待处理|Pendiente
Pending Review|待审核|En revisión
Active|已启用|Activo
Approved|已批准|Aprobado
Returned|已退回|Devuelto
Rejected|已拒绝|Rechazado
Approve|批准|Aprobar
Return|退回|Devolver
Mark active|标为生效|Marcar como activo
Save|保存|Guardar
Save Changes|保存更改|Guardar cambios
Cancel|取消|Cancelar
Edit|编辑|Editar
Remove|移除|Quitar
Apply|应用|Aplicar
Filter|筛选|Filtrar
Month|月份|Mes
All accessible stores|所有可访问门店|Todas las tiendas autorizadas
All statuses|所有状态|Todos los estados
Management|管理|Gestión
Administration|系统管理|Administración
HR|人事|RR. HH.
Operations|运营|Operaciones
Inventory|库存|Inventario
Finance|财务|Finanzas
Employees|员工|Empleados
Employee|员工|Empleado
Store Lead|门店负责人|Encargado de tienda
Shift Lead|班次负责人|Jefe de turno
Office Manager|办公室经理|Gerente de oficina
Admin|管理员|Administrador
Settings|设置|Configuración
Stores|门店|Tiendas
Integrations|系统集成|Integraciones
Delivery Notes access|收货单权限|Acceso a notas de entrega
Store Management|门店管理|Gestión de tiendas
Store Name|门店名称|Nombre de tienda
Onboarding Builder|入职表单设计器|Editor de incorporación
Onboarding|入职管理|Incorporación
Conditions and field IDs|显示条件和字段编号|Condiciones e identificadores
+ Step|+ 添加步骤|+ Paso
+ Field|+ 添加字段|+ Campo
+ Document|+ 添加文件|+ Documento
+ Direct Deposit|+ 工资直接存款|+ Depósito directo
+ Handbook|+ 员工手册|+ Manual
Publish|发布|Publicar
Published versions|已发布版本|Versiones publicadas
Restore to draft|恢复到草稿|Restaurar como borrador
Save draft|保存草稿|Guardar borrador
Save & preview|保存并预览|Guardar y previsualizar
Title|标题|Título
Instructions|说明|Instrucciones
Hidden|隐藏|Oculto
Show if · field ID|显示条件 · 字段编号|Mostrar si · ID del campo
Equals|等于|Igual a
Required|必填|Obligatorio
Type|类型|Tipo
Document|文件|Documento
Choices · comma separated|选项 · 逗号分隔|Opciones separadas por comas
Delete step|删除步骤|Eliminar paso
Template · PDF/JPG/PNG|模板 · PDF/JPG/PNG|Plantilla · PDF/JPG/PNG
Default|默认|Predeterminado
Enabled|已启用|Habilitado
Disabled|已禁用|Deshabilitado
Manage stores|管理门店|Gestionar tiendas
Payroll & Direct Deposit|薪资与直接存款|Nómina y depósito directo
Sales Reports|销售报表|Informes de ventas
Product Mix|产品组合|Mezcla de productos
Time Clock Correction|打卡更正|Corrección de fichajes
Human Resources|人力资源|Recursos humanos
Today's Work Queue|今日待办|Tareas de hoy
No open actions in supported workflows.|暂无待处理事项。|No hay tareas pendientes.
Overview|概览|Resumen
Training & Certificates|培训与证书|Capacitación y certificados
Onboarding Invitations|入职邀请|Invitaciones de incorporación
Invitations|邀请|Invitaciones
Progress & Review|进度与审核|Progreso y revisión
Role|角色|Rol
Department|部门|Departamento
Employee Name|员工姓名|Nombre del empleado
Hire Date|入职日期|Fecha de contratación
Employment type|用工类型|Tipo de empleo
Select role|选择角色|Seleccionar rol
Select department|选择部门|Seleccionar departamento
Select store|选择门店|Seleccionar tienda
Select type|选择类型|Seleccionar tipo
Invitation Settings|邀请设置|Configuración de invitación
Invitation History|邀请历史|Historial de invitaciones
Invitation Created|邀请已创建|Invitación creada
Invitation Validity|邀请有效期|Vigencia de invitación
Generate Invitation|生成邀请|Generar invitación
Generate Link Only|仅生成链接|Solo generar enlace
Delivery Method|发送方式|Método de envío
Share Link|分享链接|Compartir enlace
Copy Link|复制链接|Copiar enlace
Send Email|发送邮件|Enviar correo
Send SMS|发送短信|Enviar SMS
Revoke|撤销|Revocar
Regenerate Link|重新生成链接|Regenerar enlace
+ Invite Employee|+ 邀请员工|+ Invitar empleado
+ Add Existing Employee|+ 添加现有员工|+ Agregar empleado existente
Add Existing Employee|添加现有员工|Agregar empleado existente
Create Login Account|创建登录账户|Crear cuenta de acceso
System Account|系统账户|Cuenta del sistema
System Role|系统角色|Rol del sistema
Temporary Password|临时密码|Contraseña temporal
Job Details|工作信息|Información del puesto
Job Position|职位|Puesto
Primary Store|主要门店|Tienda principal
Save Employee Record|保存员工档案|Guardar registro
Save Job Details|保存工作信息|Guardar puesto
Save Personal Information|保存个人信息|Guardar información personal
Reset Password|重置密码|Restablecer contraseña
Change History|变更历史|Historial de cambios
Notes|备注|Notas
Category|类别|Categoría
Publish version|发布版本|Publicar versión
Upload new version|上传新版本|Subir nueva versión
Version history|版本历史|Historial de versiones
Signature history|签署记录|Historial de firmas
Work location|工作地点|Lugar de trabajo
Correction type|更正类型|Tipo de corrección
Submit request|提交申请|Enviar solicitud
Time Punch History|打卡历史|Historial de fichajes
No requests.|暂无申请。|Sin solicitudes.
New Delivery Note|新建收货单|Nueva nota de entrega
Supplier|供应商|Proveedor
Suppliers|供应商|Proveedores
Select supplier|选择供应商|Seleccionar proveedor
Add Supplier|添加供应商|Agregar proveedor
Delivery Date|收货日期|Fecha de entrega
Amount|金额|Importe
Refund|退款|Reembolso
Return?|是否退货？|¿Devolución?
Delivery Note Photos|收货单照片|Fotos de la nota
Submit Delivery Note|提交收货单|Enviar nota de entrega
Monthly Overview|月度概览|Resumen mensual
Purchases by Supplier|按供应商汇总采购|Compras por proveedor
Store Access|门店访问权限|Acceso a tiendas
Export CSV|导出 CSV|Exportar CSV
Test Connection|测试连接|Probar conexión
API Connection|API 连接|Conexión API
Store Mapping|门店映射|Asignación de tiendas
Save Mapping|保存映射|Guardar asignación
Manual Sync|手动同步|Sincronización manual
Store Information & Resources|门店信息和资源|Información y recursos de la tienda
I have reviewed and understood this item.|我已阅读并理解本项内容。|He leído y comprendido este punto."""
CLIENT='<script src="/interface-v1125.js"></script>'
catalog={en.lower():[zh,es] for en,zh,es in (line.split('|') for line in STRINGS.splitlines())}
SCRIPT=r"""(()=>{
const dict=DICTIONARY, picker=document.getElementById('ui-language');
let lang='en';
try{lang=localStorage.getItem('mian-language')||'en'}catch{}
const originals=new WeakMap(),attributes=new WeakMap();
function translate(raw){
 if(!raw||lang==='en')return raw;
 const i=lang==='zh-CN'?0:1;
 const find=s=>dict[s.toLowerCase()]?.[i];
 const word=raw.trim();
 if(!word)return raw;
 let out=find(word);
 if(!out&&word.includes('\n'))out=word.split('\n').map(translate).join('\n');
 const pending=word.match(/^Direct Deposit · (\d+) pending payroll actions ›$/);
 if(pending)out=i?'Depósito directo · '+pending[1]+' tareas de nómina pendientes ›':'直接存款 · '+pending[1]+' 项薪资待办 ›';
 const version=word.match(/^Live v(\d+) · Started invitations stay on their original version./);
 if(version)out=i?'Versión activa '+version[1]+' · Las invitaciones iniciadas conservan su versión.':'已发布 v'+version[1]+' · 已开始的邀请沿用原版本。';
 
 const step=word.match(/^Step (\d+) of (\d+)$/);
 if(step)out=i?'Paso '+step[1]+' de '+step[2]:'第 '+step[1]+' 步，共 '+step[2]+' 步';
 if(!out&&word.startsWith('Welcome, '))out=(i?'Bienvenido/a, ':'欢迎，')+word.slice(9);
 if(!out){
 const base=word.replace(/^[^A-Za-z0-9]+/,'').replace(/[\s*›:]+$/,'');
 if(base&&find(base))out=word.replace(base,find(base));
 }
 if(!out&&word.includes(' · '))out=word.split(' · ').map(v=>find(v)||v).join(' · ');
 return out?raw.replace(word,out):raw;
}
window.mianText=translate;
function apply(root){
 if(root.nodeType===1){
 if(root.matches('script,style,textarea,pre,code,[translate=no],iframe,[contenteditable]'))return;
 if(root.tagName==='OPTION'&&!root.hasAttribute('value'))root.value=root.value;
 if(root.hasAttribute('placeholder')){
 if(!attributes.has(root))attributes.set(root,root.placeholder);
 root.placeholder=translate(attributes.get(root));
 }
 for(const n of root.childNodes)apply(n);
 }else if(root.nodeType===3){
 if(root.parentElement?.closest('script,style,textarea,pre,code,[translate=no],[contenteditable]'))return;
 const src=originals.get(root)??root.data;
 originals.set(root,src);
 const text=translate(src);if(text!==root.data)root.data=text;
 }
}
function refresh(){
 if(!['zh-CN','es','en'].includes(lang))lang='en';
 document.documentElement.lang=picker.value=lang;
 apply(document.body);
 document.dispatchEvent(new Event('mian-language'));
}
picker.onchange=()=>{lang=picker.value;try{localStorage.setItem('mian-language',lang)}catch{}refresh()};
refresh();
new MutationObserver(m=>{for(const change of m)for(const n of change.addedNodes)apply(n)}).observe(document.body,{subtree:true,childList:true});
})();""".replace('DICTIONARY',json.dumps(catalog,ensure_ascii=False))

from mobile import STYLE as MOBILE_STYLE, SCRIPT as MOBILE_SCRIPT
SWITCH+=MOBILE_STYLE
SCRIPT+=MOBILE_SCRIPT
