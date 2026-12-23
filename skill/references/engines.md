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
- Інструменти: **retoc** (github.com/trumank/retoc): `to-legacy` (Zen → .uasset/.uexp), `to-zen --version UE5_x` (назад у `.utoc/.ucas/.pak`). **repak** (github.com/trumank/repak): `unpack -i <path>`, `pack --version V11` для звичайних pak (шрифти, locres). Завантажувати з releases, звіряти sha256, розпаковувати в окрему теку. Перший запуск — повним шляхом до exe: користувач дозволить його на картці («Завжди дозволяти»), команд від нього не просити.
- Unversioned properties (PKG_UnversionedProperties 0x2000): у даних немає розмірів властивостей, тож рядки FString можна міняти на довші/коротші — треба лише оновити `SerialSize/SerialOffset` експортів (запис 96 байт у UE5.3, поля на +28/+36) і `BulkDataStartOffset` у заголовку. Порожні рядки пропускаються (zero-mask) — порожній слот не заповнити без правки заголовка.
- FString: int32 довжина; додатна = ASCII/UTF-8 з `\0`, від'ємна = UTF-16LE кількість символів з `\0\0`. Кирилицю писати UTF-16.
- Мод: класти у `Content/Paks/~mods/zzz_<Name>_P.{pak,utoc,ucas}` (суфікс `_P` = пріоритет). Оригінали не чіпати. Видалення = видалити `~mods`.
- Перевірка збірки: `to-legacy` назад з теки, де лежать мод + `global.utoc/ucas`, і `cmp` з тим, що зібрали.
- Приклад повного пайплайну для Articy (Nobody Wants to Die): `scripts/ue_articy_l10n.py` (units / test / apply; визначення слоту мови за розкладкою прогону рядків). У Articy немає ключів — рядки об'єднує `units.group()` за англійським **і** довідками: перша версія об'єднувала лише за англійським, і колір «Green» став прізвищем «Грін».

