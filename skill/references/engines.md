# Де шукати тексти і як пакувати назад

## Загальний аналіз гри
1. Знайти теку гри (Steam `steamapps/common`, Epic, GOG, Xbox…). Визначити рушій: `*.pak/*.utoc` + `*-Shipping.exe` → Unreal; `*_Data/`, `UnityPlayer.dll` → Unity; `*.rpa` → Ren'Py; `www/data/*.json` → RPG Maker MV/MZ; `*.pck` → Godot; `data.win` → GameMaker.
2. Версія рушія: шукати в exe UTF-16 рядок `Unreal Engine 5.x.y` (`grep -a -P "5\x00\.\x003\x00..."`), для Unity — `globalgamemanagers`/`*_Data/il2cpp_data` і рядок версії.
3. Перевірити, чи є вже українська (меню мов, Steam → Властивості → Мова). Онлайн-ігри з античитом — не модифікувати (попередити користувача).
4. Знайти, де лежать тексти; визначити, які мови вже є і в якому порядку.

## Unreal Engine 4/5
- `.pak` (PAK v8–v11): заголовок/футер з magic `0x5A6F12E1`; індекс може бути зашифрований AES (тоді потрібен ключ — FModel/AES key lists). `scripts/ue_pak_index.py <pak> [filter]` — список файлів без розпакування (v11, незашифрований індекс).
- IoStore (`.utoc/.ucas`, UE5): `scripts/ue_utoc_list.py <utoc>` — список файлів.
- Тексти зазвичай у `Content/Localization/Game/<culture>/Game.locres` (тоді простіше: створити `uk` або замінити `en` locres). `scripts/ue_locres.py`: `dump` → `{"ns|key": текст}` (для `units.json` і для чужого перекладу), `read`/`write` — змінити рядки й записати назад (версії 2–3, хеші беруться з файлу); плагіни мають свої locres (`Plugins/**/Localization/<Name>/<culture>/<Name>.locres`). Якщо locres немає — шукати StringTable/DataTable/Articy (`ArticyContent/Generated/…`), де мови можуть лежати інлайн.
- Інструменти: **retoc** (github.com/trumank/retoc): `to-legacy` (Zen → .uasset/.uexp), `to-zen --version UE5_x` (назад у `.utoc/.ucas/.pak`). **repak** (github.com/trumank/repak): `unpack -i <path>`, `pack --version V11` для звичайних pak (шрифти, locres). Завантажувати з releases, звіряти sha256, розпаковувати в окрему теку. Перед першим запуском користувач має дозволити їх через `/permissions` (Bash-правило з повним шляхом до exe).
- Unversioned properties (PKG_UnversionedProperties 0x2000): у даних немає розмірів властивостей, тож рядки FString можна міняти на довші/коротші — треба лише оновити `SerialSize/SerialOffset` експортів (запис 96 байт у UE5.3, поля на +28/+36) і `BulkDataStartOffset` у заголовку. Порожні рядки пропускаються (zero-mask) — порожній слот не заповнити без правки заголовка.
- FString: int32 довжина; додатна = ASCII/UTF-8 з `\0`, від'ємна = UTF-16LE кількість символів з `\0\0`. Кирилицю писати UTF-16.
- Мод: класти у `Content/Paks/~mods/zzz_<Name>_P.{pak,utoc,ucas}` (суфікс `_P` = пріоритет). Оригінали не чіпати. Видалення = видалити `~mods`.
- Перевірка збірки: `to-legacy` назад з теки, де лежать мод + `global.utoc/ucas`, і `cmp` з тим, що зібрали.
- Приклад повного пайплайну для Articy (Nobody Wants to Die): `scripts/ue_articy_l10n.py` (units / test / apply; визначення слоту мови за розкладкою прогону рядків). У Articy немає ключів — рядки об'єднує `units.group()` за англійським **і** довідками: перша версія об'єднувала лише за англійським, і колір «Green» став прізвищем «Грін».

