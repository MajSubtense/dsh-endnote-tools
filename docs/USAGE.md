# 浣跨敤璇存槑锛欵ndNote 鏂囩尞搴撴绱笌缁存姢锛坴2.0锛?
搴撴槸鏈湴 SQLite 鏂囦欢锛屾墍鏈夋搷浣滀笉寮€ EndNote 鐣岄潰銆侰OM 鑷姩鍖栨帴鍙ｆ湭娉ㄥ唽锛?*涓嶈灏濊瘯鍚姩鎴栨搷鎺?EndNote 杩涚▼**銆?
v2.0 缁撴瀯锛堟湰浠撳簱鍚屾椂灏辨槸 DSH 鎻掍欢婧愮爜鏍癸級锛?
```
package.json index.js bridge.py cordis.patch.yml icon.svg   鎻掍欢鍏ュ彛涓庢墦鍖呮竻鍗?endnote/                 鍙鍏ョ殑绾?Python 鍖咃紙闆朵笁鏂逛緷璧栥€佹棤鐩綍鑰﹀悎锛?  config.py db.py groups.py refs.py tx.py sync.py
  importer.py attach.py enrich.py citations.py doctor.py
cli/                     钖?CLI锛堟棫鍛戒护鍚嶅吋瀹癸紝鍏ㄩ儴鏀寔 --json锛?tests/                   绂荤嚎 unittest锛堝湪涓存椂鍓湰涓婅窇锛屼笉纰扮湡瀹炲簱锛?docs/                    浣跨敤璇存槑銆佹灦鏋勩€佽〃缁撴瀯銆佽璁¤褰?```

## 闆朵箣闆躲€丏SH 鎻掍欢锛堝湪 DSH 浼氳瘽閲屼紭鍏堢敤杩欎釜锛?
宸插畨瑁?`dsh-endnote-tools@1.3.1`銆傚湪 DSH 涓洿鎺ヨ皟鐢ㄥ伐鍏峰嵆鍙紝涓嶅繀璺?CLI锛?
`endnote_status` 鈫?`endnote_search` / `endnote_detail` / `endnote_groups` 鈫?`endnote_import` / `endnote_attach` / `endnote_cite_docx` / `endnote_sync`

- 鍐欐搷浣滈粯璁?`dry_run=true`锛堝厛鐪嬭鍒掞級锛岀‘璁ゅ悗鍐嶄紶 `dry_run=false`
- 鎻掍欢瀹夎鏄墦鍖呭揩鐓э紙鎸?`package.json` 鐨?`files` 澶嶅埗锛夛紝鏀硅繃 Python 鍖呭悗闇€ `plugin_manager` 鍏?`remove_bundle` 鍐?`install_bundle`
- 搴撹矾寰勶細寮€鍙戠敤浠撳簱鏍?`config.json`锛堣 gitignore锛夛紝瀹夎鐗堢敤鐢ㄦ埛绾?`~/.dsh-endnote.json`
- 鎻掍欢鍏ュ彛涓庢ˉ鎺ヨ鏄庤浠撳簱鏍?`README.md`锛岃璁¤儗鏅笌瀹炴祴韪╁潙瑙?`docs/design-history.md`

## 闆躲€佸簱浣嶇疆涓庨厤缃В鏋?
瑙ｆ瀽浼樺厛绾э紙`endnote/config.py`锛夛細`--lib` / 鍑芥暟鍙傛暟 鈫?鐜鍙橀噺 `ENDNOTE_LIB` 鈫?浠撳簱鏍?`config.json` 鈫?鐢ㄦ埛绾?`~/.dsh-endnote.json` 鈫?褰撳墠宸ヤ綔鐩綍 `config.json`銆?
```json
{ "lib": "<浣犵殑涓诲簱>.enl 鐨勭粷瀵硅矾寰? }
```