### Українська окремою мовою (Unreal)
Англійська лишається гравцям, українська — ще один рядок у меню мов, і працюють усі чотири форми множини. Вдається не завжди: [Hikaro](https://medium.com/@hikaro/додавання-української-як-окремої-мови-в-ігри-на-unreal-engine-4-5-120d44c73d3f) перевірив 32 гри, спрацювало в 11. Тому — маркер-тестом на етапі «Аналіз», до перекладу; не вийшло — звичайна заміна англійської.
1. Знайти **всі** `.locmeta` у `Content/Localization/*/` і `Plugins/**/Localization/*/`. Немає жодного — мови вшиті інакше (StringTable, Articy), спосіб не підходить.
2. `ue_locmeta.py info <файл>` — яка мова оригіналу, які мови є. Код `uk` уже є (буває, хоч у меню його нема) — досить покласти тексти.
3. `uk/<Target>.locres` для кожного `.locmeta`: копія англійського, тексти замінено (`ue_locres.py`).
4. `ue_locmeta.py add <in> <out>` — `uk` першою в списку мов. Мови в меню не видно — той самий файл з `--native` (шлях Hikaro: `uk` стає мовою оригіналу, колишня лишається в списку).
5. Упакувати `.locmeta` і `.locres` в один мод за тими самими шляхами (`repak`), запустити, подивитися меню. Перевірка без меню: параметр запуску Steam `-culture=uk`. Мова вмикається ним, але в меню її нема → список мов лежить у коді чи в асеті меню (DataTable, віджет, `DefaultGame.ini`): шукати там або пояснити гравцям параметр запуску.
6. Дані мови рушія: `Engine/Content/Internationalization/icudt*/` гри має містити `uk.res` (і в підтеках: `curr`, `lang`, `region`, `unit`, `zone`…). Немає — дати, числа й форми множини можуть лишитися англійськими або мова не ввімкнеться; взяти з Unreal тієї самої версії й додати в мод.
7. Шрифти: композитний шрифт може мати окрему гарнітуру за культурою; для `uk` її немає, тож працює типова — у ній мусить бути кирилиця.
8. Гра оновилася й додала мову — `.locmeta` у моді застаріє: зібрати його наново з нового файлу.

**Коли все ж замінюємо англійську:** дати збережень і назви мов можуть лишитися англійськими — вони з `icudt*/en.res`. Можна покласти в мод `uk.res` під назвою `en.res` (у кожній підтеці окремо).

### Форми множини й роду в тексті Unreal
- `{N} {N}|plural(one=день,few=дні,many=днів,other=дня)`: one — 1, 21, 31; few — 2–4, 22–24; many — 0, 5–20, 25–30; other — дробові (1,5 дня) і **обов'язкова**. Усі чотири працюють **лише в окремій українській**. У слоті англійської рушій знає тільки one (рівно 1) і other (решта: і 2, і 5, і 21) — тоді «Днів: {N}» або форма, що пасує до будь-якого числа. Форми, додані там, де в оригіналі їх не було, теж спрацюють, якщо це число.
- `{X}|gender(чоловічий,жіночий,середній)`: порядок незмінний; в оригіналі дві форми — третю можна дописати. Працює і в слоті англійської. Назву змінної (`{NPC.Gender}`) дають розробники — не вигадувати; свою форму можна додати лише там, де така змінна вже є в рядку. Узгоджувати все, що залежить від роду: `{A} {G}|gender(утомлений,утомлена,утомлене)`.
- Кома всередині форми — лише в лапках: `other="ходів, усього"`. `pipeline.py check`, `qa_check.py` (`FORMS`) і Studio ловлять незакриту дужку, зайву чи відсутню форму, чужу змінну; `FORMS-UK` нагадує про few/many.

### Нові версії Unreal (за [посібником Hikaro](https://hikarosato.github.io/guide/), 2026)
- FModel експортує `.uasset` **без** `.uexp` → це Zen: `retoc to-legacy --version UE5_x --filter …` (ключ — `--aes-key`). Для 5.7 версію вказувати обов'язково: без неї асети виходять як 5.6.
- «Mapping file is missing» у FModel → потрібен `.usmap`/`.jmap` гри: Discord FModel, [jmap](https://github.com/trumank/jmap) або [Dumper-7](https://github.com/Encryqed/Dumper-7). Останні два читають запущену гру — не для ігор з античитом.
- З 5.6 `.pak` без сусідніх `.utoc/.ucas` не завантажується. Мод лише з locres/ufont → поруч копії `global.utoc` і `global.ucas` гри з іменем мода; зі зміненими асетами → `retoc to-zen`.
- З 5.6 `.ufont` має на початку розмір шрифту: простим перейменуванням TTF не обійтися — порівняти перші байти з оригіналом або `uFontTool` з посібника. Шрифт усередині `.uasset`+`.uexp` — `UAsset Font Tool` звідти ж.
- Поруч із `.pak` лежать `.sig` → гра може не прийняти мод: спершу копія наявного `.sig` з іменем мода чи параметр `-fileopenlog`. Обхід підпису стороннім `.dll` — лише для одиночної гри без античиту, за згодою користувача.
- Текстури з написами: до 5.4 — [UE4-DDS-Tools](https://github.com/matyalatte/UE4-DDS-Tools), 5.2–5.8 — [UTextureTools](https://hypermodule.github.io/utexturetools/). `pakchunkNN-…` замість `~mods`: число більше за найбільше в грі.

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
- **Bundle й Addressables:** після зміни bundle гра не стартує або мовчки не показує текст → контрольні суми в `catalog.json` / `catalog.bin`: прибрати їх ([AddressablesTools](https://github.com/nesrak1/AddressablesTools): `Example.exe patchcrc catalog.json`, або CatalogTool). Стискати LZ4, не LZMA (10–15 хв). Версія Unity — `globalgamemanagers` → BuildSettings → `m_Version`.
- [UABEANext](https://github.com/nesrak1/UABEANext) — новіші версії Unity, пошук тексту, пакетний експорт; стара UABEA інколи імпортує JSON із помилкою — після імпорту дивитися View Data, на «failed to deserialize» повторити.

### Шрифти TextMeshPro (за посібниками [art-kandy](https://steamcommunity.com/sharedfiles/filedetails/?id=3023518241) і [Fomka_Wyverno](https://steamcommunity.com/sharedfiles/filedetails/?id=3322671285))
- **Будова:** один шрифт = `MonoBehaviour` (гліфи й посилання) + `Texture2D` (атлас, у назві «SDF» чи «Atlas») + `Material` (товщина — `_WeightNormal`). Замінюємо текстуру цілком, а в MonoBehaviour — лише дані гліфів, посилання (`m_PathID`) лишаємо.
- **Ознаки проблеми:** квадратики — гліфа немає ніде; окремі «і», «є» тонші чи іншої форми — їх узято із запасного шрифту.
- **Який саме шрифт:** 1) у потрібний рядок гри вписати `A–Z a–z` + `АБВГҐДЕЄЖЗИІЇЙ…`; 2) порівняти знімок з TTF гри (тип `Font`; `LiberationSans` — вбудований, не той); 3) однакових атласів буває кілька — залити підозрюваний суцільним кольором і подивитися, чи зіпсувався текст. Зв'язок атласу з MonoBehaviour — `m_AtlasTextures` → `m_PathID` (назви повторюються). Швидше — BepInEx + UnityExplorer.
- **Найпростіше — fallback:** додати шрифт із кирилицею в `m_FallbackFontAssetTable` оригінального. Латиниця лишається рідна, тож вигляд літер має бути близький.
- **Новий атлас:** Unity *тієї самої* версії (TMP вбудовано з 2018) → Font Asset Creator: розмір, padding, розмір атласу й Render Mode — як в оригіналі (`4134` SDF, `8230` SDF8, `16422` SDF16, `32806` SDF32, `4165` SDFAA, `4169` SDFAA_HINTED); символи — латиниця, уся кирилиця з ҐЄІЇ, `«»—–…’°№` і діакритика для титрів. Зібрати сцену з цим шрифтом, витягти обидва асети.
- **Перенести:** нові версії — `m_FaceInfo`, `m_AtlasWidth/Height`, `m_GlyphTable`, `m_CharacterTable`, `m_UsedGlyphRects`, `m_FreeGlyphRects`; старі (до 2018) — `m_fontInfo`, `m_glyphInfoList`. Скриптом через UnityPy або [Atlas MonoBehaviour Merger](https://hikarosato.github.io/atlas/). Замінювати спершу TMP, TTF — потім.

## Інші
- Ren'Py: `game/tl/<lang>/` — генерувати переклад через SDK або розпакувати `.rpa` (unrpa).
- RPG Maker MV/MZ: `www/data/*.json` — прямо редагувати.
- Godot: `.pck` ([gdsdecomp](https://github.com/GDRETools/gdsdecomp)), переклади в `.translation`/`.csv`/`.po`; шрифти й текстури — у `.godot/imported` (4.x). Мод — лише змінені файли.
- Unreal 3: `Localization/<INT…>/*.int` — звичайний текст; шрифти в `.upk` (UPK Explorer): `SwfMovie` → JPEXS, `Texture2D` → DDS з тим самим стисненням.
- CryEngine: `.pak` — звичайний ZIP (буває під паролем), тексти `Localization/*.xml`; шрифти `.ttf` або `.gfx`/`.swf` (JPEXS).
- Шляхи до робочих файлів — без кирилиці: старі пакувальники на ній падають. Який рушій — PCGamingWiki чи SteamDB.

Джерела технічних порад: [посібник piggsy](https://ukrainizer.netlify.app/) (просить згадати його в описі мода, якщо ним користувалися), [посібник Hikaro](https://hikarosato.github.io/guide/), посібники Steam вище. Програми звідти — сторонні: брати з GitHub-сторінок авторів, закриті `.exe` і файлообмінники — лише коли користувач сам вирішив.
