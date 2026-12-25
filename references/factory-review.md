# 以公司工程生产图复核

## 开始之前

每次修改绘图技能都在独立目录生成一轮全新 DWG。先重画历史样图 组，再用统一入口绘制不同结构的生产图。保留全部轮次、错误和评分依据。改前、改后使用同一受控版次和同样的出图设置。修改代码、规则、参数模板或图框后，旧结果失效。没有历史资料、缺失回读、证据不一致或任一项目退步时停止发布。不可用重复导出的旧 DWG 替代重画。

只读查找 2024 年起归档的客户原图。网页仅确认受控图号、版次和共图关系。用去重后的图号组隔离练习和留出组。没有看过的客户原图先单独提参。整组完成并封存参数、绘图程序、原图与 DWG 的哈希后才打开同组工程图。任何已看过的案例只可用于回归或修订。按受控图逐项记录缺失、额外和冲突，未查清计零。保留首稿，不用后续修订改分。

## 分站输入

使用 scripts/unified.py。共同字段为 family、material、drawing、part、rev、product、control、outer、length、head、radius、coax。customer_coat 仅按客户原图提供，未给出标为待核。尺寸可用名义值或允许的三元组 [名义值, 下偏差, 上偏差]。仅适用于下列结构，技术条件不同先补充参数及测试。客户未提供的工艺值留待核查。不要把结构相似视为工艺相同。

- through12 用于十二角通孔内外螺纹件。另填 bore、flats、depth、mouth、throat、shank、tip、d、pitch、inner、inner_pitch、neck、chamfer、rz、angle、torque。出口另有倒角直径才填 exit。分清头部入口、内孔、底孔、尾端入口、尾径和外牙。成型前杆径与滚牙后的颈部必须分别出图。角度和每个口径公差须按本件核对。
- short_rivet 用于短半空心铆钉。另填 shank、bore、depth、rim、sphere、rating、hours、shear。默认单规格。确认共图才填 shared_basis 为工程图号及 columns，每列为 [成品长度, 产品编号, 限值或成型长度]。无依据第三项为 null。表头、列数、上下偏差与产品编号逐列从原件放大确认，不能按相邻序号推算。

对照后单独录入 process。basis 必须依次匹配工程图号、客户料号、客户版本、产品编号。date 记录原图标示日期。stock、coat、label、edge、roundness、groups 分别记录线材、表处、等级、边缘要求、圆度及说明分组。每组为 [标题, [各行说明]]。成型 form、成品 finish 按本件独立录入。依据不同或资料不全不进入受控修订。

- paired 与 paired_exit 为螺丝上下两排。form 填 outer head length mouth shank d tip bore flats depth neck exit。此处 shank 表示成型内入口直径，d 表示成型杆径。finish 填 flats depth neck bore d，paired_exit 另核 tip 和 exit。process.details 必须提供本件名称 name、台阶 step、上偏差 upper、角度上限 draft、边缘 edge、是否有检具表 gauge、孔同轴度 bore_coax、孔口角偏差 angle_tol。检具项目、形位编号或详图结构不同不可套用。切勿互换工序编号。核对 B、C 详图局部比例、测量线及检具表。
- combined 为同一视图标两个阶段的铆钉。form 填 head 和 shank。columns 第三项是端面上限。paired_rivet 为上下两排铆钉，form 增加 outer length bore depth，columns 第三项是成型长度。finish 为空对象。另核孔底锥面、杆部基准、端面最大倾差和油膜要求。

## 发布条件

用原有历史生成器按原记录再生五张历史样图。核对图元、简体文字、原生尺寸和偏差、线段位置和 AutoCAD 300 dpi 整页校样。另走实际新入口重画并试改、保存、重开。使用 scripts/regression.py 加基准目录、重画目录和统一入口回读目录核对记录。该检查只说明本机历史结果和留档状态，不验证生产正确性。缺少本机私有输入时明确未验证。用真实出图检查穿字、压线、斜面和剖面、站次、共表和表格文字。保留对照清单，发现缺项就标为待核。

主指标为未见过的首稿中全部检查项通过的受控图号组数除以全部留出图号组数。共图全组必须通过。整图完整性包括标题图框、投影比例、工序视图、几何、尺寸偏差、检验形位、技术条件、变更记录、版面和可编辑性。缺一项就不通过。历史图、覆盖率、复现率和单独尺寸命中率不得计入。达到 98% 及以上、没有关键遗漏且全部回归通过才可提交审核。不得上传任何私有输入、答案、训练记录及内部路径。