- `sdb.eni`銆丳DF 鐩綍銆佸浠介兘鐢?`lib` 娲剧敓锛坄<涓诲悕>.Data/...`锛夛紝鎻掍欢鐩綍鍐呬笉鍚粷瀵硅矾寰勶紝鍙暣浣撹縼绉?- 楂樼骇锛歚ENDNOTE_HOME` 鍙寚瀹氬惈 `endnote/` 鍖呯殑鐩綍锛堟彃浠堕粯璁よ嚜甯︼紱鏃у悕 `ENDNOTE_SKILL_DIR` 浠嶅吋瀹癸級
- `config.example.json` 鏄ā鏉匡紱`endnote_doctor.py` 浼氭墦鍗?搴撻厤缃潵鑷摢閲?
- 搴撴崲浣嶇疆鍙敼 config.json 涓€澶勶紝鎴栦复鏃?`--lib`

## 涓€銆佸簱缁撴瀯涓庡弻搴撳叧绯?
| 椤?| 浣嶇疆锛堢敱 lib 娲剧敓锛?| 浣滅敤 |
|---|---|---|
| 涓诲簱 `.enl`锛圫QLite锛?| `lib` 鎸囧悜鐨勬枃浠?| 闀挎湡瀛樺偍锛涘啓鍏ョ洰鏍囦箣涓€ |
| 杩愯鏃跺壇鏈?| `<涓诲悕>.Data/sdb/sdb.eni` | EndNote 杩愯鏈熻鍐欑殑搴擄紱鍙妫€绱㈣繛瀹?|
| PDF 闄勪欢 | `<涓诲悕>.Data/PDF/<YYYYMMDDnn>/<鏂囦欢>` | 闄勪欢瀹炰綋锛宍file_res.file_path` 鐩稿 `PDF/` |
| PDF 绱㈠紩缂撳瓨 | `<涓诲悕>.Data/sdb/pdb.eni` | 鍙湁 pdf_index 琛紝涓嶇敤绠?|

**v2.0 鍐欏叆妯″瀷锛氬弻搴撳弻鍐欙紙涓嶆槸"鍐?.enl 鍐嶅鍒剁粰 sdb"锛?*銆傜敤鎴锋棩甯稿湪 EndNote 鐣岄潰閲岀殑鏀瑰姩锛堝缓鍒嗙粍銆佹嫋鎴愬憳锛夊彧钀?sdb.eni锛屾枃浠跺鍒跺紡鍚屾浼氶潤榛樻姽鎺夎繖浜涙敼鍔紱`endnote.tx.apply()` 瀵逛袱涓簱鎵ц鍚屼竴缁勯€昏緫鎿嶄綔锛屽悇鑷?BEGIN IMMEDIATE銆佸厛鍒犺Е鍙戝櫒鍐嶅啓銆佸啓鍚庨噸寤鸿Е鍙戝櫒骞惰嚜妫€銆?
`sdb.eni` 澶╃劧姣?`.enl` 灏戝嚑涓?鍦ㄧ嚎妫€绱㈢粍"锛圗ndNote 鍙妸杩欑被缁勫瓨鍦?`.enl`锛屾垚鍛樹负绌恒€乺ule 闈?`TYPE;3`锛夛紱涓€鑷存€у垽鏂笌 `sync.compare` 宸叉妸瀹冭瘑鍒负棰勬湡宸紓锛屼笉绠楁紓绉汇€?
## 浜屻€丆LI 鎬昏锛堝潎鍦?`cli/`锛屼换鎰忓伐浣滅洰褰曞彲鐢級

| 鑴氭湰 | 璇诲啓 | 鐢ㄩ€?|
|---|---|---|
| `endnote_doctor.py` | 鍙 | 鍋ュ悍妫€鏌ワ細閰嶇疆鏉ユ簮銆佸弻搴撹鏁?瑙﹀彂鍣?quick_check/涓€鑷存€с€丳DF 瑕嗙洊銆丒ndNote 鏄惁杩愯銆佹槸鍚﹀彲鍐?|
| `endnote_search.py` | 鍙 | 妫€绱紙list / search / detail锛宒etail 鍚?PDF 缁濆璺緞锛?|
| `enl_inspect.py` | 鍙 | 搴撶粨鏋勬繁璇婃柇锛堣〃缁撴瀯銆佸垎缁?BLOB銆佸崟鏉″叏瀛楁锛?|
| `enl_ops.py` | 鍙鎴栧啓 | stats / groups / missing / sync-sdb / enrich-dryrun / enrich-apply |
| `enl_import.py` | 鍐?| 鎵归噺瀵煎叆锛堝惈 PDF 涓庡垎缁勶級锛岄粯璁?dry-run |
| `enl_attach.py` | 鍐?| 缁?refs.id 杩藉姞/鏇挎崲 PDF锛岄粯璁?dry-run |
| `docx_citations_to_endnote.py` | 鍐?Word | `[n]` 绾枃鏈紩鐢?鈫?EndNote 涓存椂寮曠敤锛涘彲 `--md-refs` 鑷姩寤烘槧灏?|

鎵€鏈?CLI 鏀寔 `--json`锛堟満鍣ㄥ彲璇汇€佹彃浠惰皟鐢ㄧ敤锛夛紱鏂板啓搴?CLI 榛樿 `--dry-run`锛岄渶鏄惧紡鎵撴柇鎵嶈兘鍐欍€?
## 涓夈€佸彧璇绘绱?
```bash
python cli/endnote_search.py list
python cli/endnote_search.py search "protein corona"
python cli/endnote_search.py search "Zhang" --field author --limit 5 --json
python cli/endnote_search.py detail 295
```

`--field`锛歚title` / `author` / `year` / `keywords` / `abstract` / `all`锛堥粯璁?all锛夛紝澶у皬鍐欎笉鏁忔劅瀛愪覆鍖归厤銆俙detail` 杩斿洖鍏ㄩ儴闈炵┖瀛楁涓?`pdf_paths`銆?
妫€绱㈢瓥鐣ワ細

- 鐢ㄦ埛绾跨储閫氬父鑳藉涓婃爣棰?浣滆€咃紱涓嶇‘瀹氭斁瀹藉埌 all銆?- 鍛戒腑澶氭潯鎸夊勾浠姐€佹爣棰樺垽鏂紝蹇呰鏃跺悇鍙?detail 鐪嬫憳瑕併€?- 涓枃鏌ヤ笉鍒版崲鑻辨枃鏈銆傛病鍛戒腑灏卞瀹炶搴撻噷娌℃湁锛屼笉缂栭€犮€佷笉鑱旂綉鎵炬浛韬€?- 妫€绱㈠眰鍙礋璐ｆ壘鍒版枃鐚笌 PDF 璺緞锛涜璇诲叏鏂囦氦缁欒В鏋愮幆鑺傦紙MinerU 绛夛級銆?
鍙杩炴帴鐢?`sdb.eni` 鐨?`mode=ro&immutable=1` 蹇収锛?*EndNote 姝ｅ紑鐫€杩欎釜搴撴椂涔熻兘璇?*锛堝凡瀹炴祴锛氬閮ㄨ繘绋嬫寔鏈?EXCLUSIVE 閿佹椂璇诲彇浠嶆甯革級銆?
## 鍥涖€佸啓鍏ユā鍨嬩笌瀹夊叏鏈哄埗锛堝仛鍐欐搷浣滃墠蹇呰锛?
`endnote.tx.apply(lib, work, backup_suffix=..., force=...)` 鐨勬楠わ細

1. 妫€娴?EndNote 杩涚▼锛堣繍琛屼腑榛樿鎷掔粷锛?2. 澶囦唤 `.enl` 涓?`sdb.eni`锛堝敮涓€鏂囦欢鍚嶏紝鍚椂闂存埑锛?3. `.enl`锛欱EGIN IMMEDIATE 鈫?淇濆瓨骞?DROP 鍏ㄩ儴 10 涓Е鍙戝櫒 鈫?`work(con)` 鈫?閲嶅缓瑙﹀彂鍣?鈫?COMMIT
4. 瀵?`sdb.eni` 鎵ц鍚屼竴 `work`
5. 鑷锛氬弻搴?refs/file_res 璁℃暟涓€鑷淬€佷袱杈?10 涓Е鍙戝櫒銆乹uick_check=ok锛涘垎缁勫樊寮備粎鍏佽"浠呭瓨鍦ㄤ簬 .enl 鐨勫湪绾挎绱㈢粍"
6. 浠讳綍涓€姝ュけ璐ワ細鐢ㄥ浠借繕鍘熶袱涓簱骞舵竻鐞?journal锛屾姏 `WriteError`

涓轰粈涔堝繀椤?DROP/閲嶅缓瑙﹀彂鍣細`refs` 涓婄殑瑙﹀彂鍣ㄨ皟鐢?EndNote 绉佹湁鍑芥暟 `EN_MAKE_SORT_KEY`锛孭ython 閲屾墽琛屼細鎶ラ敊锛沗work` 閲岃繕瑕佹墜宸ョ淮鎶?`refs_ord` / `ref_props` / `ret_watch` / `tag_members` / `file_res` / `sqlite_sequence`銆?
**EndNote 鎵撳紑鏃惰兘涓嶈兘璺戯紵**锛堢敤鎴烽珮棰戦棶棰橈紝瀹炴祴缁撹锛?
- 鍙锛堟绱€乨etail銆乬roups銆乻tats銆乄ord 寮曠敤 dry-run锛夛細**鑳?*锛宨mmutable 蹇収涓嶅彈 EndNote 鏂囦欢閿佸奖鍝?- 鍐欏簱锛?*浼氳鎷?*銆傚寘鍏堟煡 `tasklist` 鍙戠幇 ENDNOTE.EXE 灏辨嫆缁濓紱鍗充娇 `--force` 缁曡繃杩涚▼妫€娴嬶紝SQLite 灞傜殑 `database is locked` 浠嶄細澶辫触锛堝凡鐢?EXCLUSIVE 閿佹ā鎷熼獙璇侊級
- 缁撹锛氬啓搴撳墠璇疯鐢ㄦ埛鍏抽棴 EndNote锛涘啓瀹屽悗璁╃敤鎴峰湪 EndNote 閲岄噸鏂版墦寮€璇ュ簱鍒锋柊缂撳瓨銆備笉瑕佺敤 `--force` 纭啓杩愯涓殑搴?
## 浜斻€佽瘖鏂?
```bash
python cli/endnote_doctor.py                 # 鏄惁鍙啓銆佸弻搴撴槸鍚︿竴鑷淬€丳DF 瑕嗙洊銆佽鍛?python cli/endnote_doctor.py --json
python cli/enl_ops.py stats                  # enl/sdb 璁℃暟銆乼riggers銆乹uick_check
python cli/enl_ops.py groups --json          # 鍒嗙粍 id/鍚?鎴愬憳鏁帮紙鍚?members锛?python cli/enl_ops.py missing                # DOI 涓庡瓧娈电己澶辩粺璁?python cli/enl_inspect.py --ref-id 300       # 鍗曟潯鍏ㄥ瓧娈典笌鍏宠仈琛ㄨ
python cli/enl_inspect.py --group-id 9       # 瑙ｅ寘鍒嗙粍鎴愬憳 id
```