## GameMaker (data.win) — приклад: CONSCRIPT (D:\UKRAINIZER\games\CONSCRIPT_UA)
- **Розпізнати:** `data.win` поруч з exe. exe десятки МБ і в `data.win` немає чанка `CODE` → **YYC** (код скомпільований у машинний код exe: логіку не змінити, лише дані). Чанки `data.win`: `FORM` + [4 байти назви + u32 розмір]…; `STRG` = рядки (u32 count, u32 pointers → u32 len + utf-8); `FONT` = вбудовані растрові шрифти (у CONSCRIPT порожній); `SPRT` = спрайти (спрайтові шрифти).
- **Тексти** часто зовні: `Localization/*.json`, `lang/*.csv`, `*.txt`. У CONSCRIPT `locale_<code>.json` = UTF-8 BOM + **base64** JSON-тексту (без `=`). `scripts/gm_locale.py` сам визначає plain/base64, міняє значення на місці (порядок, екранування, CRLF — байт-у-байт), `roundtrip` має дати OK для всіх мов.
- **Список мов:** шукати в `STRG`/exe рядки кодів (`en`,`fr`,`ru`…), шаблон пошуку файлів (`_*.json`), ключі назв мов (`lang_en`…). Якщо коди — константи в YYC-коді, **13-ту мову додати не можна** (лише заміна слота) — сказати користувачу одразу після аналізу гри. Мова зберігається індексом у `%LOCALAPPDATA%\<game>\config.ini` (`Language="0.000000"`).
- **Мод без зміни файлів гри:** GameMaker при читанні спершу дивиться в «save area» `%LOCALAPPDATA%\<game_save_id>\` і лише потім у теку гри. Покласти туди ту саму відносну структуру (`Localization\locale_en.json`, `Fonts\*.ttf`) — гра їх підхопить; збереження лежать поруч (у CONSCRIPT — `Steam\`), їх не чіпати. Підтвердити маркер-тестом.
- **Шрифти:** `font_add("Fonts/X.ttf", …)` з теки гри → TTF у `Fonts\` (підміна теж через save area). Рядок «Font files have been tampered with» у CONSCRIPT виявився лише перевіркою завантаження (хешів/розмірів у exe не знайдено) — підміна TTF спрацювала. Для латинських мов може бути друкарський/декоративний шрифт без кирилиці, а для ru — інший (у CONSCRIPT: SpecialElite → для ru B52): підставити кириличний під ім'ям латинського файлу. Старі «cp1251»-шрифти (кирилиця під латинськими назвами гліфів) часто без Ї і з Ѓ замість Ґ → `scripts/font_add_uk.py --redraw-ghe --preview`.
- **Піксельний шрифт** зі спрайта: подивитися `SPRT` (кадри = символи); якщо кирилиці нема — порадити гравцю звичайний шрифт або малювати кадри.
- Обкладинки: у теці гри бувають офіційні шпалери з логотипом і без (`cover.py logo-diff`).

## Шрифти
- `.ufont` у pak — це сирий TTF/OTF. `scripts/font_cmap.py "<glob>"` показує, чи є кирилиця і `ІЇЄҐіїєґ`.
- Композитний шрифт (`*_Font.uasset`): дефолтна гарнітура + sub-fonts за культурою (часто `ru-RU` → шрифт із кирилицею). Якщо українська йде в слот англійської — дефолтна гарнітура мусить мати кирилицю: підмінити її `.ufont` файлом шрифту з кирилицею (найкраще той, що гра вже використовує для ru) через окремий pak (`repak pack --version V11`).
- Декоративні шрифти заголовків теж перевірити; за потреби підібрати схожий з кирилицею (Google Fonts, OFL).
- Шрифт має кирилицю, але бракує Ї/Ґ/ґ/І/і → `scripts/font_add_uk.py <in> <out> [--copy-as Name.ttf] [--redraw-ghe] --preview p.png` (fontTools+Pillow у venv; лише TrueType/glyf). Є/є не домальовується — шукати інший шрифт. Прев'ю дивитися обов'язково (великий розмір + розміри гри).

## Unity (коротко)
- Тексти: `I2Languages` (I2 Localization), `*.json`/`*.csv` у StreamingAssets, TextAsset у `resources.assets`/bundles, `Localization` пакет (StringTables у Addressables). Інструменти: UABEA / AssetStudio (вивантаження), UnityPy (Python, `pip` у venv) для правки. Шрифти — TMP FontAsset (атлас!) — може знадобитися новий атлас із кирилицею.
- Альтернатива без правки асетів — XUnity.AutoTranslator з файлом перекладу (BepInEx).

## Інші
- Ren'Py: `game/tl/<lang>/` — генерувати переклад через SDK або розпакувати `.rpa` (unrpa).
- RPG Maker MV/MZ: `www/data/*.json` — прямо редагувати.
- Godot: `.pck` (gdsdecomp), переклади в `.translation`/`.csv`.
