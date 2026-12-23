# 品質系統與產品要求追溯

先判斷工廠、客戶、產品及訂單的適用範圍。若只提到 16959，列出疑似 IATF 16949 的編號差異並核實。未確定汽車業務適用性時可做差距檢查，不在產品圖上加汽車認證、PPAP 或安全特性宣稱。

## 來源與版次

- 對照公司受控 [ISO 9001](https://www.iso.org/quality-management/iso-9001-2026)、IATF 16949、合約、客戶特殊要求、有效日期和過渡安排。新發布 ISO 版本不自動切換既有認證或訂單。將認證機構的 Rules 和產品要求分列。
- 每次查 [IATF SI](https://www.iatfglobaloversight.org/iatf-169492016/iatf-169492016-sis/) 的有效解釋、[FAQ](https://www.iatfglobaloversight.org/iatf-169492016/iatf-169492016-faqs/) 的說明和實際直客的受控要求。查驗引用文件語言及其生效日。未讀授權全文時不得虛構條文、允差、抽樣頻率、製程能力門檻或認證結論。僅讀取獲准的公司文件。公開檢索只用標準名稱，不傳公司圖紙。
- ISO 圖面公差、配合及幾何要求另用 [ISO 圖面查核](iso-gps.md)。客圖、確認圖、氣泡圖、打樣圖、工程生產圖及正式發行分別記錄。打樣、無圖號或版次未核實不得當成正式對照組。

## 由圖面向現場核查

1. 每列記錄料號、客圖版次、工程版次、圖面項號、原符號及其圖例、產品或製程特性、量值含偏差、單位、處理階段和來源。內控符號不能自動升格為客戶特殊特性。未證實符號含義保留原樣並註記。
2. 核對流程圖、PFMEA 失效原因及防控、控制計畫工序、作業指導書、檢驗方法及紀錄。逐一檢查量具適用性、校驗狀態、MSA、抽樣依據、記錄位置和異常反應。特殊特性需核對各文件的對應符號。安全相關要求另查授權、升級和追溯。未知值留待核。
3. 變更要確認舊新值、來源和適用批次，查在製與庫存隔離、外包工序、刀具與檢具影響、驗證及批准證據。依實際客規確認有無通知、重新提交或 PPAP 要求。任何放寬先查偏差許可、期限和批次。沒有證據就列缺口。
4. 本機用 `python scripts/trace.py cases.json` 檢查 JSON 陣列。每列以字串填入 part, revision, item, source, phase, requirement, operation, method, frequency, record, reaction, status。每列另有 special、changed 兩個布林值。special 為 true 時追加 symbol, pfmea, control_plan。changed 為 true 時追加 change_id, verification, approval。status 取 checked、sample、pending、conflict。此工具只檢查欄位與待核狀態，不能代替審批或稽核。