璇婃柇鍏堜簬淇锛歚doctor` 鎶?鍙屽簱涓€鑷? 鍚?鏃跺厛鐪嬪樊鍦ㄥ摢锛坮efs / groups / file_res锛夛紝鍐嶇敤 `sync-sdb --dry-run` 鐪嬭鍒掞紝**鎶婂樊寮傛柟鍚戞姤缁欑敤鎴风‘璁?*鍐嶆墽琛屻€?
## 鍏€佸鍏ユ柊鏂囩尞

papers.json锛堟暟缁勶紱`authors`/`year`/`title` 蹇呭～锛屼綔鑰?`Last, First`锛沗pdf` 鍙浉瀵?`--pdf-dir`锛夛細

```bash
python cli/enl_import.py --papers papers.json --pdf-dir ./pdfs --group-name "Machine Learning" --dry-run
python cli/enl_import.py --papers papers.json --pdf-dir ./pdfs --group-name "Machine Learning"
```

鑷姩锛氭寜 DOI锛坄ret_watch.clean_doi`锛? 褰掍竴鍖栨爣棰樻煡閲嶏紙榛樿璺宠繃閲嶅锛夆啋 鍒嗛厤 `max(id)+1` 鈫?鎻掑叆 refs 鍙婂叏閮ㄥ叧鑱旇〃 鈫?PDF 澶嶅埗鍒?`PDF/YYYYMMDDnn/` 骞跺啓 file_res 鈫?鏂?id 骞跺叆鍒嗙粍 鈫?鍙屽簱鍙屽啓 鈫?鎵撳嵃鍐欏悗璁℃暟涓庡垎缁勬垚鍛樻暟銆?
`--group <id>` 鎴?`--group-name <鍚?` 浜岄€変竴锛沗--no-skip-duplicates` 鍏抽棴鏌ラ噸锛沗--force` 瑙佺鍥涜妭锛堜笉鎺ㄨ崘锛夈€?
## 涓冦€佺粰宸叉湁鏉＄洰闄勫姞 PDF

```bash
python cli/enl_attach.py --id 295 --pdf "<PDF>" --dry-run     # 棰勮
python cli/enl_attach.py --id 295 --pdf "<PDF>"              # 杩藉姞涓洪澶栭檮浠?python cli/enl_attach.py --id 295 --pdf "<PDF>" --replace     # 鍙繚鐣欒繖涓€浠?```

v2.0 淇浜嗘棫鐗堢殑鐮村潖鎬ц涓猴細榛樿**杩藉姞**涓€鏉?`file_res`锛坄file_pos` 閫掑锛夛紝涓嶅啀鎶婅鏉℃墍鏈夐檮浠惰瑕嗙洊鎴愬悓涓€璺緞锛沗--replace` 鎵嶅垹闄ゅ叾浣欓檮浠惰銆侾DF 鍏堝鍒跺悗鍐欏簱锛屽啓搴撳け璐ヤ細娓呯悊宸插鍒舵枃浠躲€?
## 鍏€佸弻搴撴瘮瀵逛笌鍚屾

```bash
python cli/enl_ops.py sync-sdb --dry-run                 # 宸紓棰勮
python cli/enl_ops.py sync-sdb --direction enl2sdb       # 澶囦唤鍚庢暣浣撳鍒?python cli/enl_ops.py sync-sdb --direction sdb2enl       # 鍙嶅悜锛圗ndNote 鐣岄潰鏀瑰姩澶氭椂锛?```

`sync.compare` 姣斿锛歳efs 闆嗗悎 + 鍐呭鎽樿锛坅uthor/year/title/volume/... 鐨?hash锛夈€乬roups锛堟帓闄ら鏈熷湪绾跨粍锛夈€乫ile_res 琛屻€佽鏁般€乵time銆俙sync-sdb` 浠嶆槸鏂囦欢澶嶅埗寮忕殑搴旀€ヤ慨澶嶏紱**甯歌鍐欏叆涓嶈鐢ㄥ畠浠ｆ浛 tx 鍙屽啓**銆?
## 涔濄€佸厓鏁版嵁琛ュ叏

鏈?DOI 璧?OpenAlex锛屽け璐ュ洖閫€ Crossref锛涙棤 DOI 鐢ㄦ爣棰樺尮閰嶏紙褰掍竴鍖栫浉浼煎害 鈮?0.92 涓斿勾浠藉樊 鈮?1锛夈€傚彧濉┖瀛楁涓嶈鐩栧凡鏈夊€硷紱浣庣疆淇″害鍙繘鎶ュ憡涓嶅啓搴撱€?
```bash
python cli/enl_ops.py enrich-dryrun --report enrich_preview.csv
python cli/enl_ops.py enrich-apply --from-report enrich_preview.csv
```

`enrich-apply` 鐢?tx 鍙屽啓锛屽啓瀹岃鐢ㄦ埛閲嶅紑 EndNote 鐢熸晥銆?
## 鍗併€乄ord 绾枃鏈紩鐢?鈫?EndNote 涓存椂寮曠敤

璁烘枃浠?Markdown 杩佺Щ銆佹鏂囨槸 `[n]` / `[1-3]` / `[1,5]` 绾枃鏈椂锛孍ndNote 鎻掍欢涓嶈瘑鍒紝闇€杞垚涓存椂寮曠敤锛?
```
{Author, Year #RecID}                        鍗曟潯
{Author1, Year1 #ID1; Author2, Year2 #ID2}   澶氭潯锛?*鍚屼竴瀵硅姳鎷彿鍐?*鍒嗗彿鍒嗛殧
```

```bash
# 棰勮锛堜笉鍐?Word锛夆€斺€旇嚜鍔ㄤ粠 Markdown 鏂囩尞琛ㄥ缓鏄犲皠
python cli/docx_citations_to_endnote.py --paper 璁烘枃.docx --md-refs md/12_References.md --dry-run
# 纭鍚庡啓鍏ワ紙鑷姩澶囦唤 .bak.endnote-鏃堕棿鎴筹級
python cli/docx_citations_to_endnote.py --paper 璁烘枃.docx --md-refs md/12_References.md
# 涔熸敮鎸佹墜宸ユ槧灏勶細--map refmap.json锛坽"1": {"id": 343, "title": "..."}, ...}锛?```

鏄犲皠鍖归厤浼樺厛绾э細DOI 绮剧‘鍖归厤 鈫?鏍囬鏁翠覆鍑虹幇鍦?md 鏉＄洰涓紙鐭爣棰?鈮? 瀛楃锛夆啋 骞翠唤娑堟 鈫?绗竴浣滆€呮秷姝?鈫?鍚屼竴璁烘枃鐨勯噸澶嶈褰曚换閫変竴鏉″苟鏍?`duplicate_ids`銆備粛涓嶅敮涓€鎵嶆姤鏈尮閰嶏紝涓嶇寽銆?
杞崲瑙勫垯锛氬彧鏀?`REFERENCES` 鏍囬涔嬪墠鐨勬鏂囷紱`word/document.xml` 閲屾寜 `<w:t>` 鏈€灏忓瓧绗︿覆鏇挎崲锛堜笉閲嶅簭鍒楀寲 XML锛夛紱妫€娴?寮曠敤琚?Word 鎷嗗埌澶氫釜 run"骞跺憡璀︼紱鍐欏墠妫€娴?Word 鍗犵敤锛涘啓瀹屾姤鍛婃畫浣欐柟鎷彿鏁般€?
鍐欏畬鍚庤鐢ㄦ埛鍦?Word 鐨?EndNote 閫夐」鍗＄偣 **Update Citations and Bibliography**锛屼复鏃跺紩鐢ㄥ嵆鍙樻垚姝ｅ紡鍩熷苟缁熶竴缂栧彿銆傛枃鏈墜鍐欐枃鐚垪琛ㄩ粯璁や繚鐣欙紱瑕?EndNote 鎺ョ鐢熸垚闇€鐢ㄦ埛鏄庣‘纭銆?
## 鍗佷竴銆佹祴璇曚笌寮€鍙?
```bash
python -m unittest discover -s tests        # 绂荤嚎銆佸悎鎴愬簱锛涗笉闇€瑕?EndNote
```

娴嬭瘯鍦ㄤ复鏃剁洰褰曞悎鎴?`.enl` + `sdb.eni`锛堝惈 10 涓Е鍙戝櫒锛夎窇鍏ㄩ儴鍐欏叆璺緞锛?*浠讳綍娴嬭瘯閮戒笉瑕佹寚鍚戠湡瀹炲簱**銆傛敼鍖呭悗鑷冲皯璺戯細

1. `python -m unittest discover -s tests`
2. 鍦ㄧ湡瀹炲簱鐨勪复鏃跺壇鏈笂 `endnote_doctor.py --lib <鍓湰>`銆乣enl_import.py --dry-run`銆佷竴娆＄湡瀹炲鍏?+ `doctor` 澶嶉獙
3. 娑夊強 Word 鐨勬敼鍔紝鐢ㄧ湡瀹炶鏂?docx 鍓湰鍋?`citations --dry-run`锛屾牳瀵?鏇挎崲澶勬暟 / 娈嬩綑鏂规嫭鍙?

## 鍗佷簩銆丏SH 鎻掍欢锛堝凡钀藉湴锛?
鏈粨搴撳嵆 Host-only bundle 婧愮爜鏍癸細`index.js` 鐢?spawn 妗ヨ皟 `bridge.py`锛坰tdin JSON銆乣PYTHONUTF8=1`銆佽秴鏃?kill銆乻tdout 鏈淇″皝锛夛紝娉ㄥ唽 8 涓伐鍏凤紙status/search/detail/groups/import/attach/citations/sync锛夛紱`package.json` 鐨?`files` 鍐冲畾瀹夎鏃舵墦鍖呭摢浜涘唴瀹癸紝`cordis.patch.yml` 璐熻矗鎻掑叆 Host 閰嶇疆銆傚畨瑁?鍗囩骇锛歚plugin_manager install_bundle` 鎸囧悜鏈粨搴撴牴锛?*鏀规枃浠跺悗蹇呴』 `remove_bundle` 鍐?`install_bundle`**銆傝璁¤姹備笌瀹炴祴韪╁潙瑙?`docs/design-history.md`銆?
## 鍗佷笁銆佸畨鍏ㄧ害瀹氾紙蹇呴』閬靛畧锛?
- 鍐欏叆涓€寰嬭蛋 tx 鍙屽啓锛堟垨灏佽鐨?CLI锛夛紱涓嶈鍙敼 `.enl` 涓嶅悓姝ワ紝涔熶笉瑕?鏀瑰畬鍐嶅鍒?
- 鍐欏墠鑷姩澶囦唤锛涗笉瑕嗙洊鍘熷簱銆佷笉鍒犻櫎澶囦唤
- 涓嶅惎鍔?鍏抽棴 EndNote 杩涚▼锛涘啓搴撳墠璁╃敤鎴峰叧闂?EndNote锛屽啓鍚庤鐢ㄦ埛閲嶅紑搴撳埛鏂?- 姝ｅ紡鍐欏叆鍓嶅厛 dry-run / 棰勮锛屾妸鍙樻洿鎽樿锛坕d銆佸瓧娈点€佸師鍊笺€佹柊鍊笺€佹潵婧愶級缁欑敤鎴风‘璁わ紱鍒嗘敮閫夋嫨锛堜繚鐣欏摢鏉￠噸澶嶃€佹槸鍚﹁鐩栧厓鏁版嵁锛夋殏鍋滆闂?- 鍙屽簱涓嶄竴鑷存椂鍏堟姤宸紓鏂瑰悜锛屼笉瑕佺洿鎺?`sync-sdb` 瑕嗙洊
- 搴撹矾寰勫彧浠?config.json / `ENDNOTE_LIB` / `--lib` 瑙ｆ瀽锛屼笉鐚滆矾寰?- 杈撳嚭涓棿浜х墿锛圕SV 鎶ュ憡銆乺efmap.json銆佸浠芥竻鍗曪級浣滀负璇佹嵁锛岀粨璁虹粰閲忓寲鏁板瓧锛堟€绘暟銆佸懡涓暟銆佸樊寮傛暟锛?